"""集成测试 — AI 诊所预约系统 (Round 2)

覆盖: 认证/科室/医生/排班/预约/管理端/评价/Agent/RAG/边界
"""

from __future__ import annotations

import random

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ═══════════════════════ 辅助函数 ═══════════════════════


def _r() -> int:
    return random.randint(100000, 999999)


async def _register(client, role="patient", email=None):
    s = _r()
    e = email or f"tt{s}@t.com"
    resp = await client.post(
        "/api/auth/register",
        json={"email": e, "password": "test123", "name": f"T{s}", "role": role},
    )
    return e, "test123", resp


async def _login(client, email, password):
    return await client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


async def _get_admin_token(client):
    return (await _login(client, "admin@clinic.ai", "admin123")).json()["access_token"]


async def _get_agent_token(client):
    return (await _login(client, "agent@clinic.ai", "agent123")).json()["access_token"]


async def _find_schedule(client, doc_idx=0):
    doctors = (await client.get("/api/patient/doctors")).json()
    doc = doctors[doc_idx]
    schedules = (
        await client.get(f"/api/patient/schedules?doctor_id={doc['id']}")
    ).json()
    for s in schedules:
        if s["available"] > 0:
            return s, doc
    pytest.skip(f"Doctor {doc['id']} has no available slots")


# ═══════════════════════ 1. 基础 ═══════════════════════


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


# ═══════════════════════ 2. 认证 ═══════════════════════


@pytest.mark.asyncio
async def test_register_success(client):
    _, __, resp = await _register(client)
    assert resp.status_code == 201
    data = resp.json()
    assert "password_hash" not in data
    assert data["role"] == "patient"


@pytest.mark.asyncio
async def test_register_duplicate_409(client):
    email, _, _ = await _register(client)
    resp = await client.post(
        "/api/auth/register",
        json={"email": email, "password": "x", "name": "X", "role": "patient"},
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_register_invalid_role_400(client):
    resp = await client.post(
        "/api/auth/register",
        json={
            "email": f"x{_r()}@t.com",
            "password": "123",
            "name": "X",
            "role": "nurse",
        },
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_login_returns_token(client):
    email, pwd, _ = await _register(client)
    resp = await _login(client, email, pwd)
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_login_wrong_password_401(client):
    email, _, _ = await _register(client)
    resp = await _login(client, email, "wrong")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_401(client):
    resp = await _login(client, f"no{_r()}@t.com", "x")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_me_returns_user(client):
    email, pwd, _ = await _register(client)
    token = (await _login(client, email, pwd)).json()["access_token"]
    resp = await client.get("/api/auth/me", headers=_auth(token))
    assert resp.status_code == 200
    assert resp.json()["email"] == email


@pytest.mark.asyncio
async def test_me_no_token_401(client):
    assert (await client.get("/api/auth/me")).status_code == 401


@pytest.mark.asyncio
async def test_patient_blocked_from_admin(client):
    email, pwd, _ = await _register(client)
    token = (await _login(client, email, pwd)).json()["access_token"]
    assert (
        await client.get("/api/admin/stats", headers=_auth(token))
    ).status_code == 403


# ═══════════════════════ 3. 科室 & 医生（公开） ═══════════════════════


@pytest.mark.asyncio
async def test_list_departments(client):
    r = await client.get("/api/patient/departments")
    assert r.status_code == 200
    depts = r.json()
    assert len(depts) >= 8
    assert "name" in depts[0]


@pytest.mark.asyncio
async def test_list_doctors_no_rating_avg(client):
    r = await client.get("/api/patient/doctors")
    assert r.status_code == 200
    for d in r.json():
        assert "rating_avg" not in d


@pytest.mark.asyncio
async def test_list_doctors_filter_department(client):
    dept_id = (await client.get("/api/patient/departments")).json()[0]["id"]
    r = await client.get(f"/api/patient/doctors?department_id={dept_id}")
    assert r.status_code == 200
    for d in r.json():
        assert d["department_id"] == dept_id


@pytest.mark.asyncio
async def test_get_doctor_detail(client):
    doc_id = (await client.get("/api/patient/doctors")).json()[0]["id"]
    r = await client.get(f"/api/patient/doctors/{doc_id}")
    assert r.status_code == 200
    assert r.json()["user"] is not None


@pytest.mark.asyncio
async def test_doctor_not_found_404(client):
    assert (await client.get("/api/patient/doctors/99999")).status_code == 404


# ═══════════════════════ 4. 排班（公开） ═══════════════════════


@pytest.mark.asyncio
async def test_list_schedules(client):
    doc_id = (await client.get("/api/patient/doctors")).json()[0]["id"]
    r = await client.get(f"/api/patient/schedules?doctor_id={doc_id}")
    assert r.status_code == 200
    for s in r.json():
        assert s["available"] == s["max_patients"] - s["booked_count"]


# ═══════════════════════ 5. 预约 ═══════════════════════


@pytest.mark.asyncio
async def test_create_appointment(client):
    email, pwd, _ = await _register(client)
    token = (await _login(client, email, pwd)).json()["access_token"]
    s, doc = await _find_schedule(client, doc_idx=0)

    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": doc["id"],
            "department_id": doc["department_id"],
            "schedule_id": s["id"],
            "scheduled_date": s["date"],
            "period": s["period"],
        },
        headers=_auth(token),
    )
    assert resp.status_code == 201
    assert resp.json()["status"] in (
        "PENDING",
        "CONFIRMED",
    )  # PENDING if payment flow enabled


