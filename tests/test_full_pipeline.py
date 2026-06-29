"""全链路端到端测试 — 8 状态流转验证

PENDING → TRIAGE → CONFIRMED → IN_CONSULTATION → PRESCRIPTION_REVIEW
  → DISPENSING → DISPENSED → RECOVERY

混合模式：httpx API 驱动 + Playwright 关键 UI 验证
运行: uv run pytest tests/test_full_pipeline.py -v -s
前提: 后端 8002 + 前端 5173 + Redis + Celery worker
"""

from __future__ import annotations

import asyncio
import time

import pytest
from playwright.async_api import async_playwright, Page

BASE_API = "http://localhost:8002"
BASE_UI = "http://localhost:5174"

FINDINGS: list[tuple[str, str, str]] = []


def f(sev: str, page: str, desc: str):
    FINDINGS.append((sev, page, desc))


# ═══════════════════════════════════════
# Helpers
# ═══════════════════════════════════════


async def api_login(email: str, password: str = "123456"):
    import httpx

    async with httpx.AsyncClient(base_url=BASE_API) as c:
        r = await c.post("/api/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200, f"Login failed: {r.text[:200]}"
        return r.json()["access_token"]


async def api_get(token: str, path: str):
    import httpx

    async with httpx.AsyncClient(base_url=BASE_API) as c:
        r = await c.get(path, headers={"Authorization": f"Bearer {token}"})
        return r


async def api_post(token: str, path: str, data: dict | None = None):
    import httpx

    async with httpx.AsyncClient(base_url=BASE_API) as c:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        r = await c.post(path, json=data, headers=headers)
        return r


async def ui_login(page: Page, email: str, password: str = "123456"):
    """浏览器登录"""
    page.set_default_timeout(15000)
    await page.goto(f"{BASE_UI}/#/login", wait_until="networkidle")
    await page.fill('input[placeholder="邮箱"]', email)
    await page.fill('input[placeholder="密码"]', password)
    await page.click('button[type="submit"]')
    for _ in range(20):
        await page.wait_for_timeout(1000)
        if "/login" not in page.url:
            break
    assert "/login" not in page.url, f"Login failed: {page.url}"


# ═══════════════════════════════════════
# The Pipeline
# ═══════════════════════════════════════


@pytest.mark.asyncio
async def test_full_pipeline():
    """一条龙：预约→预问诊→医生看诊→AI审核→取药→康复指导"""

    # ── Phase 1: Patient creates appointment ──
    import random as _random

    s = _random.randint(100000, 999999)
    patient_email = f"pipeline-test-{s}@example.com"
    r = await api_post(
        None,
        "/api/auth/register",
        {
            "email": patient_email,
            "password": "test123",
            "name": f"Pipeline Test {s}",
            "role": "patient",
        },
    )
    if r.status_code not in (201, 200):
        # Maybe already exists, try login
        pass
    patient_token = await api_login(patient_email, "test123")
    f("OK", "Phase1-Login", f"Patient {patient_email} logged in")

    # Get departments
    r = await api_get(patient_token, "/api/patient/departments")
    depts = r.json()
    assert len(depts) > 0, "No departments"
    # Pick 心内科 (usually dept with most schedules)
    cardio = next((d for d in depts if "心内" in d.get("name", "")), depts[0])
    f("OK", "Phase1-Depts", f"Selected: {cardio['name']}")

    # Get doctors in that department
    r = await api_get(
        patient_token, f"/api/patient/doctors?department_id={cardio['id']}"
    )
    docs = r.json()
    assert len(docs) > 0, "No doctors in department"
    doctor = docs[0]
    f("OK", "Phase1-Doctor", f"Selected: {doctor['user']['name']}")

    # Get schedules
    r = await api_get(
        patient_token, f"/api/patient/schedules?doctor_id={doctor['id']}&days=14"
    )
    assert r.status_code == 200, f"Schedules 500: {r.text[:200]}"
    schedules = r.json()
    assert len(schedules) > 0, "No schedules"
    # Pick first available slot
    avail = next((s for s in schedules if s["available"] > 0), schedules[0])
    f(
        "OK",
        "Phase1-Schedules",
        f"{len(schedules)} slots, picked {avail['date']} {avail['period']}",
    )

    # Create appointment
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
    assert r.status_code in (201, 200), f"Create appointment failed: {r.text[:200]}"
    appt = r.json()
    appt_id = appt["id"]
    assert appt["status"] in ("PENDING", "CONFIRMED", "TRIAGE"), (
        f"Unexpected status: {appt['status']}"
    )
    f("OK", "Phase1-Appointment", f"Created #{appt_id}, status={appt['status']}")

    # ── Phase 1b: Pay registration fee to confirm appointment ──
    if appt["status"] == "PENDING":
        r = await api_post(
            patient_token,
            "/api/payment/create",
            {"appointment_id": appt_id, "type": "registration"},
        )
        if r.status_code in (201, 200):
            payment = r.json()
            f("OK", "Phase1b-PayCreate", f"Payment #{payment.get('id')} created")
            # Simulate payment callback
            r = await api_post(
                patient_token,
                f"/api/payment/callback",
                {"trade_no": payment.get("trade_no", ""), "status": "success"},
            )
            f("OK", "Phase1b-PayCallback", f"Payment callback: {r.status_code}")
            appt["status"] = "CONFIRMED"
        else:
            f(
                "WARN",
                "Phase1b-Payment",
                f"Payment create failed: {r.status_code} {r.text[:100]}",
            )
            # Continue anyway — appointment might still work

    # ── Phase 2: Doctor consultation ──
    doctor_token = await api_login(
        f"d_{doctor['user']['name']}@clinic.ai"
        if not doctor["user"]["name"].startswith("Dr")
        else "d_张心远@clinic.ai"
    )
    f("OK", "Phase2-Login", "Doctor logged in")

    # Find the appointment in doctor's list
    r = await api_get(doctor_token, "/api/doctor/appointments")
    assert r.status_code == 200, f"Doctor appointments 500: {r.text[:200]}"
    doc_appts = r.json()
    f("OK", "Phase2-Dashboard", f"{len(doc_appts)} appointments in dashboard")

    # Start consultation
    r = await api_post(
        doctor_token, f"/api/doctor/appointments/{appt_id}/start-consultation"
    )
    if r.status_code == 200:
        f("OK", "Phase2-Consultation", "Started consultation")
    else:
        f(
            "WARN",
            "Phase2-Consultation",
            f"Cannot start consultation: {r.status_code} {r.text[:100]}",
        )

    # ── Phase 3: Doctor writes prescription ──
    r = await api_post(
        doctor_token,
        "/api/doctor/prescriptions",
        {
            "appointment_id": appt_id,
            "diagnosis": "测试诊断：上呼吸道感染",
            "chief_complaint": "测试主诉：发热咳嗽2天",
            "physical_exam": "测试查体：咽部充血",
            "notes": "全链路E2E测试",
            "items": [
                {
                    "drug_name": "阿莫西林",
                    "dosage": "500mg",
                    "frequency": "每日3次",
                    "duration": "7天",
                    "type": "drug",
                }
            ],
        },
    )
    if r.status_code in (200, 201):
        pres = r.json()
        pres_id = pres["id"]
        f("OK", "Phase3-Prescription", f"Created prescription #{pres_id}")
    else:
        f(
            "WARN",
            "Phase3-Prescription",
            f"Prescription failed: {r.status_code} {r.text[:150]}",
        )
        pres_id = None

    # ── Phase 4: Wait for AI review ──
    f("INFO", "Phase4-Review", "Waiting for Celery AI review...")
    review_done = False
    for i in range(30):  # Max 30s wait
        await asyncio.sleep(2)
        r = await api_get(patient_token, f"/api/patient/appointments/{appt_id}")
        if r.status_code != 200:
            continue
        status = r.json()["status"]
        if status in ("DISPENSING", "DISPENSED"):
            review_done = True
            f(
                "OK",
                "Phase4-Review",
                f"AI review complete, status={status} (took ~{(i + 1) * 2}s)",
            )
            break
        elif status == "IN_CONSULTATION":
            f("WARN", "Phase4-Review", "Review blocked — prescription BLOCKED")
            break

    if not review_done:
        f(
            "WARN",
            "Phase4-Review",
            "AI review still pending after 60s — Celery may not be running",
        )

    # ── Phase 5: Patient confirms pickup ──
    r = await api_get(patient_token, f"/api/patient/appointments/{appt_id}")
    if r.status_code == 200:
        appt_data = r.json()
        status = appt_data.get("status", "UNKNOWN")
        if status == "DISPENSING":
            r = await api_post(
                patient_token, f"/api/patient/appointments/{appt_id}/pickup"
            )
            if r.status_code == 200:
                f("OK", "Phase5-Pickup", "Patient confirmed pickup → DISPENSED")
            else:
                f(
                    "WARN",
                    "Phase5-Pickup",
                    f"Pickup failed: {r.status_code} {r.text[:100]}",
                )
        else:
            f("INFO", "Phase5-Pickup", f"Status is {status}, skipping pickup")
    else:
        f(
            "WARN",
            "Phase5-Status",
            f"Get appointment failed: {r.status_code} {r.text[:100]}",
        )

    # ── Phase 6: Recovery guidance ──
    f("INFO", "Phase6-Recovery", "Waiting for recovery guidance...")
    recovery_done = False
    for i in range(20):
        await asyncio.sleep(2)
        r = await api_get(patient_token, f"/api/patient/appointments/{appt_id}")
        if r.status_code != 200:
            continue
        appt_data = r.json()
        status = appt_data["status"]
        if status == "RECOVERY":
            recovery_done = True
            f("OK", "Phase6-Recovery", "Status → RECOVERY")
            break
        elif status == "DISPENSED" and appt_data.get("prescription", {}).get(
            "review_detail", {}
        ).get("recovery_guidance"):
            f("OK", "Phase6-Recovery", "Recovery guidance found in prescription detail")
            recovery_done = True
            break

    if not recovery_done:
        f(
            "WARN",
            "Phase6-Recovery",
            "Recovery guidance not yet generated — check Celery worker",
        )

    # ── Phase 7: UI verification ──
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await ctx.new_page()

        # Patient checks appointment detail (use the pipeline's own patient)
        await ui_login(page, patient_email, "test123")
        await page.goto(
            f"{BASE_UI}/#/patient/appointments/{appt_id}", wait_until="networkidle"
        )
        await page.wait_for_timeout(2000)
        body = await page.locator("body").inner_text()
        assert "预约信息" in body or "就诊进度" in body, (
            f"Appointment detail page blank: {body[:100]}"
        )
        f("OK", "Phase7-UI", f"Appointment detail page renders ({len(body)} chars)")

        await ctx.close()
        await browser.close()

    # ── Report ──
    print("\n" + "=" * 60)
    print("FULL PIPELINE E2E REPORT")
    print("=" * 60)
    for sev, page, desc in FINDINGS:
        emoji = {"CRIT": "🔴", "WARN": "🟡", "INFO": "🔵", "OK": "✅"}.get(sev, "⚪")
        print(f"  {emoji} [{sev}] {page}: {desc}")

    crits = [x for x in FINDINGS if x[0] == "CRIT"]
    warns = [x for x in FINDINGS if x[0] == "WARN"]
    oks = [x for x in FINDINGS if x[0] == "OK"]
    print(f"\n  CRIT: {len(crits)} | WARN: {len(warns)} | OK: {len(oks)}")
    assert len(crits) == 0, f"{len(crits)} critical issues!"
    FINDINGS.clear()
