#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"
BACKEND_PID=""
CLEANED_UP=0

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "❌ 缺少命令: $cmd"
    exit 1
  fi
}

check_python() {
  require_cmd python3
  if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "❌ 需要 Python >= 3.10"
    exit 1
  fi
}

check_node() {
  require_cmd node
  local major
  major="$(node -p 'process.versions.node.split(".")[0]')"
  if [ "$major" -lt 18 ]; then
    echo "❌ 需要 Node >= 18"
    exit 1
  fi
}

cleanup() {
  if [ "$CLEANED_UP" -eq 1 ]; then
    return
  fi
  CLEANED_UP=1
  if [ -n "${BACKEND_PID:-}" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
}

trap cleanup INT TERM EXIT

check_python
check_node

if [ -z "${OPENROUTER_API_KEY:-}" ]; then
  echo "⚠️ OPENROUTER_API_KEY 未设置，涉及 LLM 的功能可能不可用"
fi

(
  cd "$BACKEND_DIR"
  python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
) &
BACKEND_PID=$!

echo "🚀 面经爪已启动: http://localhost:3000"

cd "$FRONTEND_DIR"
npm run dev
