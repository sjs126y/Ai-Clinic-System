#!/bin/bash
# Celery Worker 启动脚本 — 必须先设环境变量再启动
export KOMBU_REDIS_PROTOCOL=2
uv run celery -A app.celery_app worker --concurrency=3 --loglevel=info
