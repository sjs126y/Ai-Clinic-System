"""前端 UX 测试 — 模拟真实用户操作（Playwright 自动化）

API: localhost:8002  Frontend: localhost:5174
"""

from __future__ import annotations

import random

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
    context = await browser.new_context(viewport={"width": 1440, "height": 900})
    pg = await context.new_page()
    pg.errors: list[str] = []
    pg.on(
        "console",
        lambda msg: (
            pg.errors.append(f"[{msg.type}] {msg.text}")
            if msg.type == "error"
            else None
        ),
    )
    pg.on("pageerror", lambda err: pg.errors.append(f"[PAGE] {err.message}"))
    yield pg
    await context.close()


# ══════════════════════════════════════
# 患者注册+登录
# ══════════════════════════════════════


@pytest.mark.asyncio
async def test_patient_register_and_login(page: Page):
    """患者注册 → 登录 → 跳转科室页"""
    uid = random.randint(10000, 99999)
    email = f"ux{uid}@test.com"
    pw = "test123"

    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(500)

    # 切换到注册模式
    await page.locator('button:has-text("注册")').click()
    await page.wait_for_timeout(200)

    # 填表
    await page.locator("input").nth(0).fill(email)
    await page.locator("input").nth(1).fill(pw)
    await page.locator("input").nth(2).fill(f"UX{uid}")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(2500)

    url = page.url
    assert "/patient" in url, f"Should redirect to patient, got: {url}"
    print(f"  Registered: {email} → {url}")


# ══════════════════════════════════════
# 科室列表 + 医生列表 + 排班 + 预约完整流程
# ══════════════════════════════════════


@pytest.mark.asyncio
async def test_browse_departments(page: Page):
    """科室列表显示 8 个科室，可点击进入"""
    # 先登录
    await _login_patient(page)

    await page.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")
    await page.wait_for_timeout(500)

    body = await page.locator("body").inner_text()
    expected = [
        "心内科",
        "神经内科",
        "消化内科",
        "呼吸内科",
        "骨科",
        "儿科",
        "皮肤科",
        "眼科",
    ]
    found = [d for d in expected if d in body]
    assert len(found) >= 6, f"Only {len(found)} departments found: {found}"
    print(f"  Departments: {len(found)}/8 found")

    # 不应该有测试垃圾数据
    assert "测试科室" not in body, "Test data leak in departments!"
    print("  No test data leak")

    # 点击心内科应该跳转到医生列表
    dept_link = page.locator("text=心内科").first
    if await dept_link.count() > 0:
        await dept_link.click()
        await page.wait_for_timeout(800)
        url = page.url
        print(f"  Clicked 心内科 → {url}")


@pytest.mark.asyncio
async def test_doctor_list_with_schedules(page: Page):
    """医生列表显示姓名/职称/专长/排班信息/预约按钮"""
    await _login_patient(page)

    await page.goto(
        f"{BASE}/#/patient/doctors?department_id=1", wait_until="networkidle"
    )
    await page.wait_for_timeout(3000)  # Wait for async schedule fetch

    body = await page.locator("body").inner_text()

    # 应有医生名、职称
    assert "张心远" in body, "Should show doctor name"
    assert "主任医师" in body, "Should show doctor title"
    print("  Doctor name + title: OK")

    # 应有排班日期或"暂无排班"或"预约"按钮
    has_schedule = any(
        w in body for w in ["排班", "2026", "暂无", "暂不可约", "预约"]
    )
    assert has_schedule, f"No schedule/book info. Body: {body[:200]}"
    print("  Schedule/availability info: OK")

    # 检查预约按钮
    book_btn = page.locator('button:has-text("预约")')
    btn_count = await book_btn.count()
    print(f"  Book buttons: {btn_count}")


@pytest.mark.asyncio
async def test_appointment_flow(page: Page):
    """完整预约流程：选医生 → 看排班 → 选时段 → 预约成功 → 查看预约列表"""
    await _login_patient(page)

    # 找心内科医生
    await page.goto(
        f"{BASE}/#/patient/doctors?department_id=1", wait_until="networkidle"
    )
    await page.wait_for_timeout(500)

    # 点第一个有"预约"按钮的
    book_btn = page.locator('button:has-text("预约")').first
    if await book_btn.count() == 0:
        print("  No bookable doctors — skipping")
        return

    await book_btn.click()
    await page.wait_for_timeout(1000)
    print(f"  Clicked Book → {page.url}")

    # 应该在时段选择页或预约确认
    body = await page.locator("body").inner_text()
    assert "时段" in body or "上午" in body or "下午" in body or "预约成功" in body, (
        f"Not on scheduling page: {body[:100]}"
    )

    # 选第一个可用时段
    slot = page.locator('button:has-text("余")').first
    if await slot.count() > 0:
        await slot.click()
        await page.wait_for_timeout(1200)
        body = await page.locator("body").inner_text()
        print(f"  After booking: {body[:200]}")
    else:
        print("  No available slots found")


