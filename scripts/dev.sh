#!/bin/bash
# 杀掉 8002 端口上的旧进程（兼容 Windows / WSL / Linux）
fuser -k 8002/tcp 2>/dev/null || true
sleep 1
# 启动
uv run uvicorn app.main:app --host 0.0.0.0 --port 8002