@pytest.mark.asyncio
async def test_appointment_no_auth_401(client):
    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": 1,
            "department_id": 1,
            "schedule_id": 1,
            "scheduled_date": "2026-07-01",
            "period": "AM",
        },
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_overbook_409(client):
    """超卖防护：SELECT FOR UPDATE"""
    s, doc = await _find_schedule(client, doc_idx=1)
    # 填满
    for _ in range(s["available"]):
        e, pw, _ = await _register(client)
        tok = (await _login(client, e, pw)).json()["access_token"]
        await client.post(
            "/api/patient/appointments",
            json={
                "doctor_id": doc["id"],
                "department_id": doc["department_id"],
                "schedule_id": s["id"],
                "scheduled_date": s["date"],
                "period": s["period"],
            },
            headers=_auth(tok),
        )
    # 再约
    e2, pw2, _ = await _register(client)
    tok2 = (await _login(client, e2, pw2)).json()["access_token"]
    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": doc["id"],
            "department_id": doc["department_id"],
            "schedule_id": s["id"],
            "scheduled_date": s["date"],
            "period": s["period"],
        },
        headers=_auth(tok2),
    )
    assert resp.status_code == 409
    assert "已约满" in resp.json()["detail"]


@pytest.mark.asyncio
async def test_appointment_detail_privacy(client):
    """跨用户隐私隔离"""
    e_a, pw_a, _ = await _register(client)
    tok_a = (await _login(client, e_a, pw_a)).json()["access_token"]
    s, doc = await _find_schedule(client, doc_idx=2)

    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": doc["id"],
            "department_id": doc["department_id"],
            "schedule_id": s["id"],
            "scheduled_date": s["date"],
            "period": s["period"],
        },
        headers=_auth(tok_a),
    )
    appt_id = resp.json()["id"]

    # 本人可看
    r = await client.get(f"/api/patient/appointments/{appt_id}", headers=_auth(tok_a))
    assert r.status_code == 200

    # 别人不能看
    e_b, pw_b, _ = await _register(client)
    tok_b = (await _login(client, e_b, pw_b)).json()["access_token"]
    r = await client.get(f"/api/patient/appointments/{appt_id}", headers=_auth(tok_b))
    assert r.status_code == 403


# ═══════════════════════ 6. 管理端 ═══════════════════════


@pytest.mark.asyncio
async def test_admin_stats(client):
    token = await _get_admin_token(client)
    r = await client.get("/api/admin/stats", headers=_auth(token))
    assert r.status_code == 200
    for k in ("patients", "doctors", "departments", "appointments"):
        assert k in r.json()


@pytest.mark.asyncio
async def test_admin_create_department_201(client):
    token = await _get_admin_token(client)
    dept_name = f"测试科室{_r()}"
    resp = await client.post(
        "/api/admin/departments",
        json={"name": dept_name},
        headers=_auth(token),
    )
    assert resp.status_code == 201
    # 清理：删除测试创建的科室
    dept_id = resp.json()["id"]
    await client.delete(f"/api/admin/departments/{dept_id}", headers=_auth(token))


@pytest.mark.asyncio
async def test_admin_create_doctor_201(client):
    token = await _get_admin_token(client)
    dept_id = (await client.get("/api/patient/departments")).json()[0]["id"]
    resp = await client.post(
        "/api/admin/doctors",
        json={
            "email": f"doc{_r()}@c.com",
            "name": f"Dr{_r()}",
            "department_id": dept_id,
            "title": "主任医师",
        },
        headers=_auth(token),
    )
    assert resp.status_code == 201
    assert resp.json()["title"] == "主任医师"


