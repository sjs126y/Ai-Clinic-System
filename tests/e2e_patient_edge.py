"""Patient 端关键分支路径 E2E 测试

覆盖：
1. 新患者注册/登录（随机邮箱，密码 test123）
2. 预约成功 → 取消预约 → 再次预约同一时段（验证余量正确回滚）
3. 预问诊问到第 2-3 题 → 切到“我的预约”页面 → 回到预问诊 → 能继续作答且历史不丢
4. 预问诊完成得到推荐卡片 → 切走再回来 → 卡片仍显示
5. 预问诊完成后点“清除对话” → 刷新 → 卡片仍从 profile 兜底显示
6. 未支付挂号费时尝试创建药费支付单（应被拒绝或无法操作）
7. 挂号费支付单创建后重复创建（应 409）
8. 患者查看被 BLOCK 的处方详情页，确认能看到 AI 审核详情且三辩有内容

运行：uv run pytest tests/e2e_patient_edge.py -v -s
前提：后端 8002、前端 5174、Celery worker 已启动
"""

from __future__ import annotations

import asyncio
import random
import string
from datetime import date, datetime, timedelta
from typing import Any

import httpx
import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE_URL = "http://localhost:5174"
API_URL = "http://localhost:8002/api"
DOCTOR_EMAIL = "d_张心远@clinic.ai"
DOCTOR_PASSWORD = "123456"

# 收集测试产物用于清理
TEST_STATE: dict[str, Any] = {
    "users": [],
    "appointments": [],
    "payments": [],
    "prescriptions": [],
}
FINDINGS: list[dict[str, Any]] = []


def log_finding(
    severity: str,
    title: str,
    repro: str,
    expected: str,
    actual: str,
    screenshot: str | None = None,
    console: list[str] | None = None,
    network: list[str] | None = None,
):
    FINDINGS.append(
        {
            "severity": severity,
            "title": title,
            "repro": repro,
            "expected": expected,
            "actual": actual,
            "screenshot": screenshot,
            "console": console or [],
            "network": network or [],
        }
    )


# ══════════════════════════════════════════════
# HTTP 辅助
# ══════════════════════════════════════════════


async def http_register(email: str, password: str, name: str) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(
            f"{API_URL}/auth/register",
            json={"email": email, "password": password, "name": name, "role": "patient"},
        )
        return {"status": r.status_code, "json": r.json() if r.status_code < 500 else r.text}


async def http_login(email: str, password: str) -> str:
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(
            f"{API_URL}/auth/login", json={"email": email, "password": password}
        )
        if r.status_code != 200:
            raise RuntimeError(f"Login failed for {email}: {r.status_code} {r.text}")
        return r.json()["access_token"]


async def http_find_schedule() -> dict[str, Any]:
    """找一个有余量的医生排班（优先张心远）"""
    async with httpx.AsyncClient(timeout=120) as c:
        # 优先使用张心远
        try:
            d_token = await http_login(DOCTOR_EMAIL, DOCTOR_PASSWORD)
        except Exception:
            d_token = None
        p_token = await http_login("patient@clinic.ai", "123456")
        p_h = {"Authorization": f"Bearer {p_token}"}
        depts = (await c.get(f"{API_URL}/patient/departments", headers=p_h)).json()
        dept_map = {d["name"]: d["id"] for d in depts}
        # 张心远是心内科
        docs = (
            await c.get(
                f"{API_URL}/patient/doctors?department_id={dept_map.get('心内科', 1)}",
                headers=p_h,
            )
        ).json()
        target = next((d for d in docs if d.get("user", {}).get("email") == DOCTOR_EMAIL), None)
        if not target and docs:
            target = docs[0]
        assert target, "No doctor found"
        doctor_id = target["id"]
        # 查未来 7 天排班
        for days in [7, 14, 21]:
            scheds = (
                await c.get(
                    f"{API_URL}/patient/schedules?doctor_id={doctor_id}&days={days}",
                    headers=p_h,
                )
            ).json()
            avail = [s for s in scheds if s.get("available", 0) > 0]
            if avail:
                return {"doctor": target, "schedule": avail[0]}
        raise RuntimeError("No available schedule")


