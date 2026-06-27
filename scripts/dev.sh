#!/bin/bash
# 杀掉 8002 端口上的旧进程
PID=$(netstat -ano 2>/dev/null | grep ':8002 ' | grep LISTENING | awk '{print $NF}' | head -1)
if [ -n "$PID" ] && [ "$PID" != "0" ]; then
  taskkill //F //PID "$PID" 2>/dev/null
  echo "Killed PID $PID on :8002"
fi
sleep 1
# 启动
uv run uvicorn app.main:app --host 0.0.0.0 --port 8002
