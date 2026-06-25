#!/bin/bash
# 杀掉 8001 端口上的旧进程
PID=$(netstat -ano 2>/dev/null | grep ":8001 " | grep LISTENING | awk '{print $5}' | head -1)
if [ -n "$PID" ]; then
  taskkill //F //PID "$PID" 2>/dev/null && echo "Killed PID $PID on :8001"
fi
# 启动
uv run uvicorn app.main:app --host localhost --port 8001 --reload