async def http_create_appointment(token: str, doctor_id: int, dept_id: int, sched: dict) -> int:
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(
            f"{API_URL}/patient/appointments",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "doctor_id": doctor_id,
                "department_id": dept_id,
                "schedule_id": sched["id"],
                "scheduled_date": sched["date"],
                "period": sched["period"],
            },
        )
        if r.status_code != 201:
            raise RuntimeError(f"Create appointment failed: {r.status_code} {r.text}")
        return r.json()["id"]


async def http_cancel_appointment(token: str, appt_id: int) -> None:
    async with httpx.AsyncClient(timeout=120) as c:
        await c.patch(
            f"{API_URL}/patient/appointments/{appt_id}/cancel",
            headers={"Authorization": f"Bearer {token}"},
        )


async def http_pay_registration(token: str, appt_id: int) -> None:
    """创建挂号费支付单并模拟支付成功"""
    async with httpx.AsyncClient(timeout=120) as c:
        h = {"Authorization": f"Bearer {token}"}
        r = await c.post(f"{API_URL}/payment/create", headers=h, json={"appointment_id": appt_id, "type": "registration"})
        if r.status_code != 201:
            raise RuntimeError(f"Create registration payment failed: {r.status_code} {r.text}")
        payment = r.json()
        TEST_STATE["payments"].append(payment["id"])
        r2 = await c.post(
            f"{API_URL}/payment/callback",
            json={"trade_no": payment["trade_no"], "status": "success", "amount": payment["amount"]},
        )
        if r2.status_code not in (200, 201):
            raise RuntimeError(f"Payment callback failed: {r2.status_code} {r2.text}")


async def http_complete_triage(token: str, max_seconds: int = 120) -> dict[str, Any] | None:
    """通过 API 完成预问诊，返回卡片数据；失败返回 None"""
    messages = [
        "我肚子疼",
        "肚脐周围",
        "今天早上开始的",
        "没有",
        "没有发烧",
        "没有病史",
        "没吃过药",
        "没有胸闷也没有头晕",
        "好的",
        "可以",
        "请直接给我推荐科室",
    ]
    async with httpx.AsyncClient(timeout=120) as c:
        h = {"Authorization": f"Bearer {token}"}
        start = asyncio.get_event_loop().time()
        last_data: dict[str, Any] | None = None
        for msg in messages:
            if asyncio.get_event_loop().time() - start > max_seconds:
                break
            r = await c.post(f"{API_URL}/patient/triage/start", headers=h, params={"message": msg})
            if r.status_code != 200:
                print(f"  triage start failed: {r.status_code} {r.text[:200]}")
                break
            data = r.json()
            last_data = data
            if data.get("type") == "complete":
                return data.get("data", {})
            # 等回复稳定
            await asyncio.sleep(0.8)
        # 尝试从历史兜底读取卡片
        r_hist = await c.get(f"{API_URL}/patient/triage/history", headers=h)
        if r_hist.status_code == 200:
            hist = r_hist.json()
            if hist.get("card"):
                return hist["card"]
        # 最后再发几次确认
        for _ in range(10):
            if asyncio.get_event_loop().time() - start > max_seconds:
                break
            r = await c.post(f"{API_URL}/patient/triage/answer", headers=h, params={"answer": "请推荐科室"})
            if r.status_code == 200:
                data = r.json()
                if data.get("type") == "complete":
                    return data.get("data", {})
            await asyncio.sleep(0.8)
        # 最后再读一次历史
        r_hist = await c.get(f"{API_URL}/patient/triage/history", headers=h)
        if r_hist.status_code == 200:
            hist = r_hist.json()
            if hist.get("card"):
                return hist["card"]
        print(f"  triage did not complete, last={last_data}")
        return None


