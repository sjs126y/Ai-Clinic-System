#!/bin/bash
# 杀掉 8002 端口上的旧进程
PID=$(netstat -ano 2>/dev/null | grep ":8002 " | grep LISTENING | awk '{print $5}' | head -1)
if [ -n "$PID" ]; then
  taskkill //F //PID "$PID" 2>/dev/null && echo "Killed PID $PID on :8002"
fi
# 启动（不用 --reload，WatchFiles 在 Windows 上不稳定会杀 worker）
uv run uvicorn app.main:app --host localhost --port 8002
