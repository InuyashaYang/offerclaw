#!/bin/bash
# OfferClaw 启动脚本
# 用 screen 保持服务永久运行，exec 退出也不会死

BACKEND_DIR="/home/inuyasha/.openclaw/workspace/offerclaw/backend"
FRONTEND_DIR="/home/inuyasha/.openclaw/workspace/offerclaw/frontend"

# 停止旧 screen 会话
screen -S offerclaw-api -X quit 2>/dev/null
screen -S offerclaw-web -X quit 2>/dev/null
sleep 1

# 后端
screen -dmS offerclaw-api bash -c "
  export OPENROUTER_API_KEY=${OPENROUTER_API_KEY}
  cd $BACKEND_DIR
  python3 -m uvicorn main:app --host 0.0.0.0 --port 8000 2>&1 | tee /tmp/offerclaw-api.log
"

# 前端
screen -dmS offerclaw-web bash -c "
  cd $FRONTEND_DIR
  npm run dev 2>&1 | tee /tmp/offerclaw-web.log
"

echo "🚀 后端和前端已在 screen 后台启动"
echo "   后端日志: tail -f /tmp/offerclaw-api.log"
echo "   前端日志: tail -f /tmp/offerclaw-web.log"
echo "   查看会话: screen -ls"
