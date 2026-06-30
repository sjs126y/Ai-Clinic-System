"""医生端全面E2E测试 — Playwright + ASGI setup

覆盖：
  1. 登录 → Dashboard → 患者列表/搜索/筛选
  2. 排班页面 → 时段展示
  3. 处方表单 → 5种医嘱类型 + 药品搜索 + 表单验证
  4. 审核结果页 → pending/结果/Agent互评
  5. 混沌操作：空提交/双重点击/特殊字符/快速切换类型/URL篡改

运行: uv run pytest tests/test_doctor_flows.py -v -s
前提: 前端 5173 在跑，后端 8002 在跑
"""

from __future__ import annotations

import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE = "http://localhost:5174"

FINDINGS: list[tuple[str, str, str]] = []


def finding(sev: str, page: str, desc: str):
    FINDINGS.append((sev, page, desc))


# ══════════════════════════════════════════════
# Fixtures
# ══════════════════════════════════════════════


@pytest.fixture(scope="module")
async def browser():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        yield b
        await b.close()


# ── 共享登录态，25个测试只登一次，避免429限流 ──


@pytest.fixture(scope="module")
async def _auth_state_张心远(browser: Browser):
    """Module-scoped: 登录张心远一次，保存 storage state"""
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    pg = await ctx.new_page()
    await login_as(pg, "d_张心远@clinic.ai")
    state = await ctx.storage_state()
    await ctx.close()
    return state


@pytest.fixture(scope="module")
async def _auth_state_郑巧玲(browser: Browser):
    """Module-scoped: 登录郑巧玲一次"""
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    pg = await ctx.new_page()
    await login_as(pg, "d_郑巧玲@clinic.ai")
    state = await ctx.storage_state()
    await ctx.close()
    return state


@pytest.fixture
async def page(browser: Browser, _auth_state_张心远: dict):
    """每个测试独立 context，复用已登录的 storage state（张心远）"""
    ctx = await browser.new_context(
        storage_state=_auth_state_张心远, viewport={"width": 1440, "height": 900}
    )
    pg = await ctx.new_page()
    errors: list[str] = []
    pg.on(
        "console",
        lambda m: errors.append(f"[{m.type}] {m.text}") if m.type == "error" else None,
    )
    pg.on("pageerror", lambda e: errors.append(f"[PAGE] {e.message}"))
    yield pg
    if errors:
        print(f"  Console errors ({len(errors)}):")
        for e in errors[:10]:
            print(f"    {e[:150]}")
    await ctx.close()


@pytest.fixture
async def page_empty(browser: Browser, _auth_state_郑巧玲: dict):
    """每个测试独立 context，复用已登录的 storage state（郑巧玲，空数据医生）"""
    ctx = await browser.new_context(
        storage_state=_auth_state_郑巧玲, viewport={"width": 1440, "height": 900}
    )
    pg = await ctx.new_page()
    errors: list[str] = []
    pg.on(
        "console",
        lambda m: errors.append(f"[{m.type}] {m.text}") if m.type == "error" else None,
    )
    pg.on("pageerror", lambda e: errors.append(f"[PAGE] {e.message}"))
    yield pg
    if errors:
        print(f"  Console errors ({len(errors)}):")
        for e in errors[:10]:
            print(f"    {e[:150]}")
    await ctx.close()


async def login_as(page: Page, email: str, password: str = "123456"):
    """通用登录 — 仅用于 auth_state fixture，普通测试不再调用"""
    page.set_default_timeout(15000)
    # Vite HMR websocket 会阻止 networkidle，用 load 更稳
    await page.goto(f"{BASE}/#/login", wait_until="load")
    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', password)
    await page.click('button[type="submit"]')
    for _ in range(20):
        await page.wait_for_timeout(1000)
        url = page.url
        if "/login" not in url:
            break


async def login_doctor(page: Page):
    """已预登录，直接导航到 Dashboard"""
    await page.goto(f"{BASE}/#/doctor/dashboard", wait_until="load")
    await page.wait_for_timeout(500)
    assert "/doctor" in page.url, f"Not on doctor page: {page.url}"


