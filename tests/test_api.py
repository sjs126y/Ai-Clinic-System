"""集测"""

import random

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from app.main import app


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_register_and_login(client: AsyncClient):
    s = random.randint(10000, 99999)
    e = f"tt{s}@t.com"
    assert (
        await client.post(
            "/api/auth/register",
            json={
                "email": e,
                "password": "123",
                "name": "T",
                "role": "patient",
            },
        )
    ).status_code == 201
    r = await client.post("/api/auth/login", json={"email": e, "password": "123"})
    assert r.status_code == 200
    assert "access_token" in r.json()


@pytest.mark.asyncio
async def test_departments(client: AsyncClient):
    r = await client.get("/api/patient/departments")
    assert r.status_code == 200
    assert len(r.json()) > 0


@pytest.mark.asyncio
async def test_doctors(client: AsyncClient):
    dept_id = (await client.get("/api/patient/departments")).json()[0]["id"]
    r = await client.get(f"/api/patient/doctors?department_id={dept_id}")
    assert r.status_code == 200
