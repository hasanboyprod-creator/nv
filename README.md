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

## Doimiy server (keyingi bosqich)

Vaqtinchalik tunnel manzili har safar qayta ishga tushirilganda o'zgaradi. Doimiy ishlashi uchun loyihani VPS'ga joylashtiring, domen va HTTPS ulang, so'ng `.env` faylida `WEBAPP_URL=https://domeningiz` ni yozing. Linux serverda ovozli javoblar uchun `ffmpeg` o'rnatish tavsiya etiladi.
