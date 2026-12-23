#!/usr/bin/env bash
# VPS ichida ishga tushiriladi (Ubuntu 22.04/24.04). Docker o'rnatadi va NVPRO'ni HTTPS bilan ko'taradi.
#   bash deploy/server-setup.sh [domen]
# Domen berilmasa — server IP manzilidan bepul sslip.io domeni olinadi.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v docker >/dev/null 2>&1; then
  echo "→ Docker o'rnatilmoqda…"
  curl -fsSL https://get.docker.com | sh
fi

DOMAIN="${1:-${DOMAIN:-}}"
if [ -z "$DOMAIN" ]; then
  IP="$(curl -fsS https://api.ipify.org)"
  DOMAIN="${IP//./-}.sslip.io"
fi
echo "DOMAIN=$DOMAIN" > deploy/.domain
[ -f .env ] || { echo "✗ .env fayli yo'q (.env.example dan nusxa oling va to'ldiring)"; exit 1; }
mkdir -p data

# Firewall (ufw bo'lsa)
if command -v ufw >/dev/null 2>&1; then ufw allow 22/tcp >/dev/null; ufw allow 80/tcp >/dev/null; ufw allow 443 >/dev/null; fi

DOMAIN="$DOMAIN" docker compose up -d --build
echo
echo "✓ NVPRO ishga tushdi:  https://$DOMAIN"
echo "  Loglar:   docker compose logs -f app"
echo "  Yangilash: git pull / rsync, so'ng shu skriptni qayta ishga tushiring"
