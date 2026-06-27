"""Celery 应用 — 异步任务队列（替代 asyncio.ensure_future）"""

from __future__ import annotations

# 必须在 import Celery 前设，kombu 读取此变量决定 Redis 协议版本
import os

os.environ["KOMBU_REDIS_PROTOCOL"] = "2"

from celery import Celery

from app.config import settings

# Celery 的 kombu 不认 ?protocol=2（那是 async Redis 用的），去掉
_broker_url = settings.redis_url.replace("?protocol=2", "")

celery = Celery(
    "ai_clinic",
    broker=_broker_url,
    backend=_broker_url,  # 结果也存 Redis
    broker_transport_options={"visibility_timeout": 3600},  # 1小时超时
)

celery.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Shanghai",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,  # 任务完成后才确认，Worker 挂了自动回到队列
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # 一次只取一个任务，公平调度
    task_soft_time_limit=180,  # 3 分钟软超时（抛异常）
    task_time_limit=300,  # 5 分钟硬超时（杀进程）
    task_default_retry_delay=10,  # 重试间隔 10s
    task_max_retries=3,  # 最多重试 3 次
    result_expires=3600,  # 结果 1 小时后过期
)

# 显式导入任务，确保 Celery worker 发现它们
# 必须在 celery 实例创建之后导入（tasks 依赖 celery_app.celery）
import app.tasks.review_tasks  # noqa: E402, F401
