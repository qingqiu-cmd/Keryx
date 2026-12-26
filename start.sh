#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PYTHON_BIN="${PYTHON_BIN:-python3}"

echo "== Keryx 启动器 =="

if command -v uv >/dev/null 2>&1; then
  if [ ! -x ".venv/bin/python" ]; then
    echo "使用 uv 创建虚拟环境 .venv ..."
    uv venv --python "$PYTHON_BIN" .venv
  fi
  echo "使用 uv 安装依赖 ..."
  uv pip install --python ".venv/bin/python" -r requirements.txt -e .
  PY=".venv/bin/python"
else
  if [ ! -x ".venv/bin/python" ]; then
    echo "创建虚拟环境 .venv ..."
    if ! "$PYTHON_BIN" -m venv .venv; then
      echo "创建虚拟环境失败。"
      echo "Ubuntu/WSL 请先安装：sudo apt install python3-venv"
      echo "或者安装 uv 后重试：https://docs.astral.sh/uv/"
      exit 1
    fi
  fi
  PY=".venv/bin/python"
  if [ ! -x "$PY" ]; then
    echo "未找到虚拟环境解释器，尝试使用当前环境。"
    PY="$PYTHON_BIN"
  fi
  "$PY" -m pip install -r requirements.txt -e .
fi

echo "封面入口：http://127.0.0.1:8000"
echo "工作台：http://127.0.0.1:8000/workspace"
echo "API 文档：http://127.0.0.1:8000/api/docs"
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
