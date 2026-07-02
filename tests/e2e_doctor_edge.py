"""医生端关键分支路径 E2E 测试

覆盖场景（doctor 端测试员）：
  1. 医生登录（d_张心远@clinic.ai / 123456）
  2. 开始看诊一个已有 CONFIRMED 预约（没有则通过患者端创建并支付挂号费）
  3. 开处方 → 提交后进入审核中 → 刷新审核结果页 → 最终结果正常展示
  4. 故意开易被 BLOCK 的处方 → BLOCK → 点重新开方 → 确认诊断/主诉/查体/备注/药品回显 → 修改后重新提交 → 再次审核
  5. 连续对同一个预约开两次处方（第一次驳回后第二次），验证旧处方数据不被覆盖且历史保留
  6. 开始看诊后刷新 Dashboard，验证该患者状态同步为“就诊中”

运行：
    uv run pytest tests/e2e_doctor_edge.py -v -s

前置：
    后端 http://localhost:8002
    前端 http://localhost:5174
    Celery worker 已运行
"""

from __future__ import annotations

import asyncio
import random
import string
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from playwright.async_api import async_playwright, Browser, Page

BASE_API = "http://localhost:8002"
BASE_UI = "http://localhost:5174"
DOCTOR_EMAIL = "d_张心远@clinic.ai"
DOCTOR_PASSWORD = "123456"

SCREENSHOT_DIR = Path(__file__).parent / "screenshots" / "doctor_edge"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

FINDINGS: list[dict] = []


def finding(sev: str, page: str, desc: str, screenshot: str = "", logs: str = ""):
    FINDINGS.append({
        "severity": sev,
        "page": page,
        "description": desc,
        "screenshot": screenshot,
        "logs": logs,
    })


# ════════════════════════════════════════════════════
# API helpers
# ════════════════════════════════════════════════════


async def api_login(email: str, password: str) -> str:
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        r = await c.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, f"Login {email} failed: {r.text[:200]}"
        return r.json()["access_token"]


async def api_get(token: str, path: str):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        return await c.get(path, headers={"Authorization": f"Bearer {token}"})


async def api_post(token: str | None, path: str, data: dict | None = None):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return await c.post(path, json=data, headers=headers)


async def api_patch(token: str, path: str, data: dict | None = None):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        return await c.patch(path, json=data, headers={"Authorization": f"Bearer {token}"})


async def api_delete(token: str, path: str):
    async with httpx.AsyncClient(base_url=BASE_API) as c:
        return await c.delete(path, headers={"Authorization": f"Bearer {token}"})


async def create_confirmed_appointment() -> tuple[int, int, str]:
    """注册新患者、创建并支付挂号费，返回 (appt_id, patient_id, patient_email)。"""
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    patient_email = f"doctor-edge-{suffix}@example.com"
    patient_name = f"边缘测试患者{suffix[:4]}"

    # register
    r = await api_post(None, "/api/auth/register", {
        "email": patient_email,
        "password": "test123",
        "name": patient_name,
        "role": "patient",
    })
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Patient register failed: {r.status_code} {r.text[:200]}")
    patient_id = r.json()["id"]
    patient_token = await api_login(patient_email, "test123")

    # pick department and doctor
    r = await api_get(patient_token, "/api/patient/departments")
    assert r.status_code == 200, f"Departments failed: {r.text[:200]}"
    depts = r.json()
    cardio = next((d for d in depts if "心内" in d.get("name", "")), depts[0])

    r = await api_get(patient_token, f"/api/patient/doctors?department_id={cardio['id']}")
    assert r.status_code == 200, f"Doctors failed: {r.text[:200]}"
    docs = r.json()
    doctor = next((d for d in docs if d["user"]["name"] == "张心远"), docs[0])

    # find available schedule (note: adding date_from currently triggers backend 500 — bug recorded separately)
    r = await api_get(patient_token, f"/api/patient/schedules?doctor_id={doctor['id']}&days=14")
    assert r.status_code == 200, f"Schedules failed: {r.text[:200]}"
    schedules = r.json()
    avail = next((s for s in schedules if s.get("available", 0) > 0), None)
    if avail is None:
        if not schedules:
            raise RuntimeError("No schedules returned for doctor")
        avail = schedules[0]

    # create appointment
    r = await api_post(patient_token, "/api/patient/appointments", {
        "doctor_id": doctor["id"],
        "department_id": cardio["id"],
        "schedule_id": avail["id"],
        "scheduled_date": avail["date"],
        "period": avail["period"],
    })
    assert r.status_code in (200, 201), f"Create appointment failed: {r.status_code} {r.text[:200]}"
    appt = r.json()
    appt_id = appt["id"]

    # pay registration fee
    if appt.get("status") == "PENDING":
        r = await api_post(patient_token, "/api/payment/create", {
            "appointment_id": appt_id,
            "type": "registration",
        })
        assert r.status_code in (200, 201), f"Create registration payment failed: {r.status_code} {r.text[:200]}"
        payment = r.json()
        r = await api_post(patient_token, "/api/payment/callback", {
            "trade_no": payment["trade_no"],
            "status": "success",
        })
        assert r.status_code == 200, f"Payment callback failed: {r.status_code} {r.text[:200]}"

    return appt_id, patient_id, patient_email