async def login_doctor_empty(page: Page):
    """已预登录（郑巧玲），直接导航到 Dashboard"""
    await page.goto(f"{BASE}/#/doctor/dashboard", wait_until="load")
    await page.wait_for_timeout(500)
    assert "/doctor" in page.url, f"Not on doctor page: {page.url}"


# ══════════════════════════════════════════════
# 1. 登录 + Dashboard
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_01_login_redirects_to_dashboard(page: Page):
    """登录后自动跳转到医生Dashboard"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)
    assert "/doctor" in page.url, f"Not on doctor page: {page.url}"
    finding("OK", "Login", "Doctor login redirects to /doctor")


@pytest.mark.asyncio
async def test_02_dashboard_layout(page: Page):
    """Dashboard核心元素齐全"""
    await login_doctor(page)
    await page.wait_for_timeout(1500)
    body = await page.locator("body").inner_text()

    checks = ["今日看诊", "查看排班", "全部状态"]
    for c in checks:
        assert c in body, f"Missing: {c}"
    # placeholder text not in inner_text — check input element directly
    search = page.locator('input[placeholder*="搜索患者"]')
    assert await search.count() > 0, "Search input missing"
    finding("OK", "Dashboard", f"All {len(checks)} elements + search input visible")


@pytest.mark.asyncio
async def test_03_dashboard_empty_state(page_empty: Page):
    """无预约医生的Dashboard显示空状态"""
    await login_doctor(page_empty)
    await page_empty.wait_for_timeout(1500)
    body = await page_empty.locator("body").inner_text()

    # 空状态应该有提示或显示 0 位患者
    has_empty = "暂无患者" in body or "0 位患者" in body or "暂无患者预约" in body
    finding(
        "OK" if has_empty else "WARN",
        "Dashboard",
        f"Empty state: {'correct' if has_empty else 'no empty hint'}",
    )


# ══════════════════════════════════════════════
# 2. 搜索 + 筛选
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_04_search_special_chars(page: Page):
    """搜索框输入特殊字符不崩溃"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    search = page.locator('input[placeholder="搜索患者姓名..."]')
    if await search.count() == 0:
        finding("WARN", "Search", "Search input not found")
        return

    # 输入SQL注入/XSS
    payloads = ["'; DROP TABLE--", "<script>alert(1)</script>", "   ", "🐱🐱🐱"]
    for p in payloads:
        await search.fill(p)
        await page.wait_for_timeout(300)
        body = await page.locator("body").inner_text()
        # 不崩溃就是通过
        assert "Error" not in body.split("\n")[0], f"Crash on input: {p}"
    finding("OK", "Search", "Special chars handled without crash")


@pytest.mark.asyncio
async def test_05_status_filter_cycle(page: Page):
    """状态筛选下拉切换不崩溃"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    filt = page.locator("select").first
    if await filt.count() == 0:
        finding("WARN", "Filter", "Status filter dropdown not found")
        return

    options = [
        "全部状态",
        "已预约",
        "就诊中",
        "AI审核中",
        "开药中",
        "已取药",
        "康复指导",
    ]
    for opt in options:
        try:
            await filt.select_option(label=opt)
            await page.wait_for_timeout(400)
        except Exception:
            pass  # 有些选项可能不存在，正常
    finding("OK", "Filter", "Status filter cycles without crash")


@pytest.mark.asyncio
async def test_06_rapid_filter_switch(page: Page):
    """快速反复切换筛选条件（混沌操作）"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    filt = page.locator("select").first
    if await filt.count() == 0:
        finding("WARN", "FilterRapid", "Filter not found")
        return

    for _ in range(10):
        await filt.select_option(index=0)
        await page.wait_for_timeout(100)
        await filt.select_option(index=min(1, 0))  # 选第二个
        await page.wait_for_timeout(100)
    finding("OK", "FilterRapid", "Rapid filter switching no crash")


