#!/bin/bash
# 占星生时校正 Skill - 快速运行脚本
# 用法: bash run.sh <command> <json_args>
# 示例: bash run.sh chart '{"year":1990,"month":6,"day":15,"hour":14,"minute":0,"latitude":31.23,"longitude":121.47}'
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="/d/ProgramData/miniconda3/python.exe"

echo "{\"command\": \"$1\", \"args\": $2}" | "$PYTHON" -B "$SCRIPT_DIR/runner.py"