async def http_create_blocked_prescription(appt_id: int) -> int:
    """以张心远医生身份开方并触发 BLOCK，返回 prescription_id"""
    d_token = await http_login(DOCTOR_EMAIL, DOCTOR_PASSWORD)
    h = {"Authorization": f"Bearer {d_token}"}
    async with httpx.AsyncClient(timeout=120) as c:
        # 开始看诊
        r = await c.patch(f"{API_URL}/doctor/appointments/{appt_id}/start-consultation", headers=h)
        if r.status_code != 200:
            raise RuntimeError(f"Start consultation failed: {r.status_code} {r.text}")
        # 开明显不匹配的处方：诊断骨折 + 眼科用药/化疗药
        # 先用阿莫西林+布洛芬这种常见组合，如果 LLM 不 block，再换更极端的
        payload = {
            "appointment_id": appt_id,
            "diagnosis": "右桡骨远端闭合性骨折",
            "chief_complaint": "摔倒后右手腕疼痛畸形2小时",
            "physical_exam": "右腕肿胀、畸形，活动受限",
            "notes": "",
            "items": [
                {
                    "drug_name": "环磷酰胺",
                    "dosage": "500mg",
                    "frequency": "每日一次",
                    "duration": "7天",
                    "type": "drug",
                    "extra": {},
                },
                {
                    "drug_name": "阿托品滴眼液",
                    "dosage": "1滴",
                    "frequency": "每日三次",
                    "duration": "7天",
                    "type": "drug",
                    "extra": {},
                },
            ],
        }
        r = await c.post(f"{API_URL}/doctor/prescriptions", headers=h, json=payload)
        if r.status_code != 201:
            raise RuntimeError(f"Create prescription failed: {r.status_code} {r.text}")
        pres_id = r.json()["id"]
        # 轮询审核结果，最多 90 秒
        for i in range(90):
            await asyncio.sleep(1)
            r = await c.get(f"{API_URL}/doctor/prescriptions/{pres_id}/review", headers=h)
            data = r.json()
            if data.get("review_outcome") != "PENDING":
                if data.get("review_outcome") != "BLOCK":
                    raise RuntimeError(f"Expected BLOCK but got {data.get('review_outcome')}")
                return pres_id
        raise RuntimeError("Review timeout")


async def http_cleanup() -> None:
    """删除测试产生的用户及其关联数据"""
    if not TEST_STATE["users"]:
        return
    async with httpx.AsyncClient(timeout=120) as c:
        # 用 admin 账号或已存在账号登录清理；这里用第一个 patient 的 token 只能取消自己的预约
        # 简化：对每个 patient token 取消并删除预约
        for email in TEST_STATE["users"]:
            try:
                token = await http_login(email, "test123")
            except Exception:
                continue
            h = {"Authorization": f"Bearer {token}"}
            appts = (await c.get(f"{API_URL}/patient/appointments", headers=h)).json()
            for a in appts:
                try:
                    await c.patch(
                        f"{API_URL}/patient/appointments/{a['id']}/cancel", headers=h
                    )
                except Exception:
                    pass


# ══════════════════════════════════════════════
# Playwright fixtures
# ══════════════════════════════════════════════


@pytest.fixture(scope="module")
async def browser():
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        yield b
        await b.close()


async def _collect_logs(page: Page) -> tuple[list[str], list[str]]:
    console_logs: list[str] = []
    network_logs: list[str] = []

    def on_console(msg):
        if msg.type == "error":
            console_logs.append(f"[{msg.type}] {msg.text}")

    def on_request_failed(req):
        if req.failure():
            network_logs.append(f"FAILED {req.method} {req.url} {req.failure().get('errorText', '')}")

    def on_response(resp):
        if resp.status >= 400:
            network_logs.append(f"{resp.status} {resp.request.method} {resp.url}")

    page.on("console", on_console)
    page.on("requestfailed", on_request_failed)
    page.on("response", on_response)
    return console_logs, network_logs


