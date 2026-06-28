"""P1 测试 — 处方审核管线 + 康复指导 (HTTP)"""

import asyncio
import random
import httpx

BASE = "http://localhost:8002"


async def test():
    async with httpx.AsyncClient(timeout=60) as c:
        # ========== SETUP ==========
        s = random.randint(100000, 999999)
        email = f"review-test-{s}@example.com"
        r = await c.post(
            f"{BASE}/api/auth/register",
            json={
                "email": email,
                "password": "test123",
                "name": "Liu Test",
                "role": "patient",
            },
        )
        print(f"Register: {r.status_code}")
        p_token = (
            await c.post(
                f"{BASE}/api/auth/login", json={"email": email, "password": "test123"}
            )
        ).json()["access_token"]
        p_h = {"Authorization": f"Bearer {p_token}"}

        # Find a doctor with available schedules dynamically
        depts = (await c.get(f"{BASE}/api/patient/departments")).json()
        assert depts, "No departments"
        cardio = next((d for d in depts if "心内" in d.get("name", "")), depts[0])
        docs = (
            await c.get(f"{BASE}/api/patient/doctors?department_id={cardio['id']}")
        ).json()
        assert docs, "No doctors"
        doctor = docs[0]
        doc_id = doctor["id"]
        sch = (
            await c.get(
                f"{BASE}/api/patient/schedules?doctor_id={doc_id}&days=14", headers=p_h
            )
        ).json()
        avail = [s for s in sch if s["available"] > 0]
        assert avail, "No available slots"
        sched = avail[0]
        r = await c.post(
            f"{BASE}/api/patient/appointments",
            json={
                "doctor_id": doc_id,
                "department_id": cardio["id"],
                "schedule_id": sched["id"],
                "scheduled_date": sched["date"],
                "period": sched["period"],
            },
            headers=p_h,
        )
        assert r.status_code == 201, f"Booking failed: {r.text}"
        appt_id = r.json()["id"]
        appt_status = r.json()["status"]
        print(f"Setup: appt_id={appt_id} status={appt_status}")

        # Pay registration fee if PENDING
        if appt_status == "PENDING":
            r = await c.post(
                f"{BASE}/api/payment/create",
                json={"appointment_id": appt_id, "type": "registration"},
                headers=p_h,
            )
            assert r.status_code in (200, 201), f"Payment failed: {r.text}"
            pay_data = r.json()
            trade_no = pay_data.get("trade_no", "")
            # Confirm payment via callback (new payment flow)
            r = await c.post(
                f"{BASE}/api/payment/callback",
                json={"trade_no": trade_no, "status": "success"},
                headers=p_h,
            )
            assert r.status_code == 200, f"Pay confirm failed: {r.text}"
            print(f"Paid: {pay_data['id']}, trade_no={trade_no}")

        # Doctor login — use the same doctor we booked with
        doc_email = f"d_{doctor['user']['name']}@clinic.ai"
        d_token = (
            await c.post(
                f"{BASE}/api/auth/login",
                json={"email": doc_email, "password": "123456"},
            )
        ).json()["access_token"]
        d_h = {"Authorization": f"Bearer {d_token}"}

        # ========== P1-3: PRESCRIPTION REVIEW ==========
        print("\n=== P1-3: Prescription Review Pipeline ===")

        r = await c.patch(
            f"{BASE}/api/doctor/appointments/{appt_id}/start-consultation", headers=d_h
        )
        assert r.status_code == 200, f"Start consultation: {r.text}"
        print("1. Consultation started")

        r = await c.post(
            f"{BASE}/api/doctor/prescriptions",
            json={
                "appointment_id": appt_id,
                "items": [
                    {
                        "drug_name": "阿莫西林",
                        "dosage": "0.5g",
                        "frequency": "每日三次",
                        "duration": "7天",
                    },
                    {
                        "drug_name": "布洛芬",
                        "dosage": "200mg",
                        "frequency": "每日两次",
                        "duration": "3天",
                    },
                ],
            },
            headers=d_h,
        )
        print(f"2. Create prescription: {r.status_code}")
        if r.status_code != 201:
            print(f"   Error: {r.text}")
            return
        pres_id = r.json()["id"]
        print(f"   id={pres_id}")

        # Poll for AI review
        print("3. Waiting for AI review...")
        review = None
        for attempt in range(50):
            await asyncio.sleep(3)
            r = await c.get(
                f"{BASE}/api/doctor/prescriptions/{pres_id}/review", headers=d_h
            )
            data = r.json()
            if data.get("review_outcome", "PENDING") != "PENDING":
                review = data
                break
            if attempt % 5 == 0:
                print(f"   Attempt {attempt + 1}: PENDING...")

        if not review:
            print("   FAIL: Review timed out")
            return

        outcome = review["review_outcome"]
        score = review.get("review_score")
        detail = review.get("review_detail", {})
        agent_scores = detail.get("agent_scores", [])

        print(f"4. Outcome: {outcome}, Score: {score}")
        for a in agent_scores:
            s = a["score"]
            print(
                f"   {a['agent_role']}: hit={s.get('hit_rate')} miss={s.get('miss_rate')}"
            )

        assert outcome in ("NORMAL", "WARNING", "BLOCK"), f"Bad outcome: {outcome}"
        assert score is not None and 0 <= score <= 100, f"Bad score: {score}"
        assert len(agent_scores) > 0, "No agent scores"
        print("   PASS: Review with agent scores")

        # State check
        r = await c.get(f"{BASE}/api/patient/appointments/{appt_id}", headers=p_h)
        appt_status = r.json()["status"]
        print(f"   Status: {appt_status}")

        if outcome == "BLOCK":
            assert appt_status == "IN_CONSULTATION", "Expected IN_CONSULTATION"
        else:
            assert appt_status == "DISPENSING", "Expected DISPENSING"
        print("   PASS: State transition correct")

        print(">>> P1-3: PASS <<<")

        # ========== P1-2: RECOVERY GUIDE ==========
        print("\n=== P1-2: Recovery Guide ===")

        if appt_status != "DISPENSING":
            print(f"SKIP: status={appt_status} (not DISPENSING)")
            return

        r = await c.post(
            f"{BASE}/api/doctor/appointments/{appt_id}/dispense", headers=d_h
        )
        print(f"5. Dispense: {r.status_code}")
        if r.status_code != 200:
            print(f"   Error: {r.text}")
            return
        print(f"   {r.json()}")

        # Wait for recovery
        print("6. Waiting for recovery guidance...")
        guidance = None
        final_status = ""
        for attempt in range(20):
            await asyncio.sleep(2)
            r = await c.get(f"{BASE}/api/patient/appointments/{appt_id}", headers=p_h)
            data = r.json()
            final_status = data["status"]
            triage = data.get("triage_result") or {}
            if final_status == "RECOVERY" and "recovery_guidance" in triage:
                guidance = triage["recovery_guidance"]
                break
            if attempt % 3 == 0:
                print(f"   Attempt {attempt + 1}: status={final_status}")

        assert final_status == "RECOVERY", f"Expected RECOVERY, got {final_status}"
        assert guidance, "No guidance generated"

        reminders = guidance.get("medication_reminders", [])
        restrictions = guidance.get("dietary_restrictions", [])
        follow_up = guidance.get("follow_up", {})

        print("7. Guidance:")
        for r in reminders:
            print(
                f"   [药] {r.get('drug')}: {r.get('dosage')} {r.get('timing')} - {r.get('note', '')}"
            )
        for d in restrictions[:3]:
            print(f"   [忌] {d.get('restriction')}: {d.get('reason')}")
        print(
            f"   [复] {follow_up.get('suggested_date', '?')}: {follow_up.get('reason', '?')}"
        )
        warnings = follow_up.get("warning_signs", [])
        if warnings:
            print(f"   [警] {warnings}")

        assert len(reminders) >= 1, "No reminders"
        assert len(restrictions) >= 1, "No restrictions"
        assert follow_up.get("suggested_date"), "No follow-up"
        print("   PASS: Complete recovery guidance")

        print(">>> P1-2: PASS <<<")


if __name__ == "__main__":
    asyncio.run(test())