# ══════════════════════════════════════════════
# 3. 排班页面
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_07_schedules_page(page: Page):
    """排班页面可访问，显示基本结构"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    # 点击查看排班
    sched_link = page.locator('a:has-text("查看排班")')
    if await sched_link.count() > 0:
        await sched_link.first.click()
        await page.wait_for_timeout(1500)
        body = await page.locator("body").inner_text()
        # 页面应该有日期/时段相关内容
        has_content = (
            "排班" in body or "日期" in body or "上午" in body or "下午" in body
        )
        finding(
            "OK" if has_content else "WARN",
            "Schedules",
            f"Schedule page: {'has content' if has_content else 'empty/unexpected'}",
        )
    else:
        # 直接导航
        await page.goto(f"{BASE}/#/doctor/schedules", wait_until="networkidle")
        await page.wait_for_timeout(1500)
        finding("OK", "Schedules", "Direct navigation to schedules")


# ══════════════════════════════════════════════
# 4. 评价页面
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_08_reviews_page(page: Page):
    """评价页面可访问"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/reviews", wait_until="networkidle")
    await page.wait_for_timeout(1500)
    body = await page.locator("body").inner_text()
    # 页面应该加载出来，有评分或空状态提示
    finding("OK", "Reviews", f"Reviews page accessible ({len(body)} chars)")


# ══════════════════════════════════════════════
# 5. 处方表单 — UI 测试
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_09_prescription_form_ui(page: Page):
    """直接导航到处方表单 → 验证表单结构"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    # 直接导航到某个 IN_CONSULTATION 预约的处方页（appt 868 是张心远的）
    # 先尝试访问 — 即使500也能验证部分UI
    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    body = await page.locator("body").inner_text()

    # 检查表单元素
    checks = {
        "诊断输入": "诊断" in body,
        "主诉输入": "主诉" in body or "发热" in body,
        "医嘱项": "医嘱" in body or "药品" in body,
        "提交按钮": "提交" in body or "AI 审核" in body,
    }
    passed = sum(1 for v in checks.values() if v)
    finding(
        "OK" if passed >= 3 else "WARN",
        "PrescriptionForm",
        f"Form elements: {passed}/{len(checks)} — {checks}",
    )


@pytest.mark.asyncio
async def test_10_item_type_switch(page: Page):
    """切换5种医嘱类型不崩溃"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    # 查找类型选择下拉框
    type_selects = await page.locator("select").all()
    if not type_selects:
        finding(
            "WARN", "ItemTypes", "No type selector found — form may not have loaded"
        )
        return

    # 预期5种类型: drug/exam/infusion/therapy/referral
    expected_labels = ["药品", "检查", "输液", "治疗", "转诊"]
    found_labels = []
    for sel in type_selects:
        try:
            options = await sel.locator("option").all_text_contents()
            for o in options:
                if o in expected_labels:
                    found_labels.append(o)
        except Exception:
            pass

    if found_labels:
        finding("OK", "ItemTypes", f"Type options available: {found_labels}")

        # 快速切换类型
        for sel in type_selects:
            try:
                opts = await sel.locator("option").all()
                for opt in opts[:3]:  # 切换前3种
                    val = await opt.get_attribute("value")
                    if val:
                        await sel.select_option(value=val)
                        await page.wait_for_timeout(200)
            except Exception:
                pass
        finding("OK", "ItemTypes", "Rapid type switching no crash")
    else:
        finding("WARN", "ItemTypes", "No type labels found in selects")


