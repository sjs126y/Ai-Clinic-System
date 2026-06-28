from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.config import settings
import app.redis_client as redis_client

redis: Redis | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[arg-type]
    global redis
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    redis_client.redis = redis
    # 启动时加载药品缓存到 Redis
    try:
        from app.cache import load_medicines_cache

        await load_medicines_cache(redis)
        print("药品缓存已加载到 Redis")
    except Exception as e:
        print(f"缓存加载失败（数据库可能未就绪）: {e}")
    yield
    if redis:
        await redis.close()


app = FastAPI(
    title="AI 诊所预约系统",
    description="传统后端 + AI Agent 的医疗预约系统",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {"status": "ok"}


# 注册路由
from app.api.auth import router as auth_router  # noqa: E402
from app.api.patient import router as patient_router  # noqa: E402
from app.api.doctor import router as doctor_router  # noqa: E402
from app.api.admin import router as admin_router  # noqa: E402
from app.api.payment import router as payment_router  # noqa: E402

app.include_router(auth_router)
app.include_router(patient_router)
app.include_router(doctor_router)
app.include_router(admin_router)
app.include_router(payment_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app", host=settings.app_host, port=settings.app_port, reload=True
    )
