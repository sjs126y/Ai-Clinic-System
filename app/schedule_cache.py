"""排班余量缓存 — 预约/取消时实时更新 Redis，查询走缓存"""

from __future__ import annotations

import datetime as _dt

CACHE_PREFIX = "sched:available"


def _r():
    import app.main as _m
    return _m.redis


def _key(doctor_id: int, date: _dt.date, period: str) -> str:
    return f"{CACHE_PREFIX}:{doctor_id}:{date.isoformat()}:{period}"


async def get_available(doctor_id: int, date: _dt.date, period: str) -> int | None:
    """读取缓存余量，没命中返回 None"""
    r = _r()
    if not r:
        return None
    v = await r.get(_key(doctor_id, date, period))
    return int(v) if v is not None else None


async def set_available(
    doctor_id: int, date: _dt.date, period: str, available: int
) -> None:
    """写入缓存余量（创建排班 / 初次查询回填）"""
    r = _r()
    if not r:
        return
    # 排班缓存到次日凌晨过期
    tomorrow = (_dt.date.today() + _dt.timedelta(days=1)).isoformat()
    midnight = f"{tomorrow}T00:00:00"
    await r.set(_key(doctor_id, date, period), str(available))
    await r.expireat(_key(doctor_id, date, period), midnight)


async def decr_available(doctor_id: int, date: _dt.date, period: str) -> int:
    """预约成功减 1，返回最新余量（自动回填若缓存未命中）"""
    r = _r()
    if not r:
        return 0
    k = _key(doctor_id, date, period)
    v = await r.get(k)
    if v is None:
        # 冷启动回填：查 DB 后缓存
        from app.database import async_session
        from app.models.schedule import Schedule
        from sqlalchemy import select

        async with async_session() as db:
            result = await db.execute(
                select(Schedule).where(
                    Schedule.doctor_id == doctor_id,
                    Schedule.date == date,
                    Schedule.period == period.upper(),
                )
            )
            sched = result.scalar_one_or_none()
            if not sched:
                return 0
            available = sched.max_patients - sched.booked_count
            await r.set(k, str(available - 1))
            await r.expireat(k, _midnight_ts())
            return available - 1
    current = await r.decr(k)
    return current


async def incr_available(doctor_id: int, date: _dt.date, period: str) -> None:
    """取消预约释放 1 个名额"""
    r = _r()
    if not r:
        return
    await r.incr(_key(doctor_id, date, period))


def _midnight_ts() -> int:
    """次日零点的时间戳"""
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    tomorrow = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return int(tomorrow.timestamp())