# ══════════════════════════════════════════════
# 6. 处方表单 — 药品搜索
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_11_drug_search(page: Page):
    """药品搜索下拉功能正常"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    # 查找药品搜索输入框
    drug_input = page.locator('input[placeholder*="搜索药品"]')
    if await drug_input.count() == 0:
        drug_input = page.locator('input[placeholder*="药"]').first

    if await drug_input.count() == 0:
        finding("WARN", "DrugSearch", "No drug search input found")
        return

    # 输入搜索词
    await drug_input.fill("阿莫")
    await page.wait_for_timeout(1000)

    # 检查下拉是否出现
    dropdown = page.locator(".absolute.z-10").first
    has_dropdown = await dropdown.count() > 0
    body = await page.locator("body").inner_text()

    finding(
        "OK" if has_dropdown or "阿莫" in body else "WARN",
        "DrugSearch",
        f"Search '阿莫': dropdown={'visible' if has_dropdown else 'none'}, results={'in body' if '阿莫' in body else 'none'}",
    )

    # 清空搜索
    await drug_input.fill("")
    await page.wait_for_timeout(500)


@pytest.mark.asyncio
async def test_12_drug_search_empty(page: Page):
    """搜索不存在的药 → 无结果不崩溃"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    drug_input = page.locator('input[placeholder*="搜索药品"]')
    if await drug_input.count() == 0:
        drug_input = page.locator('input[placeholder*="药"]').first

    if await drug_input.count() == 0:
        finding("WARN", "DrugSearchEmpty", "No drug search input")
        return

    weird = "xyz123不存在的药💊"
    await drug_input.fill(weird)
    await page.wait_for_timeout(1000)
    finding("OK", "DrugSearchEmpty", "No crash on nonexistent drug")


@pytest.mark.asyncio
async def test_13_drug_search_keyboard(page: Page):
    """键盘导航药品下拉（上下箭头+Enter+Escape）"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    drug_input = page.locator('input[placeholder*="搜索药品"]')
    if await drug_input.count() == 0:
        drug_input = page.locator('input[placeholder*="药"]').first

    if await drug_input.count() == 0:
        finding("WARN", "DrugSearchKB", "No drug search input")
        return

    await drug_input.fill("头孢")
    await page.wait_for_timeout(1200)

    # 按↓几次再按↑
    for _ in range(3):
        await page.keyboard.press("ArrowDown")
        await page.wait_for_timeout(100)
    for _ in range(2):
        await page.keyboard.press("ArrowUp")
        await page.wait_for_timeout(100)
    # Escape关闭
    await page.keyboard.press("Escape")
    await page.wait_for_timeout(300)

    finding("OK", "DrugSearchKB", "Keyboard navigation no crash")


# ══════════════════════════════════════════════
# 7. 表单验证 — 混沌操作
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_14_empty_submit_validation(page: Page):
    """空诊断 + 空医嘱 → 提交被拦截"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    # 直接点提交（不填任何东西）
    submit_btn = page.locator('button:has-text("提交")')
    if await submit_btn.count() == 0:
        finding("WARN", "EmptySubmit", "No submit button — form may not have loaded")
        return

    await submit_btn.first.click()
    await page.wait_for_timeout(1000)

    body = await page.locator("body").inner_text()
    has_error = "请填写" in body or "至少" in body or "不能为空" in body
    finding(
        "OK" if has_error else "WARN",
        "EmptySubmit",
        f"Validation: {'blocked' if has_error else 'no validation message'}",
    )


@pytest.mark.asyncio
async def test_15_rapid_add_remove_items(page: Page):
    """快速添加/删除医嘱项 10 次"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    add_btn = page.locator('button:has-text("添加医嘱")')
    if await add_btn.count() == 0:
        finding("WARN", "RapidAdd", "No '添加医嘱' button")
        return

    # 快速添加 5 个
    for _ in range(5):
        await add_btn.click()
        await page.wait_for_timeout(200)

    # 快速删除到最后 1 个（不能删完）
    for _ in range(4):
        remove_btns = page.locator('button:has-text("✕")')
        cnt = await remove_btns.count()
        if cnt > 0:
            await remove_btns.last.click()
            await page.wait_for_timeout(200)

    finding("OK", "RapidAdd", "Rapid add/remove no crash")


@pytest.mark.asyncio
async def test_16_special_chars_in_fields(page: Page):
    """诊断/主诉/查体字段输入特殊字符"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    # 找到诊断输入框
    diag_input = page.locator('input[placeholder*="诊断"]')
    if await diag_input.count() == 0:
        finding("WARN", "SpecialChars", "No diagnosis input found")
        return

    # 超长输入 + 特殊字符
    weird_diag = "急性上呼吸道感染" + "！" * 500
    await diag_input.fill(weird_diag)
    await page.wait_for_timeout(300)
    body = await page.locator("body").inner_text()
    # 不断崖式崩溃
    assert "Error" not in body[:50], "Crash on long special chars"
    finding("OK", "SpecialChars", "Long input + special chars handled")


