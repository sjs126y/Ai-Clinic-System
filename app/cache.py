"""药品缓存层 — 启动时全量加载到 Redis，搜索走内存"""

from __future__ import annotations

import json
from typing import Any

import redis.asyncio as aioredis

MEDICINES_CACHE_KEY = "cache:medicines"


async def load_medicines_cache(redis: aioredis.Redis) -> None:
    """从 PostgreSQL 加载全量药品到 Redis"""
    from sqlalchemy import select
    from app.database import async_session
    from app.models.medicine import Medicine

    async with async_session() as db:
        result = await db.execute(select(Medicine).order_by(Medicine.name))
        medicines = result.scalars().all()
        data = [
            {
                "id": m.id,
                "name": m.name,
                "category": m.category,
                "common_dosage": m.common_dosage,
                "common_frequency": m.common_frequency,
                "description": m.description,
            }
            for m in medicines
        ]
        await redis.set(MEDICINES_CACHE_KEY, json.dumps(data, ensure_ascii=False))


async def search_medicines(
    redis: aioredis.Redis,
    query: str = "",
    category: str = "",
    limit: int = 10,
) -> list[dict[str, Any]]:
    """从 Redis 缓存搜索药品（内存过滤，毫秒级）"""
    raw = await redis.get(MEDICINES_CACHE_KEY)
    if not raw:
        return []

    medicines: list[dict[str, Any]] = json.loads(raw)

    if query:
        q = query.lower().strip()
        medicines = [m for m in medicines if q in m["name"].lower()]

    if category:
        medicines = [m for m in medicines if m["category"] == category]

    return medicines[:limit]


async def invalidate_medicines_cache(redis: aioredis.Redis) -> None:
    """新增/修改药品后刷新缓存"""
    await load_medicines_cache(redis)
