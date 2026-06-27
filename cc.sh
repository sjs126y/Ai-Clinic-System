#!/bin/bash
# 小马 CC 协调器 — 自动清除 Hermes venv 污染
# 用法: ./cc.sh 编写 "任务"
#       ./cc.sh 测试 "任务"
#       ./cc.sh list

unset VIRTUAL_ENV
export PATH="/d/Develop/New Folder/claude:$PATH"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
"$SCRIPT_DIR/.venv/Scripts/python.exe" "$SCRIPT_DIR/coordinator.py" "$@"