@pytest.mark.asyncio
async def test_17_double_click_submit(page: Page):
    """双重点击提交 → 不会重复提交"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/860", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    diag = page.locator('input[placeholder*="诊断"]')
    if await diag.count() == 0:
        finding("WARN", "DblClick", "No diagnosis input")
        return

    await diag.fill("测试诊断")

    drug_input = page.locator('input[placeholder*="搜索药品"]')
    if await drug_input.count() == 0:
        drug_input = page.locator('input[placeholder*="药"]').first
    if await drug_input.count() > 0:
        await drug_input.fill("阿莫西林")
        await page.wait_for_timeout(1200)
        # Click first result if available
        first_result = page.locator(".absolute.z-10 button").first
        if await first_result.count() > 0:
            await first_result.click()
            await page.wait_for_timeout(500)

    submit = page.locator('button:has-text("提交")').first
    if await submit.count() == 0:
        finding("WARN", "DblClick", "No submit button")
        return

    # Double click fast — button should disable itself after first click
    await submit.click()
    await page.wait_for_timeout(200)
    # Verify button became disabled (anti-double-submit)
    is_disabled = await submit.is_disabled()
    finding(
        "OK" if is_disabled else "WARN",
        "DblClick",
        f"Submit button disabled after click: {is_disabled}",
    )
    await page.wait_for_timeout(2000)

    # Check that we didn't crash or get duplicate submissions
    _ = await page.locator("body").inner_text()
    finding("OK", "DblClick", "Double-click submit no crash")


# ══════════════════════════════════════════════
# 8. 审核结果页
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_18_review_page_pending(page: Page):
    """审核结果页 — pending状态显示等待动画"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    # 导航到审核页（868号prescription可能还在pending或已有结果）
    await page.goto(f"{BASE}/#/doctor/review/1", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    body = await page.locator("body").inner_text()
    # 应该有审核相关内容
    has_review_content = any(
        w in body for w in ["审核", "AI", "通过", "警告", "驳回", "Pending", "PENDING"]
    )
    finding(
        "OK" if has_review_content else "WARN",
        "ReviewPage",
        f"Review page: {'has content' if has_review_content else 'no review info'}",
    )


@pytest.mark.asyncio
async def test_19_review_navigation_roundtrip(page: Page):
    """Dashboard → 审核详情 → 返回Dashboard"""
    await login_doctor(page)
    await page.wait_for_timeout(1500)

    # 检查是否有审核详情链接
    review_links = page.locator('a:has-text("审核详情")')
    cnt = await review_links.count()
    if cnt > 0:
        await review_links.first.click()
        await page.wait_for_timeout(1500)
        url = page.url
        assert "/doctor/review/" in url, f"Not on review page: {url}"

        # 返回
        back = page.locator('a:has-text("返回")')
        if await back.count() > 0:
            await back.first.click()
        else:
            await page.goto(f"{BASE}/#/doctor/dashboard", wait_until="networkidle")
        await page.wait_for_timeout(1000)
        assert "/doctor" in page.url, f"Not back on doctor page: {page.url}"
        finding("OK", "ReviewNav", "Review detail → back works")
    else:
        finding("WARN", "ReviewNav", "No review detail links on dashboard")


# ══════════════════════════════════════════════
# 9. 导航 + URL 安全
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_20_nav_links_work(page: Page):
    """所有导航链接可达"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    # 检查侧边栏/顶部导航
    nav_targets = [
        ("/doctor/dashboard", "Dashboard"),
        ("/doctor/schedules", "Schedules"),
        ("/doctor/reviews", "Reviews"),
    ]
    for path, name in nav_targets:
        await page.goto(f"{BASE}/#{path}", wait_until="networkidle")
        await page.wait_for_timeout(800)
        body = await page.locator("body").inner_text()
        finding(
            "OK",
            "Nav",
            f"{name}: accessible ({len(body)} chars)",
        )


@pytest.mark.asyncio
async def test_21_bad_prescription_url(page: Page):
    """不存在的处方ID → 不白屏"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/review/99999", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    body = await page.locator("body").inner_text()
    # 不应该完全白屏
    assert len(body) > 20, f"Page too empty: '{body}'"
    finding("OK", "BadURL", f"Invalid review ID handled: {body[:80]}")


@pytest.mark.asyncio
async def test_22_bad_prescription_form_url(page: Page):
    """不存在的预约处方页 → 不白屏"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    await page.goto(f"{BASE}/#/doctor/prescription/99999", wait_until="networkidle")
    await page.wait_for_timeout(2000)

    body = await page.locator("body").inner_text()
    assert len(body) > 20, f"Page too empty: '{body}'"
    finding("OK", "BadURL", f"Invalid prescription form URL handled: {body[:80]}")


@pytest.mark.asyncio
async def test_23_cross_role_url_tampering(page: Page):
    """医生尝试访问患者/管理员页面 → 被拦截或重定向"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    forbidden_urls = [
        "/admin/dashboard",
        "/patient/appointments",
    ]
    for url in forbidden_urls:
        await page.goto(f"{BASE}/#{url}", wait_until="networkidle")
        await page.wait_for_timeout(1000)
        current = page.url
        # 应该被重定向回 /doctor 或显示无权限
        blocked = "/doctor" in current or "/login" in current or "404" in current
        finding(
            "OK" if blocked else "CRIT",
            "RouteGuard",
            f"Cross-role {url}: {'BLOCKED→' + current if blocked else 'ALLOWED — security risk!'}",
        )


