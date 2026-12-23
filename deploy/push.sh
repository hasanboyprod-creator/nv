#!/usr/bin/env bash
# Mahalliy kompyuterdan VPS'ga yuklash va ishga tushirish:
#   ./deploy/push.sh root@203.0.113.7 [domen]
set -euo pipefail
cd "$(dirname "$0")/.."
TARGET="${1:?Foydalanish: ./deploy/push.sh user@server-ip [domen]}"
DOMAIN="${2:-}"
DIR="/opt/nvpro"
ssh "$TARGET" "mkdir -p $DIR/data"
rsync -az --delete --exclude bin --exclude __pycache__ --exclude 'data/*' --exclude '*.pyc' ./ "$TARGET:$DIR/"
# ma'lumotlar bazasini faqat serverda yo'q bo'lsa yuboramiz (serverdagini ustidan yozmaymiz)
ssh "$TARGET" "test -f $DIR/data/db.json" || { [ -f data/db.json ] && rsync -az data/db.json "$TARGET:$DIR/data/"; }
ssh "$TARGET" "cd $DIR && bash deploy/server-setup.sh $DOMAIN"
echo "Eslatma: bot faqat bitta joyda ishlashi mumkin — mahalliy ./start.sh ni to'xtating."
