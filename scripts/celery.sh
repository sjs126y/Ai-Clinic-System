#!/bin/bash
# Celery Worker 启动脚本
# --pool=solo 必须：prefork 跟 asyncpg 连接池冲突（Future attached to different loop）
export KOMBU_REDIS_PROTOCOL=2
uv run celery -A app.celery_app worker --pool=solo --loglevel=info
