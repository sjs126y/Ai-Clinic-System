"""
全局 Redis 客户端引用。

由 app.main.lifespan 初始化，其他模块可通过 get_redis() 获取。
搬到这里是为了打破 app.main ↔ app.api.patient 之间的循环导入。
"""

from __future__ import annotations

from redis.asyncio import Redis

redis: Redis | None = None


def get_redis() -> Redis | None:
    return redis
