"""会话记忆管理 — Redis 封装，Harness 自己读写历史"""

from __future__ import annotations

import json
from typing import Any

import redis.asyncio as aioredis


class MemoryProvider:
    """按 user_id 管理对话上下文，封装 Redis 操作"""

    def __init__(
        self,
        redis: aioredis.Redis,
        prefix: str = "agent:memory",
        ttl: int = 1800,
        max_messages: int = 50,
    ):
        self._redis = redis
        self._prefix = prefix
        self._ttl = ttl
        self._max_messages = max_messages

    def _key(self, user_id: str) -> str:
        return f"{self._prefix}:{user_id}"

    async def load(self, user_id: str) -> list[dict[str, Any]]:
        """加载对话历史"""
        raw = await self._redis.get(self._key(user_id))
        if raw:
            return json.loads(raw)
        return []

    async def save(self, user_id: str, messages: list[dict[str, Any]]):
        """保存对话历史（截断到 max_messages）"""
        trimmed = messages[-self._max_messages :]
        await self._redis.set(
            self._key(user_id),
            json.dumps(trimmed, ensure_ascii=False),
            ex=self._ttl,
        )

    async def clear(self, user_id: str):
        """清除对话历史"""
        await self._redis.delete(self._key(user_id))

    async def ttl(self, user_id: str) -> int:
        """获取剩余过期时间（秒），-1=永不过期，-2=key不存在"""
        return await self._redis.ttl(self._key(user_id))

    async def get_display_history(self, user_id: str) -> list[dict[str, Any]]:
        """提取可展示消息 + 卡片数据"""
        messages = await self.load(user_id)
        display: list[dict[str, Any]] = []
        card = None
        for m in messages:
            role = m.get("role", "")
            # 提取卡片数据
            if role == "system" and "card" in m:
                try:
                    card = json.loads(m["card"])
                except (json.JSONDecodeError, TypeError):
                    pass
                continue
            if role == "system":
                continue
            if role == "tool":
                continue
            if role == "assistant":
                if "tool_calls" in m and not m.get("content"):
                    continue
                content = m.get("content", "")
                if content:
                    display.append({"role": "agent", "content": content})
            elif role == "user":
                display.append({"role": "user", "content": m.get("content", "")})
        return {"history": display, "card": card}
