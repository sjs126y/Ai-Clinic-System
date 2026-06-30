"""清洗所有患者端数据（保留医生/科室/排班/药品/知识库/admin/agent）"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.redis_client import get_redis


DELETE_ORDER = [
    "agent_scores",
    "prescription_items",
    "prescriptions",
    "visit_records",
    "payments",
    "reviews",
    "appointments",
]

RESET_SEQUENCES = [
    "agent_scores_id_seq",
    "prescription_items_id_seq",
    "prescriptions_id_seq",
    "visit_records_id_seq",
    "payments_id_seq",
    "reviews_id_seq",
    "appointments_id_seq",
    "users_id_seq",
]


async def clean(db: AsyncSession):
    for table in DELETE_ORDER:
        result = await db.execute(text(f"DELETE FROM {table}"))
        print(f"  deleted from {table}: {result.rowcount} rows")

    result = await db.execute(
        text("DELETE FROM users WHERE role = 'PATIENT' RETURNING id")
    )
    deleted_patients = result.scalars().all()
    print(f"  deleted patients: {len(deleted_patients)}")

    for seq in RESET_SEQUENCES:
        await db.execute(text(f"ALTER SEQUENCE {seq} RESTART WITH 1"))

    await db.commit()

    redis = get_redis()
    if redis:
        keys = await redis.keys("agent:memory:*")
        if keys:
            await redis.delete(*keys)
            print(f"  cleared redis patient memory keys: {len(keys)}")
        # 清除 medicine cache 之外的 patient 相关缓存可以后续按需处理


async def main():
    print("开始清洗患者端数据...")
    async with async_session() as db:
        await clean(db)
    print("清洗完成。")


if __name__ == "__main__":
    asyncio.run(main())
