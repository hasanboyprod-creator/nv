#!/bin/bash
# NVPRO ishga tushirish.
#   ./start.sh          — server + bot + (WEBAPP_URL bo'lmasa) vaqtinchalik HTTPS tunnel (mini app uchun)
#   ./start.sh --local  — faqat lokal (tunnelsiz)
cd "$(dirname "$0")"
PORT=$(grep -E '^PORT=' .env 2>/dev/null | cut -d= -f2); PORT=${PORT:-8080}
if [ "$1" != "--local" ] && ! grep -qE '^WEBAPP_URL=https' .env 2>/dev/null && [ -x bin/cloudflared ]; then
  mkdir -p data
  bin/cloudflared tunnel --url "http://localhost:$PORT" --no-autoupdate > data/tunnel.log 2>&1 &
  TPID=$!
  trap 'kill $TPID 2>/dev/null' EXIT INT TERM
  for i in $(seq 1 60); do
    URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' data/tunnel.log | head -1)
    [ -n "$URL" ] && break; sleep 0.5
  done
  if [ -n "$URL" ]; then export WEBAPP_URL="$URL"; echo "[tunnel] Mini app manzili: $URL"; else echo "[tunnel] Tunnel ochilmadi — mini app o'chiq"; fi
fi
python3 -u server.py
