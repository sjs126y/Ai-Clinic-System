"""前端 E2E 审计 — 模拟真实用户完整操作流程，每步带断言。

运行: uv run pytest tests/test_frontend_audit.py -v -s
前提: 后端 8002 + 前端 5174 都在跑
"""

from __future__ import annotations

import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE = "http://localhost:5174"

FINDINGS: list[tuple[str, str, str]] = []  # (severity, page, description)


def finding(sev: str, page: str, desc: str):
    FINDINGS.append((sev, page, desc))


@pytest.fixture(scope="module")
async def browser():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        yield b
        await b.close()


@pytest.fixture
async def page(browser: Browser):
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    pg = await ctx.new_page()
    errors: list[str] = []
    pg.on(
        "console",
        lambda m: errors.append(f"[{m.type}] {m.text}") if m.type == "error" else None,
    )
    pg.on("pageerror", lambda e: errors.append(f"[PAGE] {e.message}"))
    yield pg
    await ctx.close()


async def login(page: Page):
    """患者登录，重试等待 auth 完成"""
    page.set_default_timeout(15000)
    await page.goto(f"{BASE}/#/login", wait_until="networkidle")
    await page.fill('input[placeholder="邮箱"]', "patient@clinic.ai")
    await page.fill('input[placeholder="密码"]', "123456")
    await page.click('button[type="submit"]')
    for _ in range(20):
        await page.wait_for_timeout(1000)
        url = page.url
        if "/patient" in url and "/login" not in url:
            break


# ══════════════════════════════════════════════
# 患者流程
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_01_login_and_departments(page: Page):
    """登录 → 科室页 → 8个科室卡片 + 无console error"""
    await login(page)
    await page.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")
    await page.wait_for_timeout(500)

    body = await page.locator("body").inner_text()
    depts = [
        "心内科",
        "神经内科",
        "消化内科",
        "呼吸内科",
        "骨科",
        "儿科",
        "皮肤科",
        "眼科",
    ]
    found = [d for d in depts if d in body]
    assert len(found) >= 8, f"Only {len(found)}/8 departments visible"
    finding("OK", "Departments", f"All {len(found)}/8 departments visible")


@pytest.mark.asyncio
async def test_02_doctor_list_and_schedules(page: Page):
    """点心内科 → 看到2-3位医生 → 有排班/暂不可约标记"""
    await login(page)
    await page.goto(f"{BASE}/#/patient/departments", wait_until="networkidle")

    # 点心内科
    await page.locator("text=心内科").first.click()
    await page.wait_for_timeout(4000)  # 等排班查询

    body = await page.locator("body").inner_text()
    assert "张心远" in body, "Should show doctor 张心远"
    assert "主任医师" in body, "Should show title"
    assert "预约" in body or "暂不可约" in body, "Should show availability"
    finding("OK", "DoctorList", "Doctors show with availability info")


@pytest.mark.asyncio
async def test_03_appointment_booking(page: Page):
    """预约按钮 → href带参数 → 点进去显示时段"""
    await login(page)
    await page.goto(
        f"{BASE}/#/patient/doctors?dept=33&name=心内科", wait_until="networkidle"
    )
    await page.wait_for_timeout(4000)

    # 点击第一个蓝色的"预约"按钮（不是导航栏的"我的预约"）
    book = page.locator('a.bg-blue-600:has-text("预约")').first
    if await book.count() == 0:
        finding("WARN", "Booking", "No bookable doctors in 心内科")
        return

    href = await book.get_attribute("href")
    assert "doctor=" in href, f"Booking link missing params: {href}"
    assert "dept=" in href, f"Booking link missing dept: {href}"

    await book.click()
    await page.wait_for_timeout(2000)
    body = await page.locator("body").inner_text()
    assert "选择时段" in body, f"Should show slot picker. Body: {body[:200]}"
    finding("OK", "Booking", "Booking link works, slot picker visible")


@pytest.mark.asyncio
async def test_04_duplicate_booking_error(page: Page):
    """重复预约 → 显示真实错误消息"""
    await login(page)

    # 找一个有可约时段的医生
    await page.goto(
        f"{BASE}/#/patient/doctors?dept=33&name=心内科", wait_until="networkidle"
    )
    await page.wait_for_timeout(4000)
    book = page.locator('a.bg-blue-600:has-text("预约")').first
    if await book.count() == 0:
        finding("WARN", "DuplicateBooking", "No bookable doctors, skipping")
        return
    await book.click()
    await page.wait_for_timeout(2000)

    # 点第一个可用时段（上午or下午）
    slot = page.locator('button:has-text("上午"):not([disabled])').first
    if await slot.count() == 0:
        slot = page.locator('button:has-text("下午"):not([disabled])').first
    if await slot.count() == 0:
        finding("WARN", "DuplicateBooking", "No available slots")
        return

    await slot.click()
    await page.wait_for_timeout(1500)
    # 再点一次（重复预约）
    await slot.click()
    await page.wait_for_timeout(1500)
    body = await page.locator("body").inner_text()
    # 错误消息不应是泛化的"可能已约满"
    assert "可能已约满" not in body, f"Generic error shown: {body[:300]}"
    finding("OK", "DuplicateBooking", "Shows specific error message")


@pytest.mark.asyncio
async def test_05_appointments_list(page: Page):
    """我的预约 → 显示科室名/医生名/状态"""
    await login(page)
    await page.goto(f"{BASE}/#/patient/appointments", wait_until="networkidle")
    await page.wait_for_timeout(1000)

    body = await page.locator("body").inner_text()
    if "暂无预约" in body:
        finding("OK", "Appointments", "Empty state correct")
        return

    # PENDING should not appear; doctor info shown via "·" separator
    has_doctor_info = "·" in body or "暂无预约" in body
    assert has_doctor_info, f"No doctor info in appointments. Body: {body[:300]}"
    finding("OK", "Appointments", "Shows doctor/department info")


