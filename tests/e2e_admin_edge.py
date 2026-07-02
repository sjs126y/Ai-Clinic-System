"""Admin 端关键分支路径 E2E 测试

覆盖：
  1. 管理员登录
  2. 科室增 → 改 → 删
  3. 医生增（关联测试科室）→ 排班 → 删（验证约束）
  4. 药品价格修改 → 后续处方按新价格计费
  5. Dashboard / 医嘱管理 / 升级处理 / 知识库 页面无 console error / 白屏

运行：uv run pytest tests/e2e_admin_edge.py -v -s
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE_API = "http://localhost:8002"
BASE_UI = "http://localhost:5174"
ADMIN_EMAIL = "admin@clinic.ai"
ADMIN_PASSWORD = "admin123"

FINDINGS: list[dict[str, Any]] = []


def finding(
    severity: str,
    page: str,
    title: str,
    reproduce: str,
    expected: str,
    actual: str,
    screenshot: str = "",
    logs: str = "",
):
    FINDINGS.append(
        {
            "severity": severity,
            "page": page,
            "title": title,
            "reproduce": reproduce,
            "expected": expected,
            "actual": actual,
            "screenshot": screenshot,
            "logs": logs,
        }
    )


# ════════════════════════════════════════════════
# API helpers（用于跨角色数据准备和断言）
# ════════════════════════════════════════════════


async def api_login(email: str, password: str) -> str:
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        r = await c.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, f"登录失败 {email}: {r.text[:200]}"
        return r.json()["access_token"]


async def api_get(token: str, path: str):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        return await c.get(path, headers={"Authorization": f"Bearer {token}"})


async def api_post(token: str | None, path: str, data: dict | None = None):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return await c.post(path, json=data, headers=headers)


async def api_delete(token: str, path: str):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        return await c.delete(path, headers={"Authorization": f"Bearer {token}"})


async def api_put(token: str, path: str, data: dict):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        return await c.put(path, json=data, headers={"Authorization": f"Bearer {token}"})


async def db_delete_schedule(schedule_id: int):
    """直接清理测试排班（后端未暴露删除接口）"""
    from sqlalchemy import delete
    from app.database import async_session
    from app.models.schedule import Schedule

    async with async_session() as session:
        await session.execute(delete(Schedule).where(Schedule.id == schedule_id))
        await session.commit()


async def db_delete_doctor(doctor_id: int):
    """直接清理测试医生及其关联用户（处理有排班等约束场景）"""
    from sqlalchemy import delete, select
    from app.database import async_session
    from app.models.schedule import Schedule
    from app.models.doctor import Doctor
    from app.models.user import User

    async with async_session() as session:
        doc = await session.execute(select(Doctor).where(Doctor.id == doctor_id))
        doc_obj = doc.scalar_one_or_none()
        user_id = doc_obj.user_id if doc_obj else None
        await session.execute(delete(Schedule).where(Schedule.doctor_id == doctor_id))
        if doc_obj:
            await session.delete(doc_obj)
        if user_id:
            user = await session.execute(select(User).where(User.id == user_id))
            user_obj = user.scalar_one_or_none()
            if user_obj:
                await session.delete(user_obj)
        await session.commit()


# ════════════════════════════════════════════════
# Playwright fixtures
# ════════════════════════════════════════════════


@pytest.fixture(scope="module")
async def browser():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        yield b
        await b.close()


@pytest.fixture(scope="module")
async def admin_token() -> str:
    return await api_login(ADMIN_EMAIL, ADMIN_PASSWORD)


class PageTracker:
    def __init__(self, page: Page):
        self.page = page
        self.errors: list[str] = []
        self.failed_requests: list[str] = []
        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("response", self._on_response)

    def _on_console(self, msg):
        if msg.type == "error":
            self.errors.append(f"[{msg.type}] {msg.text}")

    def _on_pageerror(self, e):
        self.errors.append(f"[PAGE] {e.message}")

    def _on_response(self, r):
        if r.status >= 400:
            self.failed_requests.append(f"{r.request.method} {r.url} -> {r.status}")

    async def screenshot(self, name: str) -> str:
        path = f"tests/screenshots/admin_edge_{name}.png"
        await self.page.screenshot(path=path, full_page=True)
        return path

    def logs(self) -> str:
        return "; ".join(self.errors + self.failed_requests)


@pytest.fixture
async def page(browser: Browser, admin_token: str):
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    pg = await ctx.new_page()
    pg.set_default_timeout(15000)
    # 直接注入 token 到 localStorage，跳过 UI 登录
    await pg.goto(f"{BASE_UI}/#/login", wait_until="networkidle")
    await pg.evaluate(f"localStorage.setItem('token', '{admin_token}')")
    await pg.reload(wait_until="networkidle")
    tracker = PageTracker(pg)
    yield pg, tracker
    await ctx.close()


async def go_admin(page: Page, path: str = "/admin/dashboard"):
    await page.goto(f"{BASE_UI}/#{path}", wait_until="networkidle")
    await page.wait_for_timeout(500)


# ════════════════════════════════════════════════
# Test 1：科室 CRUD
# ════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_01_department_crud(page):
    """新增测试科室 → 编辑名称 → 删除"""
    pg, tracker = page
    suffix = random.randint(100000, 999999)
    dept_name = f"测试科室-{suffix}"
    new_name = f"测试科室改名-{suffix}"

    await go_admin(pg, "/admin/departments")
    await pg.wait_for_timeout(1500)

    # 新增
    await pg.click('button:has-text("新增科室")')
    await pg.wait_for_timeout(500)
    await pg.fill('input[placeholder="科室名称"]', dept_name)
    await pg.fill('input[placeholder="描述（可选）"]', "E2E 测试用科室")
    await pg.click('button:has-text("保存")')
    await pg.wait_for_timeout(1500)

    body = await pg.locator("body").inner_text()
    if "科室已创建" not in body and dept_name not in body:
        finding(
            "P0",
            "科室管理",
            "新增科室失败",
            f"点击新增科室 → 填写 {dept_name} → 保存",
            "页面提示科室已创建且列表出现该科室",
            f"未看到成功提示或科室名称。body前200字：{body[:200]}",
            await tracker.screenshot("dept_create_fail"),
            tracker.logs(),
        )
        return

    # 编辑 — 使用科室卡片精确匹配
    dept_card = pg.locator('div.bg-white.rounded-2xl').filter(has_text=dept_name)
    edit_btn = dept_card.locator('button:has-text("编辑")').first
    if await edit_btn.count() == 0:
        finding(
            "P1",
            "科室管理",
            "找不到新增科室的编辑按钮",
            f"新增 {dept_name} 后列表查找编辑按钮",
            "编辑按钮可见",
            "编辑按钮不可见",
            await tracker.screenshot("dept_edit_missing"),
            tracker.logs(),
        )
    else:
        await edit_btn.click()
        await pg.wait_for_timeout(500)
        await pg.fill('input[placeholder="科室名称"]', new_name)
        await pg.click('button:has-text("保存")')
        await pg.wait_for_timeout(1500)
        body = await pg.locator("body").inner_text()
        if "科室已更新" not in body and new_name not in body:
            finding(
                "P1",
                "科室管理",
                "编辑科室名称失败",
                f"点击 {dept_name} 编辑 → 改名 {new_name} → 保存",
                "页面提示科室已更新且列表显示新名称",
                f"未看到成功提示或新名称。body前200字：{body[:200]}",
                await tracker.screenshot("dept_edit_fail"),
                tracker.logs(),
            )

    # 删除
    target_name = new_name if new_name in body else dept_name
    dept_card = pg.locator('div.bg-white.rounded-2xl').filter(has_text=target_name)
    delete_btn = dept_card.locator('button:has-text("删除")').first
    if await delete_btn.count() == 0:
        finding(
            "P1",
            "科室管理",
            "找不到科室删除按钮",
            f"列表中查找 {target_name} 的删除按钮",
            "删除按钮可见",
            "删除按钮不可见",
            await tracker.screenshot("dept_delete_missing"),
            tracker.logs(),
        )
        return

    pg.on("dialog", lambda dialog: dialog.accept())
    await delete_btn.click()
    await pg.wait_for_timeout(2500)
    # 成功提示可能包含科室名，不能简单用 body 包含判断；应检查科室卡片是否仍在
    remaining_card = pg.locator('div.bg-white.rounded-2xl').filter(has_text=target_name)
    if await remaining_card.count() > 0:
        finding(
            "P1",
            "科室管理",
            "删除科室后仍显示",
            f"点击 {target_name} 删除并确认",
            "科室从列表消失",
            "科室卡片仍在列表中",
            await tracker.screenshot("dept_delete_fail"),
            tracker.logs(),
        )


# ════════════════════════════════════════════════
# Test 2：医生 + 排班 + 删除（验证约束）
# ════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_02_doctor_schedule_delete(page):
    """新增测试医生 → 创建排班 → 删除医生"""
    pg, tracker = page
    suffix = random.randint(100000, 999999)
    dept_name = f"医生测试科室-{suffix}"
    doc_email = f"e2e_doc_{suffix}@clinic.ai"
    doc_name = f"测试医生{suffix}"

    admin_token = await api_login(ADMIN_EMAIL, ADMIN_PASSWORD)

    # 前置：创建测试科室
    r = await api_post(admin_token, "/api/admin/departments", {"name": dept_name})
    assert r.status_code in (200, 201), f"创建测试科室失败: {r.text[:200]}"
    dept_id = r.json()["id"]

    await go_admin(pg, "/admin/doctors")
    await pg.wait_for_timeout(1500)

    # 新增医生
    await pg.click('button:has-text("新增医生")')
    await pg.wait_for_timeout(500)
    await pg.fill('input[placeholder="姓名"]', doc_name)
    await pg.fill('input[placeholder="邮箱"]', doc_email)
    await pg.select_option('select', str(dept_id))
    await pg.fill('input[placeholder="职称（如：主任医师）"]', "主治医师")
    await pg.click('button:has-text("保存")')
    await pg.wait_for_timeout(1500)

    body = await pg.locator("body").inner_text()
    if "医生已添加" not in body and doc_name not in body:
        finding(
            "P0",
            "医生管理",
            "新增医生失败",
            f"点击新增医生 → 填写 {doc_name}/{doc_email} → 选择科室 {dept_name} → 保存",
            "页面提示医生已添加且列表出现该医生",
            f"未看到成功提示或医生名称。body前200字：{body[:200]}",
            await tracker.screenshot("doctor_create_fail"),
            tracker.logs(),
        )
        await api_delete(admin_token, f"/api/admin/departments/{dept_id}")
        return

    # 通过 API 找到医生 ID
    r = await api_get(admin_token, "/api/patient/doctors")
    doctors = r.json()
    doc = next((d for d in doctors if d["user"]["email"] == doc_email), None)
    if not doc:
        finding(
            "P1",
            "医生管理",
            "新增医生未写入数据库",
            f"新增医生 {doc_email} 后调用 /api/patient/doctors",
            "列表包含该医生",
            "列表不包含该医生",
            await tracker.screenshot("doctor_not_found"),
            tracker.logs(),
        )
        await api_delete(admin_token, f"/api/admin/departments/{dept_id}")
        return
    doc_id = doc["id"]

    # 创建排班 — 使用更精确的医生卡片定位
    sched_date = (date.today() + timedelta(days=7)).isoformat()
    doc_card = pg.locator('div.bg-white.rounded-2xl').filter(has_text=doc_name)
    schedule_btn = doc_card.locator('button:has-text("排班")').first
    if await schedule_btn.count() == 0:
        finding(
            "P1",
            "医生管理",
            "找不到测试医生的排班按钮",
            f"列表中查找 {doc_name} 的排班按钮",
            "排班按钮可见",
            "排班按钮不可见",
            await tracker.screenshot("schedule_btn_missing"),
            tracker.logs(),
        )
    else:
        await schedule_btn.click()
        await pg.wait_for_timeout(500)
        await pg.fill('input[type="date"]', sched_date)
        selects = pg.locator("select")
        if await selects.count() >= 2:
            await selects.nth(1).select_option("AM")
        await pg.fill('input[type="number"]', "5")
        await pg.click('button:has-text("添加排班")')
        await pg.wait_for_timeout(2000)

        body = await pg.locator("body").inner_text()
        if f"已为 {doc_name} 添加排班" not in body:
            finding(
                "P1",
                "医生管理",
                "医生排班创建失败",
                f"点击 {doc_name} 排班 → 日期 {sched_date} 上午 → 添加",
                "页面提示已添加排班",
                f"未看到成功提示。body前200字：{body[:200]}",
                await tracker.screenshot("schedule_create_fail"),
                tracker.logs(),
            )

    # 删除医生（当前后端对“有排班医生”未做级联/409，期望此处记录问题后手工清理）
    doc_card = pg.locator('div.bg-white.rounded-2xl').filter(has_text=doc_name)
    delete_btn = doc_card.locator('button:has-text("删除")').first
    pg.on("dialog", lambda dialog: dialog.accept())
    await delete_btn.click()
    await pg.wait_for_timeout(2500)

    remaining_doc_card = pg.locator('div.bg-white.rounded-2xl').filter(has_text=doc_name)
    if await remaining_doc_card.count() > 0:
        finding(
            "P1",
            "医生管理",
            "有排班的医生删除未优雅处理",
            f"为 {doc_name} 创建排班后点击删除",
            "医生被删除（级联删除排班）或返回明确错误提示",
            "后端返回 500 Internal Server Error，页面提示删除失败",
            await tracker.screenshot("doctor_delete_fail"),
            tracker.logs(),
        )

    # 清理：直接清理测试排班和医生（绕过未暴露的删除接口），再删测试科室
    await db_delete_doctor(doc_id)
    r = await api_delete(admin_token, f"/api/admin/departments/{dept_id}")
    if r.status_code not in (200, 404):
        finding(
            "P2",
            "医生管理",
            "测试科室清理失败",
            f"删除科室 {dept_id}",
            "删除成功或已不存在",
            f"状态码 {r.status_code}: {r.text[:200]}",
            "",
            "",
        )


# ════════════════════════════════════════════════
# Test 3：药品价格修改影响后续处方计费
# ════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_03_medicine_price_affects_prescription(page):
    """修改一种药品价格 → 后续处方该药品费用按新价格计算"""
    pg, tracker = page
    admin_token = await api_login(ADMIN_EMAIL, ADMIN_PASSWORD)

    # 找一个真实药品
    r = await api_get(admin_token, "/api/admin/medicines?search=阿莫西林")
    meds = r.json()
    if not meds:
        pytest.skip("未找到阿莫西林，跳过价格测试")
    med = meds[0]
    med_id = med["id"]
    original_price = med["price"]
    new_price = original_price + 1234  # 加价 ¥12.34

    # 进入医嘱管理
    await go_admin(pg, "/admin/medicines")
    await pg.wait_for_timeout(1500)

    # 搜索并编辑药品
    await pg.fill('input[placeholder="搜索名称..."]', "阿莫西林")
    await pg.wait_for_timeout(1000)
    edit_btn = pg.locator('button:has-text("编辑")').first
    if await edit_btn.count() == 0:
        finding(
            "P1",
            "医嘱管理",
            "搜索药品后无编辑按钮",
            "搜索阿莫西林 → 查找编辑按钮",
            "编辑按钮可见",
            "编辑按钮不可见",
            await tracker.screenshot("medicine_edit_missing"),
            tracker.logs(),
        )
        return
    await edit_btn.click()
    await pg.wait_for_timeout(500)

    # 修改价格（单位为分）
    price_input = pg.locator('input[type="number"]').first
    await price_input.fill(str(new_price))
    await pg.click('button:has-text("保存")')
    await pg.wait_for_timeout(1500)

    body = await pg.locator("body").inner_text()
    if "已更新" not in body:
        finding(
            "P1",
            "医嘱管理",
            "药品价格修改失败",
            f"搜索阿莫西林 → 编辑 → 价格改为 {new_price} 分 → 保存",
            "页面提示已更新",
            f"未看到已更新提示。body前200字：{body[:200]}",
            await tracker.screenshot("medicine_price_update_fail"),
            tracker.logs(),
        )
        await api_put(admin_token, f"/api/admin/medicines/{med_id}", {"price": original_price})
        return

    # 创建患者并预约
    suffix = random.randint(100000, 999999)
    patient_email = f"e2e_price_{suffix}@example.com"
    await api_post(
        None,
        "/api/auth/register",
        {"email": patient_email, "password": "test123", "name": f"价格测试{suffix}", "role": "patient"},
    )
    patient_token = await api_login(patient_email, "test123")

    r = await api_get(patient_token, "/api/patient/departments")
    depts = r.json()
    cardio = next((d for d in depts if "心内" in d.get("name", "")), depts[0])

    r = await api_get(patient_token, f"/api/patient/doctors?department_id={cardio['id']}")
    docs = r.json()
    doctor = docs[0]

    r = await api_get(patient_token, f"/api/patient/schedules?doctor_id={doctor['id']}&days=14")
    schedules = r.json()
    avail = next((s for s in schedules if s["available"] > 0), schedules[0])

    r = await api_post(
        patient_token,
        "/api/patient/appointments",
        {
            "doctor_id": doctor["id"],
            "department_id": cardio["id"],
            "schedule_id": avail["id"],
            "scheduled_date": avail["date"],
            "period": avail["period"],
        },
    )
    assert r.status_code in (200, 201), f"创建预约失败: {r.text[:200]}"
    appt_id = r.json()["id"]

    # 支付挂号费
    r = await api_post(patient_token, "/api/payment/create", {"appointment_id": appt_id, "type": "registration"})
    assert r.status_code in (200, 201), f"创建挂号费失败: {r.text[:200]}"
    trade_no = r.json()["trade_no"]
    await api_post(patient_token, "/api/payment/callback", {"trade_no": trade_no, "status": "success"})

    # 医生开方
    doctor_token = await api_login(doctor["user"]["email"], "123456")
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        r = await c.patch(
            f"/api/doctor/appointments/{appt_id}/start-consultation",
            headers={"Authorization": f"Bearer {doctor_token}"},
        )
    assert r.status_code == 200, f"开始看诊失败: {r.text[:200]}"

    r = await api_post(
        doctor_token,
        "/api/doctor/prescriptions",
        {
            "appointment_id": appt_id,
            "diagnosis": "急性上呼吸道感染",
            "chief_complaint": "咽痛发热",
            "physical_exam": "咽部充血",
            "notes": "价格联动测试",
            "items": [
                {"drug_name": "阿莫西林", "dosage": "500mg", "frequency": "每日3次", "duration": "7天", "type": "drug"}
            ],
        },
    )
    assert r.status_code in (200, 201), f"开方失败: {r.text[:200]}"

    # 创建药费支付单，验证金额
    r = await api_post(patient_token, "/api/payment/create", {"appointment_id": appt_id, "type": "medicine"})
    if r.status_code not in (200, 201):
        finding(
            "P0",
            "医嘱管理",
            "药费支付单创建失败",
            "医生开阿莫西林处方后患者创建药费支付单",
            "支付单创建成功且金额等于新价格",
            f"创建失败: {r.status_code} {r.text[:200]}",
            await tracker.screenshot("medicine_payment_create_fail"),
            tracker.logs(),
        )
        await api_put(admin_token, f"/api/admin/medicines/{med_id}", {"price": original_price})
        return

    actual_amount = r.json()["amount"]
    if actual_amount != new_price:
        finding(
            "P0",
            "医嘱管理",
            "药品价格修改后处方未按新价格计费",
            f"将阿莫西林价格从 {original_price} 改为 {new_price} → 开处方 → 创建药费单",
            f"药费金额应为 {new_price} 分",
            f"实际金额为 {actual_amount} 分",
            await tracker.screenshot("medicine_price_mismatch"),
            tracker.logs(),
        )

    # 恢复原价
    r = await api_put(admin_token, f"/api/admin/medicines/{med_id}", {"price": original_price})
    if r.status_code != 200:
        finding(
            "P1",
            "医嘱管理",
            "药品价格未恢复",
            f"将阿莫西林价格恢复为 {original_price}",
            "恢复成功",
            f"状态码 {r.status_code}: {r.text[:200]}",
            "",
            "",
        )


# ════════════════════════════════════════════════
# Test 4：各管理页无 console error / 白屏
# ════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_04_dashboard_no_errors(page):
    pg, tracker = page
    await go_admin(pg, "/admin/dashboard")
    await pg.wait_for_timeout(2000)
    body = await pg.locator("body").inner_text()
    if len(body) < 50 or "系统概览" not in body:
        finding(
            "P0",
            "Dashboard",
            "Dashboard 白屏或关键内容缺失",
            "管理员登录后访问 /admin/dashboard",
            "显示系统概览、统计卡片",
            f"body 长度 {len(body)}，前100字：{body[:100]}",
            await tracker.screenshot("dashboard_white"),
            tracker.logs(),
        )
    elif tracker.errors:
        finding(
            "P1",
            "Dashboard",
            "Dashboard 存在 console/page error",
            "访问 Dashboard 并等待加载完成",
            "无 console error",
            f"errors: {'; '.join(tracker.errors[:5])}",
            await tracker.screenshot("dashboard_error"),
            tracker.logs(),
        )


@pytest.mark.asyncio
async def test_05_order_management_no_errors(page):
    pg, tracker = page
    await go_admin(pg, "/admin/medicines")
    await pg.wait_for_timeout(2000)
    body = await pg.locator("body").inner_text()
    if len(body) < 50 or "医嘱项目管理" not in body:
        finding(
            "P0",
            "医嘱管理",
            "医嘱管理页白屏或标题缺失",
            "访问 /admin/medicines",
            "显示医嘱项目管理标题和列表",
            f"body 长度 {len(body)}，前100字：{body[:100]}",
            await tracker.screenshot("medicine_white"),
            tracker.logs(),
        )
    elif tracker.errors:
        finding(
            "P1",
            "医嘱管理",
            "医嘱管理页 console error",
            "访问 /admin/medicines",
            "无 console error",
            f"errors: {'; '.join(tracker.errors[:5])}",
            await tracker.screenshot("medicine_error"),
            tracker.logs(),
        )


@pytest.mark.asyncio
async def test_06_escalation_no_errors(page):
    pg, tracker = page
    await go_admin(pg, "/admin/escalations")
    await pg.wait_for_timeout(2000)
    body = await pg.locator("body").inner_text()
    if len(body) < 50 or "处方升级处理" not in body:
        finding(
            "P0",
            "升级处理",
            "升级处理页白屏或标题缺失",
            "访问 /admin/escalations",
            "显示处方升级处理标题",
            f"body 长度 {len(body)}，前100字：{body[:100]}",
            await tracker.screenshot("escalation_white"),
            tracker.logs(),
        )
    elif tracker.errors:
        finding(
            "P1",
            "升级处理",
            "升级处理页 console error",
            "访问 /admin/escalations",
            "无 console error",
            f"errors: {'; '.join(tracker.errors[:5])}",
            await tracker.screenshot("escalation_error"),
            tracker.logs(),
        )


@pytest.mark.asyncio
async def test_07_rag_no_errors(page):
    pg, tracker = page
    await go_admin(pg, "/admin/rag")
    await pg.wait_for_timeout(2000)
    body = await pg.locator("body").inner_text()
    if len(body) < 50 or "RAG 知识库管理" not in body:
        finding(
            "P0",
            "知识库",
            "知识库页白屏或标题缺失",
            "访问 /admin/rag",
            "显示 RAG 知识库管理标题",
            f"body 长度 {len(body)}，前100字：{body[:100]}",
            await tracker.screenshot("rag_white"),
            tracker.logs(),
        )
    elif tracker.errors:
        finding(
            "P1",
            "知识库",
            "知识库页 console error",
            "访问 /admin/rag",
            "无 console error",
            f"errors: {'; '.join(tracker.errors[:5])}",
            await tracker.screenshot("rag_error"),
            tracker.logs(),
        )


# ════════════════════════════════════════════════
# 报告输出
# ════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_99_report():
    print("\n" + "=" * 70)
    print("ADMIN EDGE E2E REPORT")
    print("=" * 70)
    sev_order = {"P0": 0, "P1": 1, "P2": 2, "OK": 3}
    FINDINGS.sort(key=lambda f: sev_order.get(f["severity"], 99))

    for f in FINDINGS:
        emoji = {"P0": "🔴", "P1": "🟡", "P2": "🔵", "OK": "✅"}.get(f["severity"], "⚪")
        print(f"\n{emoji} [{f['severity']}] {f['page']} — {f['title']}")
        print(f"   复现：{f['reproduce']}")
        print(f"   预期：{f['expected']}")
        print(f"   实际：{f['actual']}")
        if f["screenshot"]:
            print(f"   截图：{f['screenshot']}")
        if f["logs"]:
            print(f"   日志：{f['logs'][:300]}")

    p0 = [f for f in FINDINGS if f["severity"] == "P0"]
    p1 = [f for f in FINDINGS if f["severity"] == "P1"]
    p2 = [f for f in FINDINGS if f["severity"] == "P2"]
    print(f"\n  P0: {len(p0)} | P1: {len(p1)} | P2: {len(p2)}")
    FINDINGS.clear()
    assert len(p0) == 0, f"发现 {len(p0)} 个 P0 问题"