async def screenshot(page: Page, name: str) -> str:
    path = f"tests/screenshots/e2e_patient_edge_{name}.png"
    await page.screenshot(path=path, full_page=True)
    return path


async def go(page: Page, path: str, wait_ms: int = 800):
    await page.goto(f"{BASE_URL}/#{path}", wait_until="load")
    await page.wait_for_timeout(wait_ms)


async def login_patient(page: Page, email: str, password: str):
    await go(page, "/login")
    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', password)
    await page.click('button[type="submit"]')
    # 等待跳转
    for _ in range(20):
        await page.wait_for_timeout(500)
        if "/patient" in page.url and "/login" not in page.url:
            break


async def register_patient(page: Page, email: str, password: str, name: str) -> bool:
    """返回是否注册成功（已存在也视为可用）"""
    await go(page, "/login")
    reg_btn = page.locator('button:has-text("注册")')
    if await reg_btn.count() == 0:
        return False
    await reg_btn.click()
    await page.wait_for_timeout(300)
    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', password)
    await page.fill('input[placeholder="姓名"]', name)
    await page.click('button[type="submit"]')
    for _ in range(20):
        await page.wait_for_timeout(500)
        if "/patient" in page.url and "/login" not in page.url:
            return True
    body = await page.locator("body").inner_text()
    return "已存在" in body or "注册成功" in body or "/patient" in page.url


async def set_token_in_page(page: Page, token: str, user: dict[str, Any]):
    """直接通过 localStorage 设置登录态，用于跳过 UI 登录做 API 驱动验证"""
    await page.evaluate(
        """({token, user}) => {
            localStorage.setItem('token', token);
            localStorage.setItem('user', JSON.stringify(user));
        }""",
        {"token": token, "user": user},
    )


# ══════════════════════════════════════════════
# Tests
# ══════════════════════════════════════════════


