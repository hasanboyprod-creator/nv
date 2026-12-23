# NVPRO — filiallar nazorati · hisobotlar · AI agent

Restoran va kafe tarmog'i egasi uchun premium boshqaruv tizimi: web panel, Telegram bot va Telegram mini app, hamda ovozli AI agent.

## Ishga tushirish

```bash
./start.sh            # server + bot + mini app uchun vaqtinchalik HTTPS tunnel
./start.sh --local    # faqat lokal: http://localhost:8080
```

Talablar: Python 3.10+ (tashqi kutubxonalar kerak emas). Barcha sozlamalar `.env` faylida (`.env.example` namuna).

## Tuzilma

| Fayl | Vazifasi |
|---|---|
| `server.py` | Kirish nuqtasi: web server, bot, demo kassa oqimi |
| `nvpro/store.py` | Ma'lumotlar (`data/db.json`), namuna filiallar, 90 kunlik tarix, jonli hodisalar |
| `nvpro/analytics.py` | Hisobotlar, reyting, prognoz, avtomatik AI signallar (keshlangan, ~1 ms) |
| `nvpro/agent.py` | AI agent: ⚡ tezkor mahalliy yadro + ✦ Gemini (stream) |
| `nvpro/voice.py` | Nutq → matn, matn → nutq (Gemini TTS) |
| `nvpro/bot.py` | Telegram bot: hisobotlar, kirim/chiqim, bildirishnomalar, ovozli xabarlar |
| `nvpro/web.py` | REST API, SSE jonli oqim, AI stream, ovoz endpointlari |
| `public/` | Web panel + mini app (bitta SPA): animatsion logo, swipe sahifalar, grafiklar, qo'ng'iroq |

## Imkoniyatlar

- **Har bir filial alohida**: swipe kartalar, tafsilotlar oynasi (Umumiy / Kirim·Chiqim / Tahlil / Amallar), oylik reja va prognoz.
- **Bildirishnomalar**: har bir kirim va chiqim haqida Telegramga darhol xabar keladi: qaysi filial, summa, toifa, manba. Katta chiqimlar alohida ogohlantiriladi. Har kuni soat 21:00 da kunlik hisobot yuboriladi.
- **AI agent**: oddiy savollarga mahalliy tahlil orqali millisekundlarda javob beradi, murakkab tahlilni Gemini bajaradi (birinchi so'z ~1 soniyada keladi).
- **Ovoz**: chatda 🎙 ovozli xabar yuborish mumkin (AI ovoz bilan javob qaytaradi). 📞 tugmasi bilan AI agentga jonli ovozli qo'ng'iroq qilinadi. Telegram botga ovozli xabar yuborilsa ham ovozli javob keladi.
- **Kirish**: web panelga PIN kod bilan kiriladi. Mini app Telegram imzosi orqali tekshiriladi. Botdan faqat egasi va u tasdiqlagan xodimlar foydalana oladi.

- **Tillar**: o'zbek, rus va ingliz tillari. Til ilovada (🌐 tugma), botda `/til` buyrug'i orqali tanlanadi. AI agent savol qaysi tilda berilsa, o'sha tilda javob beradi.
- **Kunduzgi va tungi rejim**: ☀️/🌙 tugmasi bosilganda rejim almashadi. Tugmani uzoq bosilsa menyu ochiladi, u yerda "Avto" ni tanlash mumkin (07:00–19:00 kunduzgi). Har bir bo'limning o'z rangi bor va swipe paytida ranglar silliq almashadi.
- **Call-markaz (ElevenLabs)**: 📞 tugmasi ElevenLabs Conversational AI agentiga ulanadi. Suhbat jonli oqimda boradi, agentning gapini bo'lish mumkin va u uch tilda gapiradi. Agent jonli raqamlarni serverdan oladi: `nvpro_live_data` webhook → `/api/agent-tool` (maxfiy kalit bilan). Agent va tool server ishga tushganda avtomatik yaratiladi va yangilanadi. ElevenLabs ishlamasa, qo'ng'iroq Gemini rejimiga o'tadi.

## Vercel'ga joylash

Loyiha Vercel uchun moslashtirilgan. Barcha `/api/*` so'rovlarini bitta Python funksiyasi ([api/index.py](api/index.py)) qabul qiladi, `public/` esa statik fayl sifatida beriladi. Serverless muhitda ishlash uchun quyidagilar o'zgardi:

| Lokal / VPS | Vercel |
|---|---|
| `data/db.json` fayli | **Upstash Redis** (Vercel → Storage). Qo'lda kiritilgan amallar, foydalanuvchilar va bot suhbat holati shu yerda saqlanadi |
| Bot long-polling | **Webhook** `/api/telegram` (maxfiy token bilan tekshiriladi) |
| Kunlik hisobot oqimi | **Vercel Cron** `/api/cron/daily`, har kuni 21:00 (Toshkent) |
| SSE jonli oqim | Har 5 soniyada polling (`/api/events`) |
| Sessiyalar xotirada | HMAC imzoli tokenlar |

Namuna tarix (90 kun) har bir filial va kun uchun deterministik generatsiya qilinadi, shuning uchun hamma nusxalarda bir xil chiqadi va saqlanmaydi. Bugungi kassa amallari vaqti kelganda "jonli" paydo bo'ladi.

**Deploy** (Node yoki Vercel CLI shart emas):

1. Tokenni https://vercel.com/account/tokens sahifasida oling.
2. `VERCEL_TOKEN=... python3 deploy/vercel_deploy.py` buyrug'ini bajaring. Skript loyihani yaratadi, `.env` dagi kalitlarni Vercel env'ga yuklaydi, fayllarni yuboradi va production deploy qiladi. Bot webhook'i va call-markaz shu bilan birga avtomatik sozlanadi.
3. Vercel panelida loyihani oching: **Storage → Upstash (Redis) → Create & Connect**. So'ng skriptni yana bir marta ishga tushiring.

Muhim:
- `OWNER_ID` (egasining Telegram ID'si) avtomatik yuklanadi, shuning uchun boshqa birov egalikni egallab ololmaydi.
- Vercel ishga tushgach, lokal `./start.sh` faqat web panel sifatida ishlaydi va botga tegmaydi. Botni qayta lokalga qaytarish uchun `BOT_FORCE_POLL=1 ./start.sh` buyrug'ini bajaring.
- Qayta sozlash kerak bo'lsa: `https://<domen>/api/setup?pin=<ADMIN_PIN>`.
- Vercel'da `ffmpeg` yo'q, shuning uchun botning ovozli javoblari "voice" emas, audio fayl sifatida yuboriladi.

## Doimiy server

Docker va Caddy bilan avtomatik HTTPS:

```bash
# mahalliy kompyuterdan bitta buyruq bilan (rsync + ssh):
./deploy/push.sh root@SERVER_IP            # domen bo'lmasa: SERVER-IP.sslip.io beriladi
./deploy/push.sh root@SERVER_IP nvpro.uz   # o'z domeningiz bilan (A yozuvi server IP manziliga qaragan bo'lishi kerak)
```

Server ichida qo'lda ishga tushirish ham mumkin: `bash deploy/server-setup.sh [domen]`. `WEBAPP_URL` avtomatik o'rnatiladi, botning menyu tugmasi va call-markaz tool manzili ham o'zi yangilanadi. Bot faqat bitta joyda ishlay oladi, shuning uchun serverga joylagach mahalliy `./start.sh` ni to'xtating.