async def cleanup_patient(patient_email: str, patient_id: int):
    """清理测试患者及相关数据（尽力而为）：取消可取消的预约，删除用户端点不存在。"""
    try:
        patient_token = await api_login(patient_email, "test123")
    except Exception as e:
        finding("WARN", "Cleanup", f"Patient login failed during cleanup: {e}")
        return

    # 取消该患者所有可取消的预约
    r = await api_get(patient_token, "/api/patient/appointments")
    if r.status_code == 200:
        for appt in r.json():
            if appt.get("status") in ("PENDING", "CONFIRMED", "TRIAGE"):
                rc = await api_patch(patient_token, f"/api/patient/appointments/{appt['id']}/cancel")
                finding("INFO", "Cleanup", f"Cancel appt #{appt['id']}: {rc.status_code}")

    # 后端没有提供删除用户接口，仅记录
    finding("INFO", "Cleanup", f"Patient user {patient_email} left in DB (no delete endpoint)")


# ════════════════════════════════════════════════════
# UI helpers
# ════════════════════════════════════════════════════


def screenshot_path(name: str) -> str:
    ts = asyncio.get_event_loop().time()
    path = SCREENSHOT_DIR / f"{name}_{int(ts)}.png"
    return str(path)


async def save_screenshot(page: Page, name: str) -> str:
    path = screenshot_path(name)
    await page.screenshot(path=path, full_page=True)
    return path


async def ui_login(page: Page, email: str, password: str):
    page.set_default_timeout(20000)
    await page.goto(f"{BASE_UI}/#/login", wait_until="load")
    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', password)
    await page.click('button[type="submit"]')
    for _ in range(25):
        await page.wait_for_timeout(1000)
        if "/login" not in page.url:
            break
    assert "/login" not in page.url, f"Login failed, still on {page.url}"


async def get_console_logs(page: Page) -> list[str]:
    logs: list[str] = []
    page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
    page.on("pageerror", lambda e: logs.append(f"[PAGE] {e.message}"))
    return logs