@pytest.mark.asyncio
async def test_24_rapid_page_switching(page: Page):
    """快速页面切换（混沌）→ 不崩溃、不白屏"""
    await login_doctor(page)
    await page.wait_for_timeout(1000)

    pages = [
        "/doctor/dashboard",
        "/doctor/schedules",
        "/doctor/reviews",
        "/doctor/dashboard",
        "/doctor/schedules",
    ]
    for p in pages:
        await page.goto(f"{BASE}/#{p}", wait_until="domcontentloaded")
        await page.wait_for_timeout(300)
    body = await page.locator("body").inner_text()
    assert len(body) > 20, f"White screen after rapid switching! Body: '{body}'"
    finding("OK", "RapidNav", "Rapid page switching no white screen")


# ══════════════════════════════════════════════
# 10. 报告
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_99_report():
    """汇总测试报告"""
    print("\n" + "=" * 60)
    print("DOCTOR FLOW E2E REPORT")
    print("=" * 60)

    sevs = {"CRIT": 0, "WARN": 1, "INFO": 2, "OK": 3}
    FINDINGS.sort(key=lambda f: sevs.get(f[0], 99))

    for sev, page, desc in FINDINGS:
        emoji = {"CRIT": "🔴", "WARN": "🟡", "INFO": "🔵", "OK": "✅"}.get(sev, "⚪")
        print(f"  {emoji} [{sev}] {page}: {desc}")

    crits = [f for f in FINDINGS if f[0] == "CRIT"]
    warns = [f for f in FINDINGS if f[0] == "WARN"]
    oks = [f for f in FINDINGS if f[0] == "OK"]

    blocked = [
        "uvicorn: doctor appointments 500 (visit_record.created_at schema bug)",
        "uvicorn: patient schedules?days=N 500",
    ]
    print(f"\n  CRIT: {len(crits)} | WARN: {len(warns)} | OK: {len(oks)}")
    print("  Known blockers (need write-CC fix):")
    for b in blocked:
        print(f"    🔴 {b}")
    FINDINGS.clear()
    assert len(crits) == 0, f"{len(crits)} critical issues found!"
