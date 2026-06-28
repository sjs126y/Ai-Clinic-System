"""实体缓存层 — 科室/医生高频读，写操作时自动刷新。

策略：Read-through + Write-invalidate
- 读：Redis 命中直接返回，未命中查 DB 回填
- 写：DB 成功后重建对应 key
- 所有数据 PostgreSQL 是唯一真相源，Redis 仅缓存
"""

from __future__ import annotations

import json
from typing import Any


def _r():
    import app.main as _m

    return _m.redis


# Key 命名：cache:{entity}:{scope}
KEY_DEPTS = "cache:depts:all"
KEY_DOCS_ALL = "cache:docs:patient:all"  # 患者端（不含 rating_avg）
KEY_DOC_BY_ID = "cache:doc:patient:{}"  # 单个医生


async def _cache_get(key: str) -> list[dict] | dict | None:
    r = _r()
    if not r:
        return None
    raw = await r.get(key)
    return json.loads(raw) if raw else None


async def _cache_set(key: str, data: Any) -> None:
    r = _r()
    if not r:
        return
    await r.set(key, json.dumps(data, ensure_ascii=False))


async def _cache_delete(*keys: str) -> None:
    r = _r()
    if not r:
        return
    for k in keys:
        await r.delete(k)


# ─── Departments ───


async def get_departments() -> list[dict]:
    cached = await _cache_get(KEY_DEPTS)
    if cached is not None:
        return cached
    from app.database import async_session
    from app.models.department import Department
    from sqlalchemy import select

    async with async_session() as db:
        result = await db.execute(select(Department).order_by(Department.name))
        depts = [
            {"id": d.id, "name": d.name, "description": d.description}
            for d in result.scalars().all()
        ]
    await _cache_set(KEY_DEPTS, depts)
    return depts


async def refresh_departments() -> None:
    """管理员增删改科室后调用"""
    await _cache_delete(KEY_DEPTS)


# ─── Doctors (患者端视图) ───


async def _build_doctor_dict(d) -> dict:
    """ORM 对象 → 患者端可见字段（不含 rating_avg）"""
    return {
        "id": d.id,
        "user_id": d.user_id,
        "department_id": d.department_id,
        "title": d.title,
        "specialty": d.specialty,
        "tags": d.tags or [],
        "user": {
            "id": d.user.id,
            "email": d.user.email,
            "name": d.user.name,
            "role": d.user.role.value,
            "phone": d.user.phone,
            "gender": d.user.gender,
        },
        "department": {
            "id": d.department.id,
            "name": d.department.name,
            "description": d.department.description,
        }
        if d.department
        else None,
    }


async def get_doctors_patient_view(
    department_id: int | None = None,
    date: str | None = None,
    gender: str | None = None,
) -> list[dict]:
    """患者端查医生，先走缓存全量再内存过滤"""
    cached = await _cache_get(KEY_DOCS_ALL)
    if cached is None:
        from app.database import async_session
        from app.models.doctor import Doctor
        from sqlalchemy import select
        from sqlalchemy.orm import joinedload

        async with async_session() as db:
            result = await db.execute(
                select(Doctor).options(
                    joinedload(Doctor.user), joinedload(Doctor.department)
                )
            )
            doctors = result.unique().scalars().all()
            cached = [await _build_doctor_dict(d) for d in doctors]
        await _cache_set(KEY_DOCS_ALL, cached)

    # 内存过滤
    if department_id:
        cached = [d for d in cached if d["department_id"] == department_id]
    if date:
        # date 过滤需要排班表，走 DB（低频）
        from app.database import async_session
        from app.models.doctor import Doctor as DoctorModel
        from app.models.schedule import Schedule
        from sqlalchemy import select
        from sqlalchemy.orm import joinedload

        async with async_session() as db:
            result = await db.execute(
                select(DoctorModel)
                .options(
                    joinedload(DoctorModel.user), joinedload(DoctorModel.department)
                )
                .join(Schedule, Schedule.doctor_id == DoctorModel.id)
                .where(Schedule.date == date)
                .distinct()
            )
            doctors = result.unique().scalars().all()
            cached = [await _build_doctor_dict(d) for d in doctors]
    if gender:
        cached = [d for d in cached if d["user"]["gender"] == gender]

    return cached


async def get_doctor_patient_view(doctor_id: int) -> dict | None:
    """单个医生患者端视图"""
    key = KEY_DOC_BY_ID.format(doctor_id)
    cached = await _cache_get(key)
    if cached is not None:
        return cached

    from app.database import async_session
    from app.models.doctor import Doctor
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    async with async_session() as db:
        result = await db.execute(
            select(Doctor)
            .options(joinedload(Doctor.user), joinedload(Doctor.department))
            .where(Doctor.id == doctor_id)
        )
        d = result.scalar_one_or_none()
        if not d:
            return None
        data = await _build_doctor_dict(d)
    await _cache_set(key, data)
    return data


async def refresh_doctors() -> None:
    """管理员增删改医生后调用，清所有医生缓存"""
    # 简单策略：全清。因为医生少（~20），重建成本极低
    keys = [KEY_DOCS_ALL]
    # 也删单个 key（如果有的话）
    for i in range(1, 200):  # 覆盖已知 ID 范围
        keys.append(KEY_DOC_BY_ID.format(i))
    await _cache_delete(*keys)