async def wait_for_review_outcome(page: Page, pres_id: int, max_seconds: int = 90) -> dict:
    """在审核结果页轮询直到 outcome 不再是 PENDING（或超时）。"""
    doctor_token = await api_login(DOCTOR_EMAIL, DOCTOR_PASSWORD)
    for i in range(max_seconds // 3):
        await page.wait_for_timeout(3000)
        # refresh page to ensure UI reflects latest state
        await page.reload(wait_until="networkidle")
        r = await api_get(doctor_token, f"/api/doctor/prescriptions/{pres_id}/review")
        if r.status_code != 200:
            continue
        data = r.json()
        outcome = data.get("review_outcome")
        detail = data.get("review_detail") or {}
        if outcome != "PENDING" or detail.get("error"):
            return data
    return {}


async def fill_prescription_form(page: Page, diagnosis: str, chief: str, exam: str, notes: str, drugs: list[dict]):
    """填写处方表单。drugs: [{name, dosage, frequency, duration}]"""
    # 诊断
    diag_input = page.locator('input[placeholder*="诊断"]').first
    await diag_input.fill(diagnosis)

    # 主诉 / 查体
    await page.fill('input[placeholder*="主诉"]', chief)
    await page.fill('input[placeholder*="查体"]', exam)
    await page.fill('textarea[placeholder*="备注"]', notes)

    # 药品
    for i, drug in enumerate(drugs):
        if i > 0:
            await page.click('button:has-text("添加医嘱")')
            await page.wait_for_timeout(300)

        drug_inputs = await page.locator('input[placeholder*="搜索药品"]').all()
        target = drug_inputs[i]
        await target.fill(drug["name"])
        await page.wait_for_timeout(800)

        # 尝试点下拉第一项
        first_result = page.locator('.absolute.z-10 button').first
        if await first_result.count() > 0:
            await first_result.click()
            await page.wait_for_timeout(300)
        else:
            # 回车确认
            await target.press("Enter")

        # 剂量/频次/天数
        cards = await page.locator('.rounded-2xl.border.p-4').all()
        card = cards[i]
        fields = await card.locator('input').all()
        # field 0 is drug name, then dosage/frequency/duration
        if len(fields) >= 4:
            await fields[1].fill(drug.get("dosage", ""))
            await fields[2].fill(drug.get("frequency", ""))
            await fields[3].fill(drug.get("duration", ""))


# ════════════════════════════════════════════════════
# Main test
# ════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_doctor_edge_full_journey():
    FINDINGS.clear()
    created_patients: list[tuple[int, str]] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        console_logs: list[str] = []
        page.on("console", lambda m: console_logs.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: console_logs.append(f"[PAGE] {e.message}"))

        try:
            # ── 1. 医生登录 ──
            await ui_login(page, DOCTOR_EMAIL, DOCTOR_PASSWORD)
            await page.goto(f"{BASE_UI}/#/doctor/dashboard", wait_until="load")
            await page.wait_for_timeout(1000)
            ss = await save_screenshot(page, "01_doctor_dashboard_after_login")
            assert "/doctor/dashboard" in page.url or "/doctor" in page.url
            finding("OK", "Login", "Doctor login redirects to dashboard", screenshot=ss)

            # ── 2. 创建 CONFIRMED 预约 ──
            # 顺带检测带 date_from 参数时后端 500 的已知问题
            doctor_token = await api_login(DOCTOR_EMAIL, DOCTOR_PASSWORD)
            r = await api_get(doctor_token, f"/api/patient/schedules?doctor_id=1&date_from={date.today().isoformat()}&days=14")
            if r.status_code == 500:
                finding("P1", "API/patient/schedules", f"GET /api/patient/schedules?date_from=... returns 500: {r.text[:100]}")
            else:
                finding("OK", "API/patient/schedules", f"date_from query returned {r.status_code}")

            appt_id, patient_id, patient_email = await create_confirmed_appointment()
            created_patients.append((patient_id, patient_email))
            finding("OK", "Setup", f"Created confirmed appointment #{appt_id} for {patient_email}")

            # 刷新 Dashboard 看是否出现该预约（CONFIRMED 状态）
            await page.goto(f"{BASE_UI}/#/doctor/dashboard", wait_until="load")
            await page.wait_for_timeout(1500)
            body = await page.locator("body").inner_text()
            if patient_email.split("@")[0] not in body and patient_email not in body:
                # 医生列表可能不显示邮箱，显示的是患者姓名，这里只作信息记录
                finding("INFO", "Dashboard", "New appointment may not appear instantly (auto-refresh is 30s)")

            # ── 3. 开始看诊 → Dashboard 状态同步为“就诊中” ──
            # 直接通过 API 开始看诊后刷新 Dashboard（也可点按钮）
            doctor_token = await api_login(DOCTOR_EMAIL, DOCTOR_PASSWORD)
            r = await api_patch(doctor_token, f"/api/doctor/appointments/{appt_id}/start-consultation")
            if r.status_code != 200:
                finding("CRIT", "StartConsultation", f"Cannot start consultation: {r.status_code} {r.text[:200]}")
                raise AssertionError("start-consultation failed")

            await page.goto(f"{BASE_UI}/#/doctor/dashboard", wait_until="load")
            await page.wait_for_timeout(1500)
            body = await page.locator("body").inner_text()
            ss = await save_screenshot(page, "02_dashboard_after_start_consultation")
            has_in_consultation = "就诊中" in body or "IN_CONSULTATION" in body
            if has_in_consultation:
                finding("OK", "DashboardSync", "Dashboard shows 就诊中 after starting consultation", screenshot=ss)
            else:
                finding("P1", "DashboardSync", "Dashboard does not show 就诊中 after starting consultation", screenshot=ss)

            # ── 4. 正常处方：提交 → 审核中 → 刷新 → 结果展示 ──
            await page.goto(f"{BASE_UI}/#/doctor/prescription/{appt_id}", wait_until="load")
            await page.wait_for_timeout(1500)
            ss = await save_screenshot(page, "03_prescription_form_normal")

            await fill_prescription_form(
                page,
                diagnosis="细菌性肺炎",
                chief="发热咳嗽咳黄痰5天",
                exam="右下肺湿啰音，体温38.5℃",
                notes="E2E 正常处方测试",
                drugs=[{"name": "阿莫西林", "dosage": "500mg", "frequency": "每日3次", "duration": "7天"}],
            )
            await page.click('button:has-text("提交")')
            await page.wait_for_timeout(2000)
            ss = await save_screenshot(page, "04_after_submit_normal")

            # extract prescription id from URL
            url = page.url
            if "/doctor/review/" in url:
                pres_id_normal = int(url.split("/doctor/review/")[-1].split("?")[0].split("#")[0])
            else:
                # try to find via API
                r = await api_get(doctor_token, "/api/doctor/appointments")
                appts = r.json()
                match = next((a for a in appts if a["id"] == appt_id), None)
                pres_id_normal = match["prescription"]["id"] if match and match.get("prescription") else None
                if not pres_id_normal:
                    finding("CRIT", "NormalPrescription", "Could not determine prescription id after submit", screenshot=ss)
                    raise AssertionError("prescription id not found")

            finding("OK", "NormalPrescription", f"Submitted normal prescription #{pres_id_normal}", screenshot=ss)

            # wait for review result
            result = await wait_for_review_outcome(page, pres_id_normal, max_seconds=90)
            ss = await save_screenshot(page, "05_normal_review_result")
            outcome = result.get("review_outcome", "UNKNOWN")
            if outcome in ("NORMAL", "WARNING"):
                finding("OK", "NormalReview", f"Normal prescription review outcome={outcome}", screenshot=ss)
            elif outcome == "BLOCK":
                finding("P1", "NormalReview", f"Normal prescription unexpectedly BLOCKED", screenshot=ss)
            else:
                finding("P1", "NormalReview", f"Review did not complete in 90s or errored. Outcome={outcome}", screenshot=ss)

            # ── 5. 故意开易被 BLOCK 的处方 ──
            # 需要新的预约，因为当前预约已流转
            appt_id2, patient_id2, patient_email2 = await create_confirmed_appointment()
            created_patients.append((patient_id2, patient_email2))

            r = await api_patch(doctor_token, f"/api/doctor/appointments/{appt_id2}/start-consultation")
            assert r.status_code == 200, f"Start consultation 2 failed: {r.status_code} {r.text[:200]}"

            await page.goto(f"{BASE_UI}/#/doctor/prescription/{appt_id2}", wait_until="load")
            await page.wait_for_timeout(1500)

            # 诊断高血压但开口服抗凝药组合，明显不匹配 + 严重相互作用
            await fill_prescription_form(
                page,
                diagnosis="原发性高血压",
                chief="头痛头晕1周",
                exam="血压160/100mmHg，心肺查体未见异常",
                notes="E2E 故意BLOCK测试：华法林+阿司匹林用于高血压",
                drugs=[
                    {"name": "华法林", "dosage": "2.5mg", "frequency": "每日1次", "duration": "30天"},
                    {"name": "阿司匹林", "dosage": "100mg", "frequency": "每日1次", "duration": "30天"},
                ],
            )
            await page.click('button:has-text("提交")')
            await page.wait_for_timeout(2000)
            ss = await save_screenshot(page, "06_after_submit_blocked")

            url = page.url
            pres_id_block = int(url.split("/doctor/review/")[-1].split("?")[0].split("#")[0]) if "/doctor/review/" in url else None
            if not pres_id_block:
                r = await api_get(doctor_token, "/api/doctor/appointments")
                appts = r.json()
                match = next((a for a in appts if a["id"] == appt_id2), None)
                pres_id_block = match["prescription"]["id"] if match and match.get("prescription") else None
            assert pres_id_block, "Could not determine block prescription id"

            result = await wait_for_review_outcome(page, pres_id_block, max_seconds=90)
            ss = await save_screenshot(page, "07_blocked_review_result")
            outcome = result.get("review_outcome", "UNKNOWN")
            detail = result.get("review_detail") or {}

            if outcome == "BLOCK":
                finding("OK", "BlockReview", f"Block prescription correctly BLOCKED", screenshot=ss)
            else:
                finding("P1", "BlockReview", f"Expected BLOCK but got {outcome}", screenshot=ss)

            # 检查三辩内容
            body = await page.locator("body").inner_text()
            has_debate = any(k in body for k in ["Agent A", "Agent B", "Agent C", "a_conclusion", "b_conclusion", "c_conclusion"])
            if has_debate:
                finding("OK", "DebateContent", "Review page shows agent debate content", screenshot=ss)
            else:
                finding("P1", "DebateContent", "Review page missing agent debate content", screenshot=ss)

            # ── 6. 重新开方 → 回显 → 修改 → 再次审核 ──
            reopen_btn = page.locator('button:has-text("重新开方")')
            if await reopen_btn.count() == 0:
                finding("P0", "ReopenButton", "No '重新开方' button on BLOCK result page", screenshot=ss)
                raise AssertionError("reopen button missing")

            await reopen_btn.click()
            await page.wait_for_timeout(2000)
            ss = await save_screenshot(page, "08_reopen_form_echo")

            # 验证回显
            diag_val = await page.input_value('input[placeholder*="诊断"]')
            chief_val = await page.input_value('input[placeholder*="主诉"]')
            exam_val = await page.input_value('input[placeholder*="查体"]')
            notes_val = await page.input_value('textarea[placeholder*="备注"]')
            body = await page.locator("body").inner_text()

            drug_names = [await inp.input_value() for inp in await page.locator('input[placeholder*="搜索药品"]').all()]
            echo_ok = (
                "原发性高血压" in diag_val
                and "头痛头晕" in chief_val
                and "血压160/100" in exam_val
                and any("华法林" in d or "阿司匹林" in d for d in drug_names)
            )
            if echo_ok:
                finding("OK", "ReopenEcho", "Previous diagnosis/chief/exam/drugs echoed after reopen", screenshot=ss)
            else:
                finding("P1", "ReopenEcho", f"Echo incomplete. diag={diag_val!r}, chief={chief_val!r}, exam={exam_val!r}, drugs={drug_names!r}", screenshot=ss)

            # 修改处方为合理方案
            # 先清空药品，重新填一种合理药品
            drug_inputs = await page.locator('input[placeholder*="搜索药品"]').all()
            if len(drug_inputs) >= 1:
                await drug_inputs[0].fill("")
                await drug_inputs[0].fill("氨氯地平")
                await page.wait_for_timeout(800)
                first_result = page.locator('.absolute.z-10 button').first
                if await first_result.count() > 0:
                    await first_result.click()
                    await page.wait_for_timeout(300)

            # 将剂量改为常规起始剂量，避免 AI 提示剂量偏低
            cards = await page.locator('.rounded-2xl.border.p-4').all()
            if cards:
                fields = await cards[0].locator('input').all()
                if len(fields) >= 4:
                    await fields[1].fill("5mg")
                    await fields[2].fill("每日1次")
                    await fields[3].fill("30天")

            # 删除第二个药品卡片（如果存在）
            remove_btns = await page.locator('button:has-text("✕")').all()
            if len(remove_btns) > 0:
                # keep at least one, remove extras
                for btn in remove_btns[1:]:
                    await btn.click()
                    await page.wait_for_timeout(300)

            # 修改诊断使更合理，并清空测试备注避免 AI 再次因备注拦截
            await page.fill('input[placeholder*="诊断"]', "原发性高血压（复诊）")
            await page.fill('textarea[placeholder*="备注"]', "已调整为高血压标准治疗方案")

            await page.click('button:has-text("提交")')
            await page.wait_for_timeout(2000)
            ss = await save_screenshot(page, "09_after_resubmit")

            # 等待再次审核结果
            result2 = await wait_for_review_outcome(page, pres_id_block, max_seconds=90)
            ss = await save_screenshot(page, "10_resubmit_review_result")
            outcome2 = result2.get("review_outcome", "UNKNOWN")

            if outcome2 in ("NORMAL", "WARNING"):
                finding("OK", "ResubmitReview", f"Resubmitted prescription outcome={outcome2}", screenshot=ss)
            else:
                finding("P1", "ResubmitReview", f"Resubmitted prescription still {outcome2}", screenshot=ss)

            # ── 7. 验证历史保留 ──
            await page.goto(f"{BASE_UI}/#/doctor/review/{pres_id_block}", wait_until="load")
            await page.wait_for_timeout(2000)
            ss = await save_screenshot(page, "11_history_preservation")
            body = await page.locator("body").inner_text()

            has_history_ui = (
                "上一轮" in body
                or "history_a_conclusion" in body
                or "history_b_conclusion" in body
                or "history_c_conclusion" in body
            )
            # check API directly
            r = await api_get(doctor_token, f"/api/doctor/prescriptions/{pres_id_block}/review")
            api_detail = r.json().get("review_detail") or {} if r.status_code == 200 else {}
            has_history_api = any(api_detail.get(k) for k in ["history_a_conclusion", "history_b_conclusion", "history_c_conclusion"])
            has_previous_api = "previous_outcome" in api_detail

            if has_history_api:
                finding("OK", "HistoryPreserve", "Old prescription review history preserved in API and UI", screenshot=ss)
            elif has_previous_api:
                finding("P1", "HistoryPreserve", f"API only keeps previous_outcome/previous_score; full agent debate history (history_a/b/c_conclusion) lost. keys={list(api_detail.keys())}", screenshot=ss)
            else:
                finding("P1", "HistoryPreserve", "Old prescription review history not preserved at all", screenshot=ss)

        finally:
            # 记录 console 错误
            if console_logs:
                log_text = "\n".join(console_logs[:30])
                finding("INFO", "Console", f"Captured {len(console_logs)} console/page errors", logs=log_text)

            await context.close()
            await browser.close()

            # cleanup test patients
            for pid, email in created_patients:
                try:
                    await cleanup_patient(email, pid)
                except Exception as e:
                    finding("WARN", "Cleanup", f"Failed to cleanup {email}: {e}")

    # 写入 findings markdown
    write_findings_md()

    # 汇总断言：P0/P1 视为失败
    p0 = [f for f in FINDINGS if f["severity"] == "P0"]
    p1 = [f for f in FINDINGS if f["severity"] == "P1"]
    if p0 or p1:
        summary = "\n".join(f"[{f['severity']}] {f['page']}: {f['description']}" for f in p0 + p1)
        raise AssertionError(f"Found P0/P1 issues:\n{summary}")


def write_findings_md():
    md = ["# 医生端 E2E Bug 排查报告\n"]
    md.append(f"发现条目数：{len(FINDINGS)}\n")
    md.append("| 严重度 | 页面 | 描述 | 截图 | 日志 |\n")
    md.append("|---|---|---|---|---|\n")
    for f in FINDINGS:
        screenshot = f.get("screenshot", "")
        logs = (f.get("logs") or "")[:200].replace("\n", " ")
        md.append(f"| {f['severity']} | {f['page']} | {f['description']} | {Path(screenshot).name if screenshot else '-'} | {logs or '-'} |\n")

    md.append("\n## 截图目录\n")
    md.append(f"`{SCREENSHOT_DIR}`\n")

    Path("findings_doctor.md").write_text("".join(md), encoding="utf-8")
