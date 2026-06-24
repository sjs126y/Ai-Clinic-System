"""端到端验证"""
import asyncio, random
import httpx

API = "http://localhost:8000"

async def main():
    async with httpx.AsyncClient(base_url=API, timeout=60.0) as c:
        # 1. 注册新患者
        uid = random.randint(10000, 99999)
        email = f"e2e{uid}@test.com"
        r = await c.post("/api/auth/register", json={
            "email": email, "password": "test123", "name": f"E2E{uid}", "role": "patient",
        })
        assert r.status_code == 201, f"register failed: {r.status_code} {r.text}"
        pid = r.json()["id"]
        # 登录拿 token
        r = await c.post("/api/auth/login", json={"email": email, "password": "test123"})
        assert r.status_code == 200, f"login failed: {r.status_code}"
        token = r.json()["access_token"]
        ph = {"Authorization": f"Bearer {token}"}
        print(f"[1] Patient registered + logged in: id={pid}")

        # 2. 预约
        docs = (await c.get("/api/patient/doctors")).json()
        doc = docs[0]
        dr_name = doc["user"]["name"]
        schedules = (await c.get(f"/api/patient/schedules?doctor_id={doc['id']}")).json()
        s = [x for x in schedules if x["available"] > 0][0]
        r = await c.post("/api/patient/appointments", json={
            "doctor_id": doc["id"], "department_id": doc["department_id"],
            "schedule_id": s["id"], "scheduled_date": s["date"], "period": s["period"],
        }, headers=ph)
        assert r.status_code == 201, f"appointment failed: {r.status_code} {r.text}"
        appt = r.json()
        print(f"[2] Appointment: id={appt['id']} status={appt['status']} doctor={dr_name}")

        # 3. 医生登录 + 开始看诊
        r = await c.post("/api/auth/login", json={
            "email": f"d_{dr_name}@clinic.ai", "password": "123456"
        })
        assert r.status_code == 200, f"doctor login failed: {r.status_code}"
        doc_token = r.json()["access_token"]
        dh = {"Authorization": f"Bearer {doc_token}"}

        r = await c.patch(
            f"/api/doctor/appointments/{appt['id']}/start-consultation", headers=dh
        )
        assert r.status_code == 200, f"consultation failed: {r.status_code}"
        print(f"[3] Consultation: {r.json()['new_status']}")

        # 4. 开处方 + AI 审核
        r = await c.post("/api/doctor/prescriptions", json={
            "appointment_id": appt["id"],
            "items": [
                {"drug_name": "阿莫西林", "dosage": "500mg", "frequency": "tid", "duration": "7天"},
            ],
        }, headers=dh)
        print(f"[4] Prescription: HTTP {r.status_code}")
        rx = r.json()
        outcome = rx.get("review_outcome")
        score = rx.get("review_score")
        detail = rx.get("review_detail", {})
        print(f"    outcome={outcome} score={score}")

        if isinstance(detail, dict):
            if "error" in detail:
                print(f"    (LLM not available: {detail['error'][:80]}...)")
            elif "confirmed_issues" in detail:
                print(f"    issues={len(detail['confirmed_issues'])} agent_scores={len(detail.get('agent_scores', []))}")

        # 5. 查看审核结果
        if rx.get("id"):
            await asyncio.sleep(2)
            r = await c.get(f"/api/doctor/prescriptions/{rx['id']}/review", headers=dh)
            if r.status_code == 200:
                rev = r.json()
                print(f"[5] Review: outcome={rev.get('review_outcome')}")

        print("E2E done")

asyncio.run(main())