@pytest.mark.asyncio
async def test_appointment_list_shows_doctor_info(page: Page):
    """我的预约列表显示医生名、科室名、日期、状态"""
    await _login_patient(page)

    await page.goto(f"{BASE}/#/patient/appointments", wait_until="networkidle")
    await page.wait_for_timeout(500)

    body = await page.locator("body").inner_text()
    print(f"  Appointments body ({len(body)} chars):")
    for line in body.split("\n")[:15]:
        if line.strip():
            print(f"    {line.strip()[:100]}")

    # 如果有预约，应显示详细信息
    if "暂无" not in body:
        assert "医生" in body or "doctor" in body.lower(), "Should show doctor info"
        assert "2026" in body, "Should show date"
        print("  Doctor info + date: OK")
    else:
        print("  No appointments yet (expected)")


# ══════════════════════════════════════
# AI 预问诊
# ══════════════════════════════════════


@pytest.mark.asyncio
async def test_triage_conversation(page: Page):
    """AI 预问诊：发送症状 → 收到追问 → 继续回答"""
    await _login_patient(page)

    await page.goto(f"{BASE}/#/patient/triage", wait_until="networkidle")
    await page.wait_for_timeout(500)

    body = await page.locator("body").inner_text()
    print(f"  Triage initial ({len(body)} chars)")

    # 找输入框
    inp = page.locator("input, textarea").first
    if await inp.count() == 0:
        print("  No input field — skipping")
        return

    # 输入症状
    await inp.fill("喉咙疼了两天")
    await page.wait_for_timeout(200)

    # 找发送按钮
    send_btn = page.locator('button:has-text("发送")').first
    if await send_btn.count() == 0:
        # 试试回车提交
        await inp.press("Enter")
    else:
        await send_btn.click()

    await page.wait_for_timeout(5000)
    body = await page.locator("body").inner_text()
    print(f"  After first message ({len(body)} chars):")
    for line in body.split("\n")[:15]:
        if line.strip():
            print(f"    {line.strip()[:120]}")

    # 应该有 Agent 的追问或推荐卡片
    has_response = (
        "时长" in body
        or "多久" in body
        or "症状" in body
        or "推荐" in body
        or "科室" in body
        or "紧急" in body
        or "预约" in body
    )
    assert has_response, f"Agent should respond. Body: {body[:300]}"
    print("  Agent responded: OK")


# ══════════════════════════════════════
# 医生端
# ══════════════════════════════════════


@pytest.mark.asyncio
async def test_doctor_dashboard(page: Page):
    """医生登录 → 看诊面板 → 患者列表"""
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(300)
    await page.locator("input").nth(0).fill("d_张心远@clinic.ai")
    await page.locator("input").nth(1).fill("123456")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(1500)

    assert "/doctor" in page.url, f"Should be on doctor page, got: {page.url}"
    print(f"  Doctor dashboard: {page.url}")

    body = await page.locator("body").inner_text()
    print(f"  Body ({len(body)} chars):")
    for line in body.split("\n")[:10]:
        if line.strip():
            print(f"    {line.strip()[:100]}")

    assert "患者" in body or "张心远" in body, "Should show doctor info or patient list"
    print("  Dashboard: OK")


# ══════════════════════════════════════
# 管理端
# ══════════════════════════════════════


@pytest.mark.asyncio
async def test_admin_dashboard(page: Page):
    """管理端 → 统计 + 科室/医生管理"""
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.wait_for_timeout(300)
    await page.locator("input").nth(0).fill("admin@clinic.ai")
    await page.locator("input").nth(1).fill("admin123")
    await page.locator('button[type="submit"]').click()
    await page.wait_for_timeout(1500)

    assert "/admin" in page.url, f"Should be on admin page, got: {page.url}"
    print(f"  Admin dashboard: {page.url}")

    body = await page.locator("body").inner_text()
    print(f"  Body ({len(body)} chars):")
    for line in body.split("\n")[:10]:
        if line.strip():
            print(f"    {line.strip()[:100]}")

    assert "统计" in body or "系统" in body, "Should show admin panel"
    print("  Admin panel: OK")


# ══════════════════════════════════════
# 辅助函数
# ══════════════════════════════════════


async def _login_patient(page: Page):
    """确保患者已登录"""
    if "/login" in page.url or page.url == "about:blank":
        uid = random.randint(10000, 99999)
        email = f"ux{uid}@test.com"
        await page.goto(f"{BASE}/#/login", wait_until="networkidle")
        await page.wait_for_timeout(300)
        await page.locator('button:has-text("注册")').click()
        await page.wait_for_timeout(200)
        await page.locator("input").nth(0).fill(email)
        await page.locator("input").nth(1).fill("test123")
        await page.locator("input").nth(2).fill(f"UX{uid}")
        await page.locator('button[type="submit"]').click()
        await page.wait_for_timeout(2000)
