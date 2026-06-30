"""Redis 限流 — FastAPI Dependency，零侵入接入"""

from __future__ import annotations

from fastapi import Request, HTTPException

from app.config import settings


class RateLimiter:
    """可配置限流器工厂，避免 lambda 导致的 FastAPI 参数解析问题"""

    def __init__(
        self, key_prefix: str = "rate", max_requests: int = 60, window_seconds: int = 60
    ):
        self.key_prefix = key_prefix
        self.max_requests = max_requests
        self.window_seconds = window_seconds

    async def __call__(self, request: Request) -> None:
        import app.main as _m  # noqa: F811 — 动态读，lifespan 赋值后生效

        r = _m.redis
        if not r:
            return

        # 优先读 X-Forwarded-For（反向代理后 client.host 永远是 127.0.0.1）
        forwarded = request.headers.get("X-Forwarded-For")
        client_ip = (forwarded.split(",")[0].strip() if forwarded else None) or (
            request.client.host if request.client else "unknown"
        )
        key = f"rate:{self.key_prefix}:{client_ip}"

        current = await r.incr(key)
        if current == 1:
            await r.expire(key, self.window_seconds)

        if current > self.max_requests:
            raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")


# 预设实例（可通过环境变量 RATE_LOGIN_MAX / RATE_TRIAGE_MAX 配置）
login_limiter = RateLimiter(
    "login", max_requests=settings.rate_login_max, window_seconds=60
)
triage_limiter = RateLimiter(
    "triage", max_requests=settings.rate_triage_max, window_seconds=60
)