@pytest.mark.asyncio
async def test_01_register_and_login(browser: Browser):
    """新患者注册/登录（随机邮箱，密码 test123）"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    name = f"E2E{random.randint(1000, 9999)}"
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    TEST_STATE["users"].append(email)

    try:
        ok = await register_patient(page, email, "test123", name)
        if not ok:
            # 可能邮箱冲突，再试一次
            email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
            TEST_STATE["users"][-1] = email
            ok = await register_patient(page, email, "test123", name)
        assert ok, f"Register/login failed, url={page.url}, body={(await page.locator('body').inner_text())[:200]}"
        assert "/patient/departments" in page.url or "/patient" in page.url
        shot = await screenshot(page, "01_register_login")
        if console or network:
            log_finding(
                "P2" if any("401" not in e for e in (console + network)) else "INFO",
                "注册/登录页面",
                "新患者注册/登录流程",
                "无 console/network 错误",
                f"console={console[:3]}, network={network[:3]}",
                screenshot=shot,
                console=console,
                network=network,
            )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_02_book_cancel_rebook_same_slot(browser: Browser):
    """预约成功 → 取消预约 → 再次预约同一时段（验证余量正确回滚）"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    token = await http_login(email, "test123")

    sched_info = await http_find_schedule()
    doctor = sched_info["doctor"]
    sched = sched_info["schedule"]
    initial_available = sched["available"]

    appt_id = await http_create_appointment(token, doctor["id"], doctor["department_id"], sched)
    TEST_STATE["appointments"].append(appt_id)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        # 进入预约列表确认存在
        await go(page, "/patient/appointments")
        body = await page.locator("body").inner_text()
        if str(appt_id) not in body and doctor["user"]["name"] not in body:
            log_finding(
                "P1",
                "我的预约列表",
                f"预约成功后访问 /patient/appointments",
                "列表中显示刚创建的预约",
                "未显示",
                screenshot=await screenshot(page, "02_appt_list_missing"),
                console=console,
                network=network,
            )

        # 取消预约（通过前端按钮）
        cancel_btn = page.locator('button:has-text("取消")').first
        if await cancel_btn.count() > 0:
            await cancel_btn.click()
            await page.wait_for_timeout(1000)
        else:
            await http_cancel_appointment(token, appt_id)

        # 验证列表中该预约消失或状态变化
        await page.reload(wait_until="load")
        await page.wait_for_timeout(800)
        body2 = await page.locator("body").inner_text()
        # 列表过滤了 CANCELLED，所以应不再显示
        if doctor["user"]["name"] in body2 and str(appt_id) in body2:
            log_finding(
                "P1",
                "取消预约",
                f"取消预约 {appt_id} 后刷新列表",
                "已取消预约不再显示",
                "仍然显示",
                screenshot=await screenshot(page, "02_cancel_still_visible"),
                console=console,
                network=network,
            )

        # 再次预约同一时段
        appt2_id = await http_create_appointment(token, doctor["id"], doctor["department_id"], sched)
        TEST_STATE["appointments"].append(appt2_id)

        # 前端验证
        await go(page, f"/patient/appointments/{appt2_id}")
        body3 = await page.locator("body").inner_text()
        if "预约信息" not in body3:
            log_finding(
                "P1",
                "再次预约同一时段",
                f"取消后再次预约 doctor={doctor['id']} schedule={sched['id']}",
                "能成功创建并显示详情",
                f"详情页未正常显示: {body3[:200]}",
                screenshot=await screenshot(page, "02_rebook_detail"),
                console=console,
                network=network,
            )

        # 余量检查：两次预约后，最终剩余应等于 initial - 1（第二次）
        async with httpx.AsyncClient(timeout=120) as c:
            h = {"Authorization": f"Bearer {token}"}
            scheds = (
                await c.get(
                    f"{API_URL}/patient/schedules?doctor_id={doctor['id']}&days=14",
                    headers=h,
                )
            ).json()
            same = next(
                (s for s in scheds if s["id"] == sched["id"]), None
            )
            if same and same["available"] != initial_available - 1:
                log_finding(
                    "P0",
                    "排班余量回滚",
                    f"初始余量 {initial_available}，预约→取消→再预约",
                    f"最终余量应为 {initial_available - 1}",
                    f"实际 {same['available']}",
                    screenshot=await screenshot(page, "02_slot_count"),
                )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_03_triage_switch_page_preserve_history(browser: Browser):
    """预问诊问到第 2-3 题 → 切到“我的预约”页面 → 回到预问诊 → 能继续作答且历史不丢"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        await go(page, "/patient/triage")
        # 先发第一条消息触发 LLM 提问
        inp = page.locator('input[placeholder="输入您的回答..."]')
        send = page.locator('button:has-text("发送")')
        if await inp.count() == 0 or await send.count() == 0:
            log_finding(
                "P0",
                "预问诊页面",
                "进入 /patient/triage",
                "存在输入框和发送按钮",
                "未找到输入框或发送按钮",
                screenshot=await screenshot(page, "03_triage_no_input"),
                console=console,
                network=network,
            )
            return

        await inp.fill("我肚子疼")
        await send.click()
        # 等待第一轮回复
        for _ in range(45):
            await page.wait_for_timeout(1000)
            body = await page.locator("body").inner_text()
            if "AI 正在思考" not in body:
                break

        # 再回答一次，形成第 2-3 轮
        await inp.fill("肚脐周围")
        await send.click()
        for _ in range(45):
            await page.wait_for_timeout(1000)
            body = await page.locator("body").inner_text()
            if "AI 正在思考" not in body:
                break

        history_before = await page.locator("body").inner_text()
        # 切换到我的预约
        await go(page, "/patient/appointments")
        await page.wait_for_timeout(500)
        # 切回预问诊
        await go(page, "/patient/triage")
        await page.wait_for_timeout(1500)
        history_after = await page.locator("body").inner_text()

        if "肚子疼" not in history_after or "肚脐周围" not in history_after:
            log_finding(
                "P1",
                "预问诊历史丢失",
                "预问诊 2-3 轮后切到我的预约再回来",
                "历史消息保留",
                f"历史丢失。before 长度={len(history_before)} after 长度={len(history_after)}",
                screenshot=await screenshot(page, "03_triage_history_lost"),
                console=console,
                network=network,
            )

        # 尝试继续作答
        inp2 = page.locator('input[placeholder="输入您的回答..."]')
        send2 = page.locator('button:has-text("发送")')
        if await inp2.count() > 0 and await send2.count() > 0:
            await inp2.fill("今天开始的")
            await send2.click()
            for _ in range(45):
                await page.wait_for_timeout(1000)
                body = await page.locator("body").inner_text()
                if "AI 正在思考" not in body:
                    break
            final_body = await page.locator("body").inner_text()
            if "今天开始的" not in final_body:
                log_finding(
                    "P1",
                    "预问诊无法继续",
                    "切换页面后继续在预问诊输入",
                    "能继续作答",
                    "新消息未出现在历史中",
                    screenshot=await screenshot(page, "03_triage_cannot_continue"),
                    console=console,
                    network=network,
                )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_04_triage_card_persists_across_navigation(browser: Browser):
    """预问诊完成得到推荐卡片 → 切走再回来 → 卡片仍显示"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    token = await http_login(email, "test123")
    card = await http_complete_triage(token, max_seconds=90)
    if not card or not card.get("recommended_department"):
        log_finding(
            "P1",
            "预问诊卡片未出现",
            "通过 API 完成预问诊",
            "返回 complete 卡片数据",
            f"card={card}",
        )
        return

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        await go(page, "/patient/triage")
        await page.wait_for_timeout(1500)
        body = await page.locator("body").inner_text()
        if "进入" not in body and "去科室列表预约" not in body and card.get("recommended_department", "") not in body:
            log_finding(
                "P1",
                "预问诊完成页面未显示卡片",
                "API 完成预问诊后访问 /patient/triage",
                "页面显示推荐卡片",
                "未显示",
                screenshot=await screenshot(page, "04_page_no_card"),
                console=console,
                network=network,
            )
            return

        # 切走再回来
        await go(page, "/patient/departments")
        await go(page, "/patient/triage")
        await page.wait_for_timeout(1500)
        body2 = await page.locator("body").inner_text()
        if "进入" not in body2 and "去科室列表预约" not in body2 and card.get("recommended_department", "") not in body2:
            log_finding(
                "P1",
                "预问诊卡片切走后丢失",
                "得到卡片后切到科室页再回预问诊",
                "卡片仍然显示",
                "卡片丢失",
                screenshot=await screenshot(page, "04_card_lost"),
                console=console,
                network=network,
            )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_05_triage_card_fallback_after_clear(browser: Browser):
    """预问诊完成后点“清除对话” → 刷新 → 卡片仍从 profile 兜底显示"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    token = await http_login(email, "test123")
    card = await http_complete_triage(token, max_seconds=90)
    if not card or not card.get("recommended_department"):
        log_finding(
            "P1",
            "预问诊卡片未出现",
            "通过 API 完成预问诊",
            "返回 complete 卡片数据",
            f"card={card}",
        )
        return

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        await go(page, "/patient/triage")
        await page.wait_for_timeout(1500)

        # 点击清除对话
        clear_btn = page.locator('button:has-text("清除对话")')
        if await clear_btn.count() > 0:
            await clear_btn.click()
            await page.wait_for_timeout(800)
        else:
            log_finding(
                "P1",
                "清除对话按钮缺失",
                "预问诊完成后",
                "存在清除对话按钮",
                "未找到",
                screenshot=await screenshot(page, "05_no_clear_btn"),
                console=console,
                network=network,
            )
            return

        # 刷新
        await page.reload(wait_until="load")
        await page.wait_for_timeout(2000)
        body = await page.locator("body").inner_text()
        if "进入" not in body and "去科室列表预约" not in body and card.get("recommended_department", "") not in body:
            log_finding(
                "P1",
                "清除对话后卡片未兜底",
                "预问诊完成→清除对话→刷新",
                "卡片从 profile 兜底显示",
                "卡片未显示",
                screenshot=await screenshot(page, "05_clear_no_fallback"),
                console=console,
                network=network,
            )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_06_cannot_create_medicine_payment_before_registration(browser: Browser):
    """未支付挂号费时尝试创建药费支付单（应被拒绝或无法操作）"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    token = await http_login(email, "test123")
    sched_info = await http_find_schedule()
    appt_id = await http_create_appointment(
        token, sched_info["doctor"]["id"], sched_info["doctor"]["department_id"], sched_info["schedule"]
    )
    TEST_STATE["appointments"].append(appt_id)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        await go(page, f"/patient/appointments/{appt_id}")
        # 前端 PENDING 状态不应有支付药费按钮
        body = await page.locator("body").inner_text()
        if "支付药费" in body:
            log_finding(
                "P1",
                "未支付挂号费出现药费按钮",
                f"预约 {appt_id} 状态 PENDING",
                "不应出现支付药费按钮",
                "出现了支付药费按钮",
                screenshot=await screenshot(page, "06_medicine_btn_shown"),
                console=console,
                network=network,
            )

        # 直接 API 调用应被拒绝
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(
                f"{API_URL}/payment/create",
                headers={"Authorization": f"Bearer {token}"},
                json={"appointment_id": appt_id, "type": "medicine"},
            )
            if r.status_code != 400:
                log_finding(
                    "P1",
                    "未支付挂号费创建药费单",
                    f"直接 POST /payment/create type=medicine appointment={appt_id}",
                    "返回 400（暂无处方/无法计算药费）",
                    f"实际 {r.status_code}: {r.text[:200]}",
                    screenshot=await screenshot(page, "06_medicine_payment_api"),
                    console=console,
                    network=network,
                )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_07_duplicate_registration_payment_returns_409(browser: Browser):
    """挂号费支付单创建后重复创建（应 409）"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    token = await http_login(email, "test123")
    sched_info = await http_find_schedule()
    appt_id = await http_create_appointment(
        token, sched_info["doctor"]["id"], sched_info["doctor"]["department_id"], sched_info["schedule"]
    )
    TEST_STATE["appointments"].append(appt_id)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        await go(page, "/patient/appointments")
        # 点击支付按钮创建挂号费单
        pay_btn = page.locator('button:has-text("支付")').first
        if await pay_btn.count() > 0:
            await pay_btn.click()
            await page.wait_for_timeout(2500)
            # 此时应跳转到支付页
            if "/patient/payment/" not in page.url:
                log_finding(
                    "P1",
                    "挂号费支付跳转失败",
                    "点击支付按钮",
                    "跳转到 /patient/payment/:id",
                    f"url={page.url}",
                    screenshot=await screenshot(page, "07_pay_navigate"),
                    console=console,
                    network=network,
                )

        # API 重复创建应 409
        async with httpx.AsyncClient(timeout=120) as c:
            r = await c.post(
                f"{API_URL}/payment/create",
                headers={"Authorization": f"Bearer {token}"},
                json={"appointment_id": appt_id, "type": "registration"},
            )
            if r.status_code != 409:
                log_finding(
                    "P1",
                    "重复挂号费支付单",
                    f"已创建挂号费单后再次 POST /payment/create type=registration appointment={appt_id}",
                    "返回 409 请勿重复创建",
                    f"实际 {r.status_code}: {r.text[:200]}",
                    screenshot=await screenshot(page, "07_duplicate_payment"),
                    console=console,
                    network=network,
                )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_08_patient_sees_blocked_prescription_review_details(browser: Browser):
    """患者查看被 BLOCK 的处方详情页，确认能看到 AI 审核详情且三辩有内容"""
    email = f"e2e_patient_{random.randint(100000, 999999)}@test.com"
    TEST_STATE["users"].append(email)
    await http_register(email, "test123", f"E2E{random.randint(1000,9999)}")
    token = await http_login(email, "test123")
    sched_info = await http_find_schedule()
    doctor = sched_info["doctor"]
    appt_id = await http_create_appointment(
        token, doctor["id"], doctor["department_id"], sched_info["schedule"]
    )
    TEST_STATE["appointments"].append(appt_id)
    await http_pay_registration(token, appt_id)

    pres_id = await http_create_blocked_prescription(appt_id)
    TEST_STATE["prescriptions"].append(pres_id)

    ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
    page = await ctx.new_page()
    console, network = await _collect_logs(page)
    try:
        await login_patient(page, email, "test123")
        await go(page, f"/patient/appointments/{appt_id}")
        body = await page.locator("body").inner_text()

        if "AI 处方审核已驳回" not in body and "BLOCK" not in body:
            log_finding(
                "P1",
                "BLOCK 处方状态未同步",
                f"医生开方被 BLOCK 后患者查看详情 {appt_id}",
                "页面显示 AI 驳回提示",
                f"未显示。body={body[:300]}",
                screenshot=await screenshot(page, "08_no_block_indicator"),
                console=console,
                network=network,
            )

        # 展开 AI 审核详情
        details = page.locator('summary:has-text("查看 AI 审核详情")')
        if await details.count() > 0:
            await details.click()
            await page.wait_for_timeout(800)
            body2 = await page.locator("body").inner_text()
            missing = []
            for label in ["审核官初审", "反驳官挑战", "裁判官裁决"]:
                if label not in body2:
                    missing.append(label)
            if missing:
                log_finding(
                    "P1",
                    "AI 审核三辩缺失",
                    f"展开 AI 审核详情",
                    "显示三辩内容",
                    f"缺失: {missing}",
                    screenshot=await screenshot(page, "08_review_details"),
                    console=console,
                    network=network,
                )
        else:
            log_finding(
                "P1",
                "AI 审核详情入口缺失",
                f"BLOCK 处方详情页",
                '存在"查看 AI 审核详情"入口',
                "未找到",
                screenshot=await screenshot(page, "08_no_review_details"),
                console=console,
                network=network,
            )
    finally:
        await ctx.close()


@pytest.mark.asyncio
async def test_99_report():
    """汇总报告"""
    print("\n" + "=" * 70)
    print("PATIENT EDGE E2E FINDINGS REPORT")
    print("=" * 70)
    sev_order = {"P0": 0, "P1": 1, "P2": 2, "INFO": 3}
    FINDINGS.sort(key=lambda f: sev_order.get(f["severity"], 99))
    for f in FINDINGS:
        marker = {"P0": "🔴", "P1": "🟠", "P2": "🟡", "INFO": "🔵"}.get(f["severity"], "⚪")
        print(f"\n{marker} [{f['severity']}] {f['title']}")
        print(f"   复现：{f['repro']}")
        print(f"   预期：{f['expected']}")
        print(f"   实际：{f['actual']}")
        if f.get("screenshot"):
            print(f"   截图：{f['screenshot']}")
        if f.get("console"):
            print(f"   console: {f['console'][:3]}")
        if f.get("network"):
            print(f"   network: {f['network'][:3]}")
    counts = {"P0": 0, "P1": 0, "P2": 0, "INFO": 0}
    for f in FINDINGS:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
    print(f"\n总计：P0={counts['P0']} P1={counts['P1']} P2={counts['P2']} INFO={counts['INFO']}")
    # 不失败，只报告


@pytest.fixture(scope="session", autouse=True)
def cleanup_after_session():
    yield
    # pytest-asyncio 不能直接 await fixture cleanup？用 asyncio.run
    try:
        asyncio.run(http_cleanup())
    except Exception as e:
        print(f"Cleanup warning: {e}")
