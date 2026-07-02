"""Celery 替代 ensure_future — 处方审核 + 康复指导端到端测试"""

import asyncio
import time
import httpx
import random


async def test():
    async with httpx.AsyncClient(timeout=60) as c:
        s = random.randint(100000, 999999)
        print("--- Setup ---")
        await c.post(
            "http://localhost:8002/api/auth/register",
            json={
                "email": f"celery-test-{s}@test.com",
                "password": "test123",
                "name": "CeleryTest",
                "role": "patient",
            },
        )
        p_token = (
            await c.post(
                "http://localhost:8002/api/auth/login",
                json={"email": f"celery-test-{s}@test.com", "password": "test123"},
            )
        ).json()["access_token"]
        p_h = {"Authorization": f"Bearer {p_token}"}

        # Find a doctor with available schedules (prefer 心内科 which has most schedules)
        depts = (
            await c.get("http://localhost:8002/api/patient/departments", headers=p_h)
        ).json()
        # Sort: 心内科 first, then the rest
        depts.sort(key=lambda d: (0 if "心内" in d.get("name", "") else 1, d["name"]))
        doc = None
        sched = None
        for dept in depts:
            docs = (
                await c.get(
                    f"http://localhost:8002/api/patient/doctors?department_id={dept['id']}",
                    headers=p_h,
                )
            ).json()
            for d in docs:
                sch = (
                    await c.get(
                        f"http://localhost:8002/api/patient/schedules?doctor_id={d['id']}&days=14",
                        headers=p_h,
                    )
                ).json()
                avail = [s for s in sch if s["available"] > 0]
                if avail:
                    doc = d
                    sched = avail[0]
                    break
            if sched:
                break
        assert doc is not None and sched is not None, "No available schedules found"
        r = await c.post(
            "http://localhost:8002/api/patient/appointments",
            json={
                "doctor_id": doc["id"],
                "department_id": doc["department_id"],
                "schedule_id": sched["id"],
                "scheduled_date": sched["date"],
                "period": sched["period"],
            },
            headers=p_h,
        )
        appt_id = r.json()["id"]
        print(f"Appointment: {appt_id}")

        doc_user = doc["user"]
        d_token = (
            await c.post(
                "http://localhost:8002/api/auth/login",
                json={"email": doc_user["email"], "password": "123456"},
            )
        ).json()["access_token"]
        d_h = {"Authorization": f"Bearer {d_token}"}
        await c.patch(
            f"http://localhost:8002/api/doctor/appointments/{appt_id}/start-consultation",
            headers=d_h,
        )

        # ─── 处方审核 (Celery) ───
        print("\n--- Prescription Review (Celery) ---")
        t0 = time.time()
        r = await c.post(
            "http://localhost:8002/api/doctor/prescriptions",
            json={
                "appointment_id": appt_id,
                "items": [
                    {
                        "drug_name": "阿莫西林",
                        "dosage": "0.5g",
                        "frequency": "每日三次",
                        "duration": "7天",
                    }
                ],
            },
            headers=d_h,
        )
        assert r.status_code == 201, f"Create failed: {r.text}"
        pres_id = r.json()["id"]
        print(f"Create: {r.status_code} id={pres_id} ({time.time() - t0:.1f}s)")

        # 轮询审核结果
        for attempt in range(90):
            await asyncio.sleep(1)
            r = await c.get(
                f"http://localhost:8002/api/doctor/prescriptions/{pres_id}/review",
                headers=d_h,
            )
            outcome = r.json().get("review_outcome", "PENDING")
            if outcome != "PENDING":
                elapsed = time.time() - t0
                data = r.json()
                print(
                    f"Review: {outcome} score={data.get('review_score')} ({elapsed:.1f}s total)"
                )
                detail = data.get("review_detail", {})
                for a in detail.get("agent_scores", []):
                    s = a["score"]
                    print(
                        f"  {a['agent_role']}: hit={s.get('hit_rate')} miss={s.get('miss_rate')}"
                    )
                # 状态检查
                r2 = await c.get(
                    f"http://localhost:8002/api/patient/appointments/{appt_id}",
                    headers=p_h,
                )
                st = r2.json()["status"]
                print(f"State: {st}")
                assert st in ("DISPENSING", "IN_CONSULTATION"), f"Bad state: {st}"
                print(">>> Celery Review: PASS <<<")

                # ─── 康复指导 (Celery) ───
                if st == "DISPENSING":
                    print("\n--- Recovery Guidance (Celery) ---")
                    r = await c.post(
                        f"http://localhost:8002/api/doctor/appointments/{appt_id}/dispense",
                        headers=d_h,
                    )
                    assert r.status_code == 200, f"Dispense failed: {r.text}"
                    print("Dispense: OK")
                    for attempt2 in range(20):
                        await asyncio.sleep(2)
                        r = await c.get(
                            f"http://localhost:8002/api/patient/appointments/{appt_id}",
                            headers=p_h,
                        )
                        data2 = r.json()
                        if data2["status"] == "RECOVERY":
                            guidance = data2.get("triage_result", {}).get(
                                "recovery_guidance", {}
                            )
                            n_reminders = len(guidance.get("medication_reminders", []))
                            n_restrictions = len(
                                guidance.get("dietary_restrictions", [])
                            )
                            print(
                                f"Recovery: {data2['status']} reminders={n_reminders} restrictions={n_restrictions}"
                            )
                            assert n_reminders >= 1, "No reminders"
                            assert n_restrictions >= 1, "No restrictions"
                            print(">>> Celery Recovery: PASS <<<")
                            break
                return
            if attempt % 15 == 0:
                print(f"  {attempt}s: PENDING...")
        print(f"FAIL: Review timed out after {time.time() - t0:.0f}s")


if __name__ == "__main__":
    asyncio.run(test())
