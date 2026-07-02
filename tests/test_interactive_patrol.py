"""交互式全站页面巡检

不走 MCP，用 Playwright 自动化访问患者/医生/管理端主要页面，
检查：无 console error、无 page error、关键元素可见、不白屏。

运行：uv run pytest tests/test_interactive_patrol.py -v -s
"""

from __future__ import annotations

from typing import Any
import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE_UI = "http://localhost:5174"

PAGES: dict[str, list[tuple[str, str, list[str]]]] = {
    "patient": [
        ("/patient/departments", "科室列表", ["科室"]),
        ("/patient/doctors", "医生列表", ["医生"]),
        ("/patient/triage", "AI 预问诊", ["AI 预问诊"]),
        ("/patient/appointments", "我的预约", ["我的预约"]),
    ],
    "doctor": [
        ("/doctor/dashboard", "今日看诊", ["今日看诊"]),
        ("/doctor/reviews", "患者评价", ["患者评价"]),
        ("/doctor/schedules", "我的排班", ["排班"]),
    ],
    "admin": [
        ("/admin/dashboard", "管理概览", ["概览"]),
        ("/admin/doctors", "医生管理", ["医生"]),
        ("/admin/departments", "科室管理", ["科室"]),
        ("/admin/order-items", "医嘱管理", ["医嘱"]),
        ("/admin/escalations", "升级处理", ["升级"]),
        ("/admin/rag", "知识库", ["知识"]),
    ],
}

USERS = {
    "patient": ("patient@clinic.ai", "123456"),
    "doctor": ("d_张心远@clinic.ai", "123456"),
    "admin": ("admin@clinic.ai", "admin123"),
}


def collect_logs(page: Page) -> tuple[list[str], list[str]]:
    console: list[str] = []
    page_errors: list[str] = []
    page.on("console", lambda m: console.append(f"[{m.type}] {m.text}"))
    page.on("pageerror", lambda e: page_errors.append(str(e.message)))
    return console, page_errors


async def ui_login(page: Page, email: str, password: str):
    page.set_default_timeout(20000)
    await page.goto(f"{BASE_UI}/#/login", wait_until="load")
    await page.wait_for_selector('input[placeholder="邮箱"]')
    await page.locator('input[placeholder="邮箱"]').fill(email)
    await page.locator('input[placeholder="密码"]').fill(password)
    await page.locator('button[type="submit"]').click()
    await page.wait_for_url(lambda url: "/login" not in url, timeout=15000)


@pytest.mark.asyncio
async def test_full_site_patrol():
    findings: list[dict[str, Any]] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        for role, pages in PAGES.items():
            # 每个角色用独立 context，避免 token 串扰
            context = await browser.new_context(viewport={"width": 1440, "height": 900})
            page = await context.new_page()
            console, page_errors = collect_logs(page)
            email, password = USERS[role]
            await ui_login(page, email, password)

            for path, name, expects in pages:
                console.clear()
                page_errors.clear()
                url = f"{BASE_UI}/#{path}"
                screenshot = f"tests/screenshots/patrol_{role}_{path.replace('/', '_')}.png"
                try:
                    await page.goto(url, wait_until="load", timeout=15000)
                    await page.wait_for_timeout(1500)
                    body = await page.locator("body").inner_text()
                    white = len(body.strip()) < 20
                    missing = [e for e in expects if e not in body]
                    has_error = bool(page_errors) or any(
                        "[error]" in c.lower() for c in console
                    )
                    if white or missing or has_error:
                        await page.screenshot(path=screenshot, full_page=True)
                        findings.append({
                            "role": role,
                            "page": name,
                            "url": url,
                            "white": white,
                            "missing": missing,
                            "console_errors": [c for c in console if "error" in c.lower()],
                            "page_errors": page_errors.copy(),
                            "screenshot": screenshot,
                        })
                except Exception as e:
                    await page.screenshot(path=screenshot, full_page=True)
                    findings.append({
                        "role": role,
                        "page": name,
                        "url": url,
                        "exception": str(e),
                        "screenshot": screenshot,
                    })

            await context.close()

        await browser.close()

    if findings:
        for f in findings:
            print("PATROL FINDING:", f)
    assert not findings, f"发现 {len(findings)} 个页面异常，见输出"
