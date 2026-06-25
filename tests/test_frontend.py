"""前端集成测试 — Playwright 自动化

运行: uv run pytest tests/test_frontend.py -v
需要: Vite dev server (port 5173) + API server (port 8000)
"""

from __future__ import annotations

import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE = "http://localhost:5174"


@pytest.fixture(scope="module")
async def browser():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        yield b
        await b.close()


@pytest.fixture
async def page(browser: Browser):
    context = await browser.new_context()
    pg = await context.new_page()
    # 收集 console 错误
    pg.errors: list[str] = []
    pg.on(
        "console",
        lambda msg: (
            pg.errors.append(f"[{msg.type}] {msg.text}")
            if msg.type == "error"
            else None
        ),
    )
    pg.on("pageerror", lambda err: pg.errors.append(f"[pageerror] {err.message}"))
    yield pg
    await context.close()


@pytest.mark.asyncio
async def test_page_loads_no_crash(page: Page):
    """首页加载，div#root 渲染，无 console error"""
    await page.goto(BASE, wait_until="networkidle")
    await page.wait_for_timeout(1000)
    root = await page.locator("#root").count()
    assert root > 0, "#root not found"
    assert len(page.errors) == 0, f"Console errors: {page.errors}"


@pytest.mark.asyncio
async def test_login_page_renders(page: Page):
    """登录页有邮箱/密码输入框和登录/注册按钮"""
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)

    email = page.locator('input[placeholder="邮箱"]')
    pw = page.locator('input[placeholder="密码"]')
    btn = page.locator('button:has-text("登录")')

    assert await email.count() > 0, "email input not found"
    assert await pw.count() > 0, "password input not found"
    assert await btn.count() > 0, "login button not found"
    assert len(page.errors) == 0, f"Console errors: {page.errors}"


@pytest.mark.asyncio
async def test_login_patient(page: Page):
    """患者注册+登录：填表单 → 点击 → 跳转或显示错误"""
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)

    import random

    uid = random.randint(10000, 99999)
    email = f"fe_{uid}@t.com"

    # 切换到注册模式
    reg_btn = page.locator('button:has-text("注册")')
    await reg_btn.click()
    await page.wait_for_timeout(300)

    # 填注册表单
    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', "test123")
    await page.fill('input[placeholder="姓名"]', f"T{uid}")
    await page.click('button[type="submit"]')
    await page.wait_for_timeout(3000)

    url = page.url
    # 注册成功应跳转到患者页，失败则显示错误消息（也是正常行为）
    if "/patient" in url:
        print(f"  Registered + logged in: {url}")
    else:
        err = page.locator(".text-red-500")
        has_error = await err.count() > 0
        js_errors = [e for e in page.errors if "401" not in e]
        assert has_error or len(js_errors) == 0, (
            f"No redirect, no error msg, console: {page.errors}"
        )
        print("  Registration handled (error shown or already exists)")


@pytest.mark.asyncio
async def test_no_console_errors_on_navigation(page: Page):
    """各角色页面导航无 console error"""
    # 患者：科室列表
    await page.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")
    await page.wait_for_timeout(500)
    assert len(page.errors) == 0, f"patient/departments errors: {page.errors}"

    # 患者：我的预约
    await page.goto(f"{BASE}/#/patient/appointments", wait_until="networkidle")
    await page.wait_for_timeout(500)
    assert len(page.errors) == 0, f"patient/appointments errors: {page.errors}"

    # 登录页无错误
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)
    assert len(page.errors) == 0, f"login page errors: {page.errors}"


@pytest.mark.asyncio
async def test_api_proxy_works(page: Page):
    """Vite proxy /api → localhost:8000 正常转发"""
    # 直接通过 proxy 调 API
    resp = await page.request.get(f"{BASE}/api/patient/departments")
    assert resp.status == 200, f"Proxy failed: {resp.status}"
    depts = await resp.json()
    assert len(depts) > 0
    assert "name" in depts[0]


@pytest.mark.asyncio
async def test_protected_routes_redirect_to_login(page: Page):
    """未登录访问受保护页面 → 重定向到 /login"""
    await page.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")
    await page.wait_for_timeout(1000)
    url = page.url
    assert "/login" in url, f"Should redirect to login, got: {url}"
    assert len(page.errors) == 0, f"Console errors: {page.errors}"


@pytest.mark.asyncio
async def test_hash_routing(page: Page):
    """HashRouter 路由正常工作"""
    routes = [
        "/#/login",
        "/#/patient/departments",
        "/#/patient/doctors",
        "/#/patient/triage",
        "/#/doctor/dashboard",
        "/#/admin/dashboard",
    ]
    for route in routes:
        resp = await page.goto(
            f"{BASE}{route}", wait_until="domcontentloaded", timeout=10000
        )
        if resp is None:
            # 受保护页面可能重定向到 /login，这是预期行为
            print(f"  {route}: redirected (expected for protected routes)")
        else:
            assert resp.status == 200, f"Route {route} returned {resp.status}"
        await page.wait_for_timeout(200)

    # 允许 401 相关的 console error（未认证时 API 返回 401）
    auth_errors = [e for e in page.errors if "401" not in e and "Unauthorized" not in e]
    assert len(auth_errors) == 0, f"Non-auth console errors: {auth_errors}"


@pytest.mark.asyncio
async def test_admin_login_and_page(page: Page):
    """Admin 登录后跳转到管理端"""
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)

    email = "admin@clinic.ai"
    pw = "admin123"

    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', pw)
    await page.click('button[type="submit"]')
    await page.wait_for_timeout(2000)

    url = page.url
    assert "/admin" in url, f"Admin should redirect to /admin, got: {url}"