@pytest.mark.asyncio
async def test_admin_create_schedule_201(client):
    """添加排班 + 重复校验 409"""
    import datetime

    token = await _get_admin_token(client)
    doc_id = (await client.get("/api/patient/doctors")).json()[0]["id"]
    # 使用随机远期日期避免与 seed/历史数据冲突
    offset = 60 + hash(str(datetime.datetime.now())) % 300
    date_str = str(datetime.date.today() + datetime.timedelta(days=offset))
    resp = await client.post(
        "/api/admin/schedules",
        json={
            "doctor_id": doc_id,
            "date": date_str,
            "period": "AM",
            "max_patients": 10,
        },
        headers=_auth(token),
    )
    assert resp.status_code == 201
    # 重复创建应 409
    resp2 = await client.post(
        "/api/admin/schedules",
        json={
            "doctor_id": doc_id,
            "date": date_str,
            "period": "AM",
            "max_patients": 10,
        },
        headers=_auth(token),
    )
    assert resp2.status_code == 409


# ═══════════════════════ 7. Agent ═══════════════════════


@pytest.mark.asyncio
async def test_agent_can_create_appointment(client):
    """修复后 agent 可以帮患者创建预约"""
    token = await _get_agent_token(client)
    s, doc = await _find_schedule(client, doc_idx=3)
    # 先注册一个患者，让 agent 替这个患者约
    e_p, pw_p, _ = await _register(client)
    tok_p = (await _login(client, e_p, pw_p)).json()["access_token"]
    patient_id = (await client.get("/api/auth/me", headers=_auth(tok_p))).json()["id"]

    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": doc["id"],
            "department_id": doc["department_id"],
            "schedule_id": s["id"],
            "scheduled_date": s["date"],
            "period": s["period"],
            "patient_id": patient_id,
        },
        headers=_auth(token),
    )
    assert resp.status_code == 201
    assert resp.json()["patient_id"] == patient_id


# ═══════════════════════ 8. RAG ═══════════════════════


@pytest.mark.asyncio
async def test_knowledge_embeddings_table_has_data(client):
    """23 条知识规则已编码入库（需要 BGE-M3 模型）"""
    from app.rag.embedding import _get_dense

    if _get_dense() is None:
        pytest.skip("BGE-M3 model not available")

    from app.database import async_session
    from sqlalchemy import text

    async with async_session() as db:
        r = await db.execute(text("SELECT COUNT(*) FROM knowledge_embeddings"))
        assert r.scalar() >= 23


@pytest.mark.asyncio
async def test_rag_keyword_fallback_works(client):
    """关键词回退在 DB 无数据时也能工作"""
    from app.rag.retriever import _keyword_fallback  # noqa: E402

    results = _keyword_fallback(["阿莫西林", "华法林"], top_k=5)
    assert len(results) > 0
    assert results[0]["severity"] in ("严重", "警告", "禁止")


# ═══════════════════════ 9. 边界 ═══════════════════════


@pytest.mark.asyncio
async def test_nonexistent_schedule_404(client):
    email, pwd, _ = await _register(client)
    token = (await _login(client, email, pwd)).json()["access_token"]
    doc = (await client.get("/api/patient/doctors")).json()[0]
    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": doc["id"],
            "department_id": doc["department_id"],
            "schedule_id": 99999,
            "scheduled_date": "2026-12-01",
            "period": "AM",
        },
        headers=_auth(token),
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_review_blocked_for_active_appointment(client):
    """未完成预约不能评价"""
    email, pwd, _ = await _register(client)
    token = (await _login(client, email, pwd)).json()["access_token"]
    s, doc = await _find_schedule(client, doc_idx=4)

    resp = await client.post(
        "/api/patient/appointments",
        json={
            "doctor_id": doc["id"],
            "department_id": doc["department_id"],
            "schedule_id": s["id"],
            "scheduled_date": s["date"],
            "period": s["period"],
        },
        headers=_auth(token),
    )
    appt_id = resp.json()["id"]

    resp = await client.post(
        f"/api/patient/appointments/{appt_id}/review",
        json={"appointment_id": appt_id, "doctor_id": doc["id"], "rating": 5},
        headers=_auth(token),
    )
    assert resp.status_code == 400
    assert "仅已完成就诊可评价" in resp.json()["detail"]