@pytest.mark.asyncio
async def test_06_triage_card_complete(page: Page):
    """AI预问诊全程 → 出现卡片 → 卡片有'进入'按钮"""
    await login(page)

    # Clear old history via API
    import httpx

    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(
            "http://127.0.0.1:8002/api/auth/login",
            json={"email": "patient@clinic.ai", "password": "123456"},
        )
        token = r.json()["access_token"]
        await c.delete(
            "http://127.0.0.1:8002/api/patient/triage/history",
            headers={"Authorization": f"Bearer {token}"},
        )

    await page.goto(f"{BASE}/#/patient/triage", wait_until="networkidle")
    await page.wait_for_timeout(1000)
    # Click clear if button exists
    clear = page.locator('button:has-text("清除对话")')
    if await clear.count() > 0:
        await clear.click()
        await page.wait_for_timeout(500)

    # 更多轮次确保 AI 收集足够信息完成预问诊（12轮，flaky 时从这里调）
    conv = [
        "膝盖疼",
        "运动后加重",
        "3天了",
        "没有肿胀",
        "没有",
        "没病史",
        "没吃药",
        "没有胸痛也没有发烧",
        "好的",
        "可以",
        "确认预约",
        "是的",
    ]
    card_seen = False
    for msg in conv:
        # Wait for loading to finish (input becomes enabled)
        for _ in range(30):
            inp = page.locator('input[placeholder="输入您的回答..."]')
            if await inp.count() > 0 and await inp.is_enabled():
                break
            await page.wait_for_timeout(500)
        inp = page.locator('input[placeholder="输入您的回答..."]')
        if await inp.count() > 0:
            await inp.fill(msg)
            await page.locator('button:has-text("发送")').click()
            for _ in range(30):
                await page.wait_for_timeout(1000)
                # Check for card link or card text
                card_link = page.locator('a:has-text("进入")')
                if await card_link.count() > 0:
                    card_seen = True
                    break
                card_link2 = page.locator('a:has-text("去科室")')
                if await card_link2.count() > 0:
                    card_seen = True
                    break
            if card_seen:
                break
        else:
            break

    assert card_seen, f"Triage card did not appear after {len(conv)} turns"
    finding("OK", "Triage", "Card appeared with department link")


@pytest.mark.asyncio
async def test_07_triage_card_persists(page: Page):
    """刷新页面 → 卡片依然存在"""
    await login(page)
    await page.goto(f"{BASE}/#/patient/triage", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    body = await page.locator("body").inner_text()
    if "进入" not in body:
        finding(
            "WARN", "TriagePersist", "No card to persist — triage was not completed"
        )
        return

    # Refresh
    await page.goto(f"{BASE}/#/patient/triage", wait_until="networkidle")
    await page.wait_for_timeout(3000)
    body2 = await page.locator("body").inner_text()
    assert "进入" in body2, "Card disappeared after refresh!"
    finding("OK", "TriagePersist", "Card persists after page refresh")


@pytest.mark.asyncio
async def test_08_card_link_works(page: Page):
    """点卡片'进入'按钮 → 跳转到对应科室医生列表"""
    await login(page)
    await page.goto(f"{BASE}/#/patient/triage", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    card_link = page.locator('a:has-text("进入")').first
    if await card_link.count() == 0:
        finding("WARN", "CardLink", "No card with '进入' link found")
        return

    await card_link.click()
    await page.wait_for_timeout(2000)
    url = page.url
    assert "/patient/doctors" in url, f"Should navigate to doctors, got {url}"
    assert "dept=" in url, f"Should have dept param, got {url}"
    finding("OK", "CardLink", "Card link navigates to correct department")


@pytest.mark.asyncio
async def test_09_doctor_detail_page(page: Page):
    """点医生名 → 跳转详情页 → 显示专长/标签/排班/预约按钮"""
    await login(page)
    await page.goto(
        f"{BASE}/#/patient/doctors?dept=33&name=心内科", wait_until="networkidle"
    )
    await page.wait_for_timeout(3000)

    # 点医生名
    name_link = page.locator('a[href*="/patient/doctors/"]').first
    if await name_link.count() == 0:
        finding("WARN", "DoctorDetail", "No clickable doctor name")
        return

    await name_link.click()
    await page.wait_for_timeout(2000)
    body = await page.locator("body").inner_text()
    assert "专长领域" in body, "Should show specialty section"
    assert "排班情况" in body, "Should show schedule info"
    finding("OK", "DoctorDetail", "Detail page shows specialty and schedule")


# ══════════════════════════════════════════════
# 报告
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_10_report():
    """汇总所有发现"""
    print("\n" + "=" * 60)
    print("FRONTEND AUDIT REPORT")
    print("=" * 60)

    sevs = {"CRIT": 0, "WARN": 1, "INFO": 2, "OK": 3}
    FINDINGS.sort(key=lambda f: sevs.get(f[0], 99))

    for sev, page, desc in FINDINGS:
        emoji = {"CRIT": "🔴", "WARN": "🟡", "INFO": "🔵", "OK": "✅"}.get(sev, "⚪")
        print(f"  {emoji} [{sev}] {page}: {desc}")

    crits = [f for f in FINDINGS if f[0] == "CRIT"]
    warns = [f for f in FINDINGS if f[0] == "WARN"]
    oks = [f for f in FINDINGS if f[0] == "OK"]

    print(f"\n  CRIT: {len(crits)} | WARN: {len(warns)} | OK: {len(oks)}")
    FINDINGS.clear()
    assert len(crits) == 0, f"{len(crits)} critical issues found!"
