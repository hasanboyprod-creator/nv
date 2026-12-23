"""NVPRO Telegram bot — long polling, tashqi kutubxonasiz, 3 tilda (uz / ru / en).

Imkoniyatlar:
  • /start — ro'yxatdan o'tish (birinchi foydalanuvchi = egasi, qolganlar egasi tasdiqlashi orqali)
  • 📊 Umumiy hisobot, 🏪 Filiallar (har biri alohida hisobot, davr tanlash)
  • ➕ Kirim / ➖ Chiqim kiritish (filial → toifa → summa)
  • 🤖 AI agent — matn va 🎙 ovozli xabarlar (ovozli javob bilan), 📞 mini app orqali qo'ng'iroq
  • 🔔 Har bir kirim/chiqim haqida qaysi filialdanligi bilan darhol bildirishnoma
  • ⏰ Kunlik hisobot, ⚠️ katta chiqim ogohlantirishlari, 🌐 /til — tilni almashtirish
"""
import json
import re
import threading
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import escape as esc

from . import analytics as A
from . import agent, voice
import hashlib
import hmac

from .config import BOT_TOKEN, ACCESS_CODE, OWNER_ID, DAILY_REPORT_HOUR, SSL_CTX, SESSION_SECRET, SERVERLESS, env, webapp_https
from .i18n import tr, cat, period, norm_lang, LANGS, LANG_NAMES
from .store import store, bus, now, INCOME_CATS, EXPENSE_CATS, CAT_ICONS

API = f"https://api.telegram.org/bot{BOT_TOKEN}/"
pool = ThreadPoolExecutor(max_workers=16)
state: dict[int, dict] = {}  # chat_id -> suhbat bosqichi
BOT_USERNAME = env("BOT_USERNAME")
WEBHOOK_SECRET = hmac.new(SESSION_SECRET.encode(), b"tg-webhook", hashlib.sha256).hexdigest()[:48]


def bot_username() -> str:
    global BOT_USERNAME
    if not BOT_USERNAME and BOT_TOKEN:
        BOT_USERNAME = (api("getMe") or {}).get("username", "")
    return BOT_USERNAME

# ---------------------------------------------------------------- bot matnlari
B = {
    "btn_report": {"uz": "📊 Umumiy hisobot", "ru": "📊 Общий отчёт", "en": "📊 Overview"},
    "btn_branches": {"uz": "🏪 Filiallar", "ru": "🏪 Филиалы", "en": "🏪 Branches"},
    "btn_in": {"uz": "➕ Kirim", "ru": "➕ Приход", "en": "➕ Income"},
    "btn_out": {"uz": "➖ Chiqim", "ru": "➖ Расход", "en": "➖ Expense"},
    "btn_ai": {"uz": "🤖 AI agent", "ru": "🤖 AI агент", "en": "🤖 AI agent"},
    "btn_top": {"uz": "🏆 Reyting", "ru": "🏆 Рейтинг", "en": "🏆 Ranking"},
    "btn_settings": {"uz": "⚙️ Sozlamalar", "ru": "⚙️ Настройки", "en": "⚙️ Settings"},
    "btn_app": {"uz": "📱 NVPRO ilova", "ru": "📱 Приложение", "en": "📱 NVPRO app"},
    "btn_call": {"uz": "📞 AI'ga qo'ng'iroq", "ru": "📞 Позвонить AI", "en": "📞 Call AI"},
    "placeholder": {"uz": "AI agentga savol yozing yoki 🎙 gapiring…", "ru": "Спросите AI или отправьте 🎙 голосовое…", "en": "Ask the AI or send a 🎙 voice note…"},
    "closed": {"uz": "🔐 <b>NVPRO</b> — yopiq biznes tizimi.\n\nSo'rovingiz egasiga yuborildi. Tasdiqlangach sizga xabar keladi.",
               "ru": "🔐 <b>NVPRO</b> — закрытая бизнес-система.\n\nЗапрос отправлен владельцу. После одобрения вы получите сообщение.",
               "en": "🔐 <b>NVPRO</b> is a private business system.\n\nYour request was sent to the owner. You'll be notified once approved."},
    "pending": {"uz": "⏳ So'rovingiz egasi tomonidan ko'rib chiqilmoqda.", "ru": "⏳ Ваш запрос рассматривается владельцем.", "en": "⏳ Your request is being reviewed by the owner."},
    "press_start": {"uz": "Boshlash uchun /start bosing.", "ru": "Нажмите /start, чтобы начать.", "en": "Press /start to begin."},
    "welcome": {"uz": "✦ <b>NVPRO</b> — filiallar nazorati va AI tahlil\n\nXush kelibsiz, <b>{n}</b>! Siz — {r}.\n\nBugun: kirim <b>{i}</b> · foyda <b>{p}</b>\n\n🔔 Har bir filialdagi har bir kirim va chiqim haqida shu yerga xabar keladi.\n🤖 Savolni matn yoki 🎙 ovozli xabar bilan yuboring — AI darhol javob beradi.\n🌐 Til: /til",
                "ru": "✦ <b>NVPRO</b> — контроль филиалов и AI-аналитика\n\nДобро пожаловать, <b>{n}</b>! Вы — {r}.\n\nСегодня: выручка <b>{i}</b> · прибыль <b>{p}</b>\n\n🔔 Сюда приходят уведомления о каждом приходе и расходе в каждом филиале.\n🤖 Пишите вопрос текстом или 🎙 голосом — AI ответит мгновенно.\n🌐 Язык: /til",
                "en": "✦ <b>NVPRO</b> — branch control & AI analytics\n\nWelcome, <b>{n}</b>! You are the {r}.\n\nToday: income <b>{i}</b> · profit <b>{p}</b>\n\n🔔 You'll be notified here about every income and expense in every branch.\n🤖 Ask by text or 🎙 voice note — the AI answers instantly.\n🌐 Language: /til"},
    "role_owner": {"uz": "👑 egasi", "ru": "👑 владелец", "en": "👑 owner"},
    "role_admin": {"uz": "🛡 administrator", "ru": "🛡 администратор", "en": "🛡 administrator"},
    "no_app": {"uz": "\n\n<i>📱 Mini app HTTPS manzil sozlangach ochiladi.</i>", "ru": "\n\n<i>📱 Мини-приложение откроется после настройки HTTPS-адреса.</i>", "en": "\n\n<i>📱 The mini app opens once an HTTPS address is configured.</i>"},
    "pick_branch": {"uz": "🏪 <b>Filialni tanlang</b> — har biri bo'yicha alohida hisobot:", "ru": "🏪 <b>Выберите филиал</b> — отдельный отчёт по каждому:", "en": "🏪 <b>Choose a branch</b> — a separate report for each:"},
    "in_which": {"uz": "🟢 <b>Kirim</b> — qaysi filial?", "ru": "🟢 <b>Приход</b> — какой филиал?", "en": "🟢 <b>Income</b> — which branch?"},
    "out_which": {"uz": "🔴 <b>Chiqim</b> — qaysi filial?", "ru": "🔴 <b>Расход</b> — какой филиал?", "en": "🔴 <b>Expense</b> — which branch?"},
    "w_in": {"uz": "🟢 Kirim", "ru": "🟢 Приход", "en": "🟢 Income"},
    "w_out": {"uz": "🔴 Chiqim", "ru": "🔴 Расход", "en": "🔴 Expense"},
    "pick_cat": {"uz": "Toifani tanlang:", "ru": "Выберите категорию:", "en": "Choose a category:"},
    "enter_amount": {"uz": "💵 Summani yozing (izoh ixtiyoriy):\n<code>350000 Go'sht xaridi</code>  yoki  <code>1.2mln</code>",
                     "ru": "💵 Введите сумму (комментарий необязателен):\n<code>350000 Закупка мяса</code>  или  <code>1.2mln</code>",
                     "en": "💵 Enter the amount (note optional):\n<code>350000 Meat purchase</code>  or  <code>1.2mln</code>"},
    "bad_amount": {"uz": "Summani raqam bilan yozing, masalan: <code>250000</code> yoki <code>1.5mln</code>", "ru": "Введите сумму числом, например: <code>250000</code> или <code>1.5mln</code>", "en": "Enter the amount as a number, e.g. <code>250000</code> or <code>1.5mln</code>"},
    "saved": {"uz": "✅ Saqlandi", "ru": "✅ Сохранено", "en": "✅ Saved"},
    "ai_help": {"uz": "🤖 <b>NVPRO AI agent</b>\n\nSavolingizni yozing. Masalan:\n• <i>Bugungi umumiy hisobot</i>\n• <i>Chilonzor bu hafta qancha foyda qildi?</i>\n• <i>Sergeli nega pasaymoqda, nima qilish kerak?</i>\n• <i>Pizza filiallarini solishtir</i>\n\n🎙 <b>Ovozli xabar</b> yuboring — AI eshitadi va ovoz bilan javob beradi.\n📞 <b>Qo'ng'iroq</b> — mini ilovada jonli suhbat.",
                "ru": "🤖 <b>NVPRO AI агент</b>\n\nНапишите вопрос. Например:\n• <i>Общий отчёт за сегодня</i>\n• <i>Сколько прибыли у Чиланзара за неделю?</i>\n• <i>Почему падает Сергели и что делать?</i>\n• <i>Сравни пиццерии</i>\n\n🎙 Отправьте <b>голосовое</b> — AI услышит и ответит голосом.\n📞 <b>Звонок</b> — живой разговор в мини-приложении.",
                "en": "🤖 <b>NVPRO AI agent</b>\n\nType your question. For example:\n• <i>Today's overview</i>\n• <i>How much profit did Chilonzor make this week?</i>\n• <i>Why is Sergeli declining and what should I do?</i>\n• <i>Compare the pizza branches</i>\n\n🎙 Send a <b>voice note</b> — the AI listens and replies by voice.\n📞 <b>Call</b> — live conversation in the mini app."},
    "call_text": {"uz": "📞 <b>NVPRO AI bilan jonli ovozli suhbat</b>\nTugmani bosing — AI sizni eshitadi va ovoz bilan javob beradi.", "ru": "📞 <b>Живой голосовой разговор с NVPRO AI</b>\nНажмите кнопку — AI слушает и отвечает голосом.", "en": "📞 <b>Live voice conversation with NVPRO AI</b>\nTap the button — the AI listens and replies by voice."},
    "call_btn": {"uz": "📞 Qo'ng'iroq qilish", "ru": "📞 Позвонить", "en": "📞 Start call"},
    "need_https": {"uz": "Buning uchun mini app (HTTPS) kerak. Hozircha 🎙 ovozli xabar yuboring.", "ru": "Для этого нужно мини-приложение (HTTPS). Пока отправьте 🎙 голосовое.", "en": "This needs the mini app (HTTPS). Meanwhile, send a 🎙 voice note."},
    "open": {"uz": "Ochish", "ru": "Открыть", "en": "Open"},
    "cmds": {"uz": "Buyruqlar: /hisobot /filiallar /kirim /chiqim /reyting /ai /call /til /sozlamalar", "ru": "Команды: /hisobot /filiallar /kirim /chiqim /reyting /ai /call /til /sozlamalar", "en": "Commands: /hisobot /filiallar /kirim /chiqim /reyting /ai /call /til /sozlamalar"},
    "lang_pick": {"uz": "🌐 Tilni tanlang:", "ru": "🌐 Выберите язык:", "en": "🌐 Choose a language:"},
    "lang_ok": {"uz": "✅ Til: O'zbekcha", "ru": "✅ Язык: Русский", "en": "✅ Language: English"},
    "thinking": {"uz": "✦ <i>AI tahlil qilmoqda…</i>", "ru": "✦ <i>AI анализирует…</i>", "en": "✦ <i>AI is analysing…</i>"},
    "fast": {"uz": "⚡ tezkor tahlil", "ru": "⚡ быстрый анализ", "en": "⚡ instant analysis"},
    "voice_bad": {"uz": "🎙 Ovozni tushuna olmadim. Iltimos, aniqroq qilib qayta yuboring.", "ru": "🎙 Не удалось распознать голос. Пожалуйста, отправьте ещё раз.", "en": "🎙 I couldn't understand that. Please send it again, a bit clearer."},
    "last_btn": {"uz": "🧾 So'nggi amallar", "ru": "🧾 Последние операции", "en": "🧾 Latest"},
    "ai_btn": {"uz": "🤖 AI tahlil", "ru": "🤖 AI анализ", "en": "🤖 AI analysis"},
    "open_app": {"uz": "📱 Ilovada ochish", "ru": "📱 Открыть в приложении", "en": "📱 Open in app"},
    "back_br": {"uz": "‹ Filiallar", "ru": "‹ Филиалы", "en": "‹ Branches"},
    "by_branch": {"uz": "🏪 Filiallar bo'yicha", "ru": "🏪 По филиалам", "en": "🏪 By branch"},
    "br_report": {"uz": "Filial hisoboti", "ru": "Отчёт филиала", "en": "Branch report"},
    "pp_today": {"uz": "Bugun", "ru": "Сегодня", "en": "Today"}, "pp_yesterday": {"uz": "Kecha", "ru": "Вчера", "en": "Yesterday"},
    "pp_7d": {"uz": "7 kun", "ru": "7 дней", "en": "7 days"}, "pp_30d": {"uz": "30 kun", "ru": "30 дней", "en": "30 days"},
    "pp_month": {"uz": "Shu oy", "ru": "Месяц", "en": "Month"},
    "by_branches": {"uz": "Filiallar kesimida:", "ru": "По филиалам:", "en": "By branch:"},
    "signals": {"uz": "⚡ AI signallari:", "ru": "⚡ Сигналы AI:", "en": "⚡ AI signals:"},
    "profit_w": {"uz": "foyda", "ru": "прибыль", "en": "profit"},
    "l_income": {"uz": "🟢 Kirim", "ru": "🟢 Выручка", "en": "🟢 Income"},
    "l_expense": {"uz": "🔴 Chiqim", "ru": "🔴 Расходы", "en": "🔴 Expenses"},
    "l_profit": {"uz": "💰 Foyda", "ru": "💰 Прибыль", "en": "💰 Profit"},
    "l_count": {"uz": "🧾 Amallar", "ru": "🧾 Операций", "en": "🧾 Transactions"},
    "margin": {"uz": "marja", "ru": "маржа", "en": "margin"},
    "staff": {"uz": "xodim", "ru": "сотр.", "en": "staff"},
    "st_growth": {"uz": "🟢 O'sishda", "ru": "🟢 Рост", "en": "🟢 Growing"},
    "st_stable": {"uz": "🔵 Barqaror", "ru": "🔵 Стабильно", "en": "🔵 Stable"},
    "st_risk": {"uz": "🔴 E'tibor talab", "ru": "🔴 Требует внимания", "en": "🔴 Needs attention"},
    "target": {"uz": "🎯 Oylik reja", "ru": "🎯 План месяца", "en": "🎯 Monthly target"},
    "forecast": {"uz": "prognoz", "ru": "прогноз", "en": "forecast"},
    "src_in": {"uz": "Kirim manbalari:", "ru": "Источники выручки:", "en": "Income sources:"},
    "src_out": {"uz": "Asosiy chiqimlar:", "ru": "Основные расходы:", "en": "Main expenses:"},
    "last_head": {"uz": "so'nggi amallar", "ru": "последние операции", "en": "latest transactions"},
    "n_in": {"uz": "KIRIM", "ru": "ПРИХОД", "en": "INCOME"}, "n_out": {"uz": "CHIQIM", "ru": "РАСХОД", "en": "EXPENSE"},
    "big_out": {"uz": "⚠️ <b>KATTA CHIQIM!</b>", "ru": "⚠️ <b>КРУПНЫЙ РАСХОД!</b>", "en": "⚠️ <b>LARGE EXPENSE!</b>"},
    "br_today": {"uz": "Filial bugun: kirim {i} · chiqim {e} · foyda {p}", "ru": "Филиал сегодня: выручка {i} · расходы {e} · прибыль {p}", "en": "Branch today: income {i} · expenses {e} · profit {p}"},
    "src_web": {"uz": "🖥 Web panel", "ru": "🖥 Веб-панель", "en": "🖥 Web panel"}, "src_miniapp": {"uz": "📱 Mini app", "ru": "📱 Мини-приложение", "en": "📱 Mini app"},
    "src_bot": {"uz": "🤖 Telegram bot", "ru": "🤖 Telegram бот", "en": "🤖 Telegram bot"}, "src_kassa": {"uz": "🧾 Kassa", "ru": "🧾 Касса", "en": "🧾 POS"},
    "daily": {"uz": "🌙 <b>Kunlik yakuniy hisobot</b>", "ru": "🌙 <b>Итоговый отчёт дня</b>", "en": "🌙 <b>Daily closing report</b>"},
    "set_head": {"uz": "⚙️ <b>Sozlamalar</b>", "ru": "⚙️ <b>Настройки</b>", "en": "⚙️ <b>Settings</b>"},
    "set_notify": {"uz": "Bildirishnomalar", "ru": "Уведомления", "en": "Notifications"},
    "set_daily": {"uz": "Kunlik hisobot", "ru": "Ежедневный отчёт", "en": "Daily report"},
    "set_voice": {"uz": "Ovozli xabarga ovozli javob", "ru": "Голосовой ответ на голосовое", "en": "Voice reply to voice notes"},
    "set_lang": {"uz": "Til", "ru": "Язык", "en": "Language"},
    "set_role": {"uz": "Rol", "ru": "Роль", "en": "Role"},
    "on": {"uz": "✅ yoqilgan", "ru": "✅ вкл.", "en": "✅ on"}, "off": {"uz": "❌ o'chiq", "ru": "❌ выкл.", "en": "❌ off"},
    "nt_all": {"uz": "🔔 Barcha amallar", "ru": "🔔 Все операции", "en": "🔔 All transactions"},
    "nt_manual": {"uz": "🔕 Faqat qo'lda + katta", "ru": "🔕 Только ручные + крупные", "en": "🔕 Manual + large only"},
    "nt_off": {"uz": "🚫 O'chirish", "ru": "🚫 Выключить", "en": "🚫 Turn off"},
    "b_daily": {"uz": "⏰ Kunlik hisobot", "ru": "⏰ Ежедневный отчёт", "en": "⏰ Daily report"},
    "b_voice": {"uz": "🔊 Ovozli javoblar", "ru": "🔊 Голосовые ответы", "en": "🔊 Voice replies"},
    "b_lang": {"uz": "🌐 Til / Язык / Language", "ru": "🌐 Til / Язык / Language", "en": "🌐 Til / Язык / Language"},
    "b_invite": {"uz": "👥 Xodim taklif havolasi", "ru": "👥 Ссылка-приглашение", "en": "👥 Staff invite link"},
    "invite": {"uz": "👥 Xodimga ushbu havolani yuboring — u avtomatik administrator bo'ladi:\n{u}\n\n<i>Havolani faqat ishonchli odamlarga bering.</i>",
               "ru": "👥 Отправьте сотруднику эту ссылку — он станет администратором:\n{u}\n\n<i>Давайте ссылку только доверенным людям.</i>",
               "en": "👥 Send this link to a staff member — they become an administrator:\n{u}\n\n<i>Share it only with people you trust.</i>"},
    "req": {"uz": "🔔 <b>Kirish so'rovi</b>\n{n} (@{u}, id {i}) botdan foydalanmoqchi.", "ru": "🔔 <b>Запрос доступа</b>\n{n} (@{u}, id {i}) хочет пользоваться ботом.", "en": "🔔 <b>Access request</b>\n{n} (@{u}, id {i}) wants to use the bot."},
    "approve": {"uz": "✅ Ruxsat berish", "ru": "✅ Разрешить", "en": "✅ Approve"}, "deny": {"uz": "⛔ Rad etish", "ru": "⛔ Отклонить", "en": "⛔ Deny"},
    "approved": {"uz": "✅ {n} administrator sifatida qo'shildi.", "ru": "✅ {n} добавлен как администратор.", "en": "✅ {n} was added as an administrator."},
    "denied": {"uz": "⛔ {n} rad etildi.", "ru": "⛔ {n} отклонён.", "en": "⛔ {n} was denied."},
    "you_ok": {"uz": "✅ Kirishga ruxsat berildi! /start bosing.", "ru": "✅ Доступ разрешён! Нажмите /start.", "en": "✅ Access granted! Press /start."},
    "joined": {"uz": "👤 Yangi xodim kirish kodi orqali qo'shildi: <b>{n}</b> (@{u})", "ru": "👤 Новый сотрудник присоединился по коду: <b>{n}</b> (@{u})", "en": "👤 New staff member joined via invite: <b>{n}</b> (@{u})"},
    "none": {"uz": "Amallar yo'q", "ru": "Операций нет", "en": "No transactions"},
}
CMD_DESC = {
    "start": {"uz": "Boshlash / asosiy menyu", "ru": "Начать / главное меню", "en": "Start / main menu"},
    "hisobot": {"uz": "Umumiy hisobot", "ru": "Общий отчёт", "en": "Overview report"},
    "filiallar": {"uz": "Filiallar bo'yicha hisobotlar", "ru": "Отчёты по филиалам", "en": "Branch reports"},
    "kirim": {"uz": "Kirim qo'shish", "ru": "Добавить приход", "en": "Add income"},
    "chiqim": {"uz": "Chiqim qo'shish", "ru": "Добавить расход", "en": "Add expense"},
    "reyting": {"uz": "Filiallar reytingi", "ru": "Рейтинг филиалов", "en": "Branch ranking"},
    "ai": {"uz": "AI agent", "ru": "AI агент", "en": "AI agent"},
    "call": {"uz": "AI agentga qo'ng'iroq", "ru": "Позвонить AI агенту", "en": "Call the AI agent"},
    "app": {"uz": "Mini ilovani ochish", "ru": "Открыть мини-приложение", "en": "Open the mini app"},
    "til": {"uz": "Tilni o'zgartirish", "ru": "Сменить язык", "en": "Change language"},
    "sozlamalar": {"uz": "Sozlamalar", "ru": "Настройки", "en": "Settings"},
}


def t(L: str, key: str, **kw) -> str:
    d = B[key]
    s = d.get(L) or d["uz"]
    return s.format(**kw) if kw else s


def btn_set(key: str) -> set:
    return set(B[key].values())


def ulang(uid) -> str:
    u = store.user(uid) or {}
    return u.get("lang") or "uz"


def m(v, L, short=True):
    return A.fmt_money(v, short, L)


# ---------------------------------------------------------------- Telegram API
def api(method: str, **params):
    data = json.dumps({k: v for k, v in params.items() if v is not None}).encode()
    req = urllib.request.Request(API + method, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40, context=SSL_CTX) as r:
            return json.loads(r.read().decode()).get("result")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "ignore")
        if "message is not modified" not in body:
            print(f"[bot] {method} xato {e.code}: {body[:200]}")
        return None
    except Exception as e:
        print(f"[bot] {method} tarmoq xatosi: {e}")
        return None


def upload(method: str, chat_id, field: str, filename: str, data: bytes, mime: str, **params):
    """Fayl yuborish (multipart/form-data)."""
    import uuid as _u
    bnd = "----nvpro" + _u.uuid4().hex
    parts = []
    for k, v in {"chat_id": chat_id, **params}.items():
        if v is None:
            continue
        parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{field}"; filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{bnd}--\r\n".encode())
    req = urllib.request.Request(API + method, data=b"".join(parts), headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=SSL_CTX) as r:
            return json.loads(r.read().decode()).get("result")
    except urllib.error.HTTPError as e:
        print(f"[bot] {method} xato {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}")
    except Exception as e:
        print(f"[bot] {method} tarmoq xatosi: {e}")
    return None


def download_file(file_id: str) -> bytes:
    f = api("getFile", file_id=file_id) or {}
    if not f.get("file_path"):
        return b""
    url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{f['file_path']}"
    with urllib.request.urlopen(url, timeout=60, context=SSL_CTX) as r:
        return r.read()


def send(chat_id, text, kb=None, **kw):
    return api("sendMessage", chat_id=chat_id, text=text, parse_mode="HTML", reply_markup=kb,
               link_preview_options={"is_disabled": True}, **kw)


def edit(chat_id, msg_id, text, kb=None):
    return api("editMessageText", chat_id=chat_id, message_id=msg_id, text=text, parse_mode="HTML",
               reply_markup=kb, link_preview_options={"is_disabled": True})


def wav_to_voice(wav: bytes):
    """WAV → Telegram ovozli xabari (ffmpeg → ogg/opus, macOS afconvert → m4a)."""
    import os
    import shutil
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "a.wav")
        open(src, "wb").write(wav)
        try:
            if shutil.which("ffmpeg"):
                dst = os.path.join(d, "a.ogg")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-c:a", "libopus", "-b:a", "32k", dst], check=True, timeout=60)
                return open(dst, "rb").read(), "voice.ogg", "audio/ogg"
            if shutil.which("afconvert"):
                dst = os.path.join(d, "a.m4a")
                subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "48000", src, dst], check=True, timeout=60)
                return open(dst, "rb").read(), "voice.m4a", "audio/mp4"
        except Exception as e:
            print(f"[bot] audio konvertatsiya xatosi: {e}")
    return None


# ---------------------------------------------------------------- klaviaturalar
def main_kb(L):
    rows = [[{"text": t(L, "btn_report")}, {"text": t(L, "btn_branches")}],
            [{"text": t(L, "btn_in")}, {"text": t(L, "btn_out")}],
            [{"text": t(L, "btn_ai")}, {"text": t(L, "btn_top")}, {"text": t(L, "btn_settings")}]]
    url = webapp_https()
    if url:
        rows.insert(0, [{"text": t(L, "btn_app"), "web_app": {"url": f"{url}/?tg=1&lang={L}"}},
                        {"text": t(L, "btn_call"), "web_app": {"url": f"{url}/?tg=1&lang={L}#call"}}])
    return {"keyboard": rows, "resize_keyboard": True, "is_persistent": True, "input_field_placeholder": t(L, "placeholder")}


def branches_kb(prefix: str, cols: int = 2):
    btns = [{"text": f"{b['emoji']} {b['short']}", "callback_data": f"{prefix}:{b['id']}"} for b in store.branches()]
    return {"inline_keyboard": [btns[i:i + cols] for i in range(0, len(btns), cols)]}


def branch_kb(bid: str, p: str, L: str):
    per = ["today", "7d", "30d", "month"]
    row = [{"text": ("• " if x == p else "") + t(L, "pp_" + x), "callback_data": f"br:{bid}:{x}"} for x in per]
    kb = [row,
          [{"text": t(L, "last_btn"), "callback_data": f"last:{bid}"}, {"text": t(L, "ai_btn"), "callback_data": f"aib:{bid}"}],
          [{"text": t(L, "btn_in"), "callback_data": f"addb:in:{bid}"}, {"text": t(L, "btn_out"), "callback_data": f"addb:out:{bid}"}]]
    url = webapp_https()
    if url:
        kb.append([{"text": t(L, "open_app"), "web_app": {"url": f"{url}/?tg=1&lang={L}#branch={bid}"}}])
    kb.append([{"text": t(L, "back_br"), "callback_data": "brlist"}])
    return {"inline_keyboard": kb}


def overall_kb(p: str, L: str):
    per = ["today", "yesterday", "7d", "30d"]
    return {"inline_keyboard": [[{"text": ("• " if x == p else "") + t(L, "pp_" + x), "callback_data": f"all:{x}"} for x in per],
                                [{"text": t(L, "by_branch"), "callback_data": "brlist"}]]}


# ---------------------------------------------------------------- matnlar
def bar(pct_: float, n: int = 10) -> str:
    f = max(0, min(n, round(pct_ / 100 * n)))
    return "▰" * f + "▱" * (n - f)


def overall_text(p: str, L: str) -> str:
    s = A.summary(p)
    lines = [f"📊 <b>NVPRO — {esc(period(p, L))}</b>  ·  {now().strftime('%d.%m.%Y %H:%M')}", "",
             f"{t(L, 'l_income')}: <b>{m(s['income'], L)}</b>  {A.fmt_delta(s['delta']['income'])}",
             f"{t(L, 'l_expense')}: <b>{m(s['expense'], L)}</b>  {A.fmt_delta(s['delta']['expense'])}",
             f"{t(L, 'l_profit')}: <b>{m(s['profit'], L)}</b>  · {t(L, 'margin')} {s['margin']}%",
             "", f"<b>{t(L, 'by_branches')}</b>"]
    for r in A.ranking(p):
        st = "🔻" if r["profit"] < 0 else "▫️"
        lines.append(f"{st} {r['emoji']} {esc(store.branch(r['id'])['short'])} — <b>{m(r['income'], L)}</b> / {t(L, 'profit_w')} {m(r['profit'], L)}")
    ins = [i for i in A.insights(L) if i["level"] in ("bad", "warn")][:2]
    if ins:
        lines += ["", f"<b>{t(L, 'signals')}</b>"] + [f"{i['icon']} {esc(i['title'])}" for i in ins]
    return "\n".join(lines)


def branch_text(bid: str, p: str, L: str) -> str:
    b = store.branch(bid)
    ids = {bid}
    s = A.summary(p, ids)
    tp = A.target_progress(bid)
    status = t(L, "st_" + A.branch_status(bid))
    lines = [f"{b['emoji']} <b>{esc(b['name'])}</b>", f"📍 {esc(b['address'])}",
             f"👤 {esc(b['manager'])} · 👥 {b['staff']} {t(L, 'staff')} · ⭐ {b['rating']} · {status}", "",
             f"<b>{esc(period(p, L))}:</b>",
             f"{t(L, 'l_income')}: <b>{m(s['income'], L)}</b>  {A.fmt_delta(s['delta']['income'])}",
             f"{t(L, 'l_expense')}: <b>{m(s['expense'], L)}</b>  {A.fmt_delta(s['delta']['expense'])}",
             f"{t(L, 'l_profit')}: <b>{m(s['profit'], L)}</b>  · {t(L, 'margin')} {s['margin']}%",
             f"{t(L, 'l_count')}: {s['count']}", "",
             f"{t(L, 'target')}: {bar(tp['pct'])} {tp['pct']}%",
             f"     {t(L, 'forecast')}: {tp['forecast_pct']}% ({m(tp['forecast'], L)})"]
    ci, co = A.categories(p, ids, "in")[:3], A.categories(p, ids, "out")[:3]
    if ci:
        lines += ["", f"<b>{t(L, 'src_in')}</b>"] + [f"{c['icon']} {esc(cat(c['name'], L))} — {m(c['amount'], L)} ({c['share']}%)" for c in ci]
    if co:
        lines += ["", f"<b>{t(L, 'src_out')}</b>"] + [f"{c['icon']} {esc(cat(c['name'], L))} — {m(c['amount'], L)} ({c['share']}%)" for c in co]
    ins = [i for i in A.insights(L) if i.get("branch_id") == bid][:2]
    if ins:
        lines += ["", f"<b>{t(L, 'signals')}</b>"] + [f"{i['icon']} {esc(i['text'])}" for i in ins]
    return "\n".join(lines)


def last_text(bid: str, L: str) -> str:
    b = store.branch(bid)
    lines = [f"🧾 <b>{esc(b['name'])} — {t(L, 'last_head')}</b>", ""]
    for x in A.recent(12, {bid}):
        sign = "🟢 +" if x["type"] == "in" else "🔴 −"
        lines.append(f"{sign}<b>{m(x['amount'], L, False)}</b> · {CAT_ICONS.get(x['category'], '•')} {esc(cat(x['category'], L))}\n"
                     f"      <i>{x['ts'][8:10]}.{x['ts'][5:7]} {x['ts'][11:16]} · {esc(x['note'] or '')}</i>")
    return "\n".join(lines) if len(lines) > 2 else t(L, "none")


def tx_notify_text(x: dict, L: str) -> str:
    b = store.branch(x["branch_id"])
    day = A.summary("today", {b["id"]})
    src = t(L, "src_" + x["source"]) if ("src_" + x["source"]) in B else x["source"]
    head = f"🟢 <b>{t(L, 'n_in')}</b>" if x["type"] == "in" else f"🔴 <b>{t(L, 'n_out')}</b>"
    sign = "+" if x["type"] == "in" else "−"
    who = f" · {esc(x['by'])}" if x.get("by") and x["source"] != "kassa" else ""
    note = f" — {esc(x['note'])}" if x.get("note") else ""
    return (f"{head}  ·  {b['emoji']} <b>{esc(b['name'])}</b>\n━━━━━━━━━━━━━━━━\n"
            f"💵 <b>{sign}{m(x['amount'], L, False)}</b>\n"
            f"{CAT_ICONS.get(x['category'], '•')} {esc(cat(x['category'], L))}{note}\n"
            f"🕒 {x['ts'][11:16]}  ·  {src}{who}\n━━━━━━━━━━━━━━━━\n"
            f"<i>{t(L, 'br_today', i=m(day['income'], L), e=m(day['expense'], L), p=m(day['profit'], L))}</i>")


def parse_amount(text: str) -> tuple[int, str]:
    mm = re.match(r"^\s*(\d[\d\s]*(?:[.,]\d+)?)\s*(mlrd|mln|million|m|ming|k|млн|тыс)?(?![\w'])\s*(.*)$", text.replace("\u00a0", " "), re.I | re.S)
    if not mm:
        return 0, ""
    num = float(mm.group(1).replace(" ", "").replace(",", "."))
    mult = {"mlrd": 1e9, "mln": 1e6, "million": 1e6, "m": 1e6, "млн": 1e6, "ming": 1e3, "k": 1e3, "тыс": 1e3}.get((mm.group(2) or "").lower(), 1)
    return int(num * mult), mm.group(3).strip()


# ---------------------------------------------------------------- ruxsatlar
def allowed(uid) -> bool:
    u = store.user(uid)
    return bool(u and u.get("role") in ("owner", "admin"))


def notify_owner(key, kb=None, **kw):
    for u in store.users().values():
        if u.get("role") == "owner":
            send(u.get("chat_id", u["id"]), t(u.get("lang", "uz"), key, **kw), kb)


def handle_start(msg):
    chat = msg["chat"]["id"]
    fr = msg["from"]
    payload = msg.get("text", "").partition(" ")[2].strip()
    name = (fr.get("first_name", "") + " " + fr.get("last_name", "")).strip()
    u = store.user(fr["id"])
    L = (u or {}).get("lang") or norm_lang(fr.get("language_code", "uz") if fr.get("language_code") in ("uz", "ru", "en") else "uz")
    fields = {"name": name, "username": fr.get("username", ""), "chat_id": chat, "lang": L}
    if u and u.get("role") in ("owner", "admin"):
        store.upsert_user(fr["id"], **fields)
    elif (OWNER_ID and str(fr["id"]) == OWNER_ID) or (not OWNER_ID and not store.has_owner()):
        store.upsert_user(fr["id"], role="owner", **fields)
    elif ACCESS_CODE and payload == ACCESS_CODE:
        store.upsert_user(fr["id"], role="admin", **fields)
        notify_owner("joined", n=esc(name), u=esc(fr.get("username", "-")))
    else:
        store.upsert_user(fr["id"], role="pending", **fields)
        send(chat, t(L, "closed"))
        for o in store.users().values():
            if o.get("role") == "owner":
                OL = o.get("lang", "uz")
                send(o.get("chat_id", o["id"]), t(OL, "req", n=esc(name), u=esc(fr.get("username", "-")), i=fr["id"]),
                     {"inline_keyboard": [[{"text": t(OL, "approve"), "callback_data": f"ok:{fr['id']}"},
                                           {"text": t(OL, "deny"), "callback_data": f"no:{fr['id']}"}]]})
        return
    role = store.user(fr["id"])["role"]
    s = A.summary("today")
    send(chat, t(L, "welcome", n=esc(fr.get("first_name", "")), r=t(L, "role_" + role), i=m(s["income"], L), p=m(s["profit"], L))
         + ("" if webapp_https() else t(L, "no_app")), main_kb(L))


# ---------------------------------------------------------------- AI javob
def ai_reply(chat_id: int, question: str, L: str):
    st = state.setdefault(chat_id, {})
    hist = st.setdefault("hist", [])
    api("sendChatAction", chat_id=chat_id, action="typing")
    QL = agent.detect_lang(question, L)
    mode, gen, ms = agent.answer(question, hist, lang=QL)
    if mode == "fast":
        text = next(gen)
        send(chat_id, agent.md_to_tg(text) + f"\n\n<i>⚡ {max(1, round(ms))} ms · {t(L, 'fast')}</i>")
    else:
        msg = send(chat_id, t(L, "thinking"))
        mid = msg and msg.get("message_id")
        t0 = time.time()
        buf, last_edit = "", 0.0
        for chunk in gen:
            buf += chunk
            if mid and time.time() - last_edit > 0.9:
                edit(chat_id, mid, agent.md_to_tg(buf) + " ▍")
                last_edit = time.time()
        text = buf
        final = agent.md_to_tg(buf) + f"\n\n<i>✦ NVPRO AI · {time.time() - t0:.1f} s</i>"
        if mid:
            edit(chat_id, mid, final)
        else:
            send(chat_id, final)
    hist += [{"role": "user", "text": question}, {"role": "model", "text": text}]
    del hist[:-8]


def send_voice_answer(chat_id: int, text: str, L: str):
    speech = voice.speech_text(text, 650, L)
    if not speech:
        return
    api("sendChatAction", chat_id=chat_id, action="record_voice")
    wav = voice.tts(speech, L)
    if not wav:
        return
    conv = wav_to_voice(wav)
    if conv:
        upload("sendVoice", chat_id, "voice", conv[1], conv[0], conv[2], caption="🔊 NVPRO AI")
    else:
        upload("sendAudio", chat_id, "audio", "nvpro-ai.wav", wav, "audio/wav", title="NVPRO AI", performer="NVPRO AI")


def voice_reply(chat_id: int, msg: dict, L: str):
    media = msg.get("voice") or msg.get("audio") or msg.get("video_note")
    api("sendChatAction", chat_id=chat_id, action="typing")
    t0 = time.time()
    try:
        data = download_file(media["file_id"])
    except Exception as e:
        print(f"[bot] voice yuklab olish xatosi: {e}")
        data = b""
    mime = media.get("mime_type") or ("video/mp4" if msg.get("video_note") else "audio/ogg")
    text = voice.transcribe(data, mime) if data else ""
    if not text:
        return send(chat_id, t(L, "voice_bad"))
    st = state.setdefault(chat_id, {})
    hist = st.setdefault("hist", [])
    QL = agent.detect_lang(text, L)
    mode, gen, ms = agent.answer(text, hist, lang=QL)
    ans = "".join(gen)
    badge = t(L, "fast") if mode == "fast" else "✦ NVPRO AI"
    send(chat_id, f"🎙 <i>«{esc(text)}»</i>\n\n" + agent.md_to_tg(ans) + f"\n\n<i>{badge} · {time.time() - t0:.1f} s</i>")
    hist += [{"role": "user", "text": text}, {"role": "model", "text": ans}]
    del hist[:-8]
    if (store.user(msg["from"]["id"]) or {}).get("voice_reply", True):
        send_voice_answer(chat_id, ans, QL)


# ---------------------------------------------------------------- xabarlar
def on_message(msg):
    chat = msg["chat"]["id"]
    uid = msg["from"]["id"]
    text = (msg.get("text") or "").strip()
    if text.startswith("/start"):
        return handle_start(msg)
    L = ulang(uid)
    if not allowed(uid):
        send(chat, t(L, "pending") if store.user(uid) else t(norm_lang(msg["from"].get("language_code")), "press_start"))
        return
    if msg.get("voice") or msg.get("audio") or msg.get("video_note"):
        return voice_reply(chat, msg, L)
    st = state.setdefault(chat, {})
    menu = set().union(*[btn_set(k) for k in ("btn_report", "btn_branches", "btn_in", "btn_out", "btn_ai", "btn_top", "btn_settings")])

    if st.get("step") == "amount" and text and not text.startswith("/") and text not in menu:
        amount, note = parse_amount(text)
        if not amount:
            return send(chat, t(L, "bad_amount"))
        try:
            x = store.add_tx(st["branch"], st["type"], amount, st["cat"], note, source="bot", by=msg["from"].get("first_name", "Telegram"))
        except ValueError as e:
            return send(chat, f"⚠️ {esc(str(e))}")
        st.pop("step", None)
        b = store.branch(x["branch_id"])
        return send(chat, f"{t(L, 'saved')}: {'🟢 +' if x['type'] == 'in' else '🔴 −'}<b>{m(x['amount'], L, False)}</b> · {b['emoji']} {esc(b['name'])} · {esc(cat(x['category'], L))}", main_kb(L))

    if text == "/hisobot" or text in btn_set("btn_report"):
        return send(chat, overall_text("today", L), overall_kb("today", L))
    if text == "/filiallar" or text in btn_set("btn_branches"):
        return send(chat, t(L, "pick_branch"), branches_kb("br"))
    if text == "/kirim" or text in btn_set("btn_in"):
        return send(chat, t(L, "in_which"), branches_kb("addb:in"))
    if text == "/chiqim" or text in btn_set("btn_out"):
        return send(chat, t(L, "out_which"), branches_kb("addb:out"))
    if text == "/reyting" or text in btn_set("btn_top"):
        return ai_reply(chat, {"uz": "30 kunlik eng yaxshi filiallar reytingi", "ru": "рейтинг лучших филиалов за 30 дней", "en": "best branches ranking last 30 days"}[L], L)
    if text == "/ai" or text in btn_set("btn_ai"):
        url = webapp_https()
        return send(chat, t(L, "ai_help"), {"inline_keyboard": [[{"text": t(L, "btn_call"), "web_app": {"url": f"{url}/?tg=1&lang={L}#call"}}]]} if url else None)
    if text in ("/sozlamalar", "/settings") or text in btn_set("btn_settings"):
        return send(chat, settings_text(uid), settings_kb(uid))
    if text in ("/til", "/lang", "/language", "/язык"):
        return send(chat, t(L, "lang_pick"), lang_kb())
    if text == "/call":
        url = webapp_https()
        return send(chat, t(L, "call_text") if url else t(L, "need_https"),
                    {"inline_keyboard": [[{"text": t(L, "call_btn"), "web_app": {"url": f"{url}/?tg=1&lang={L}#call"}}]]} if url else None)
    if text == "/app":
        url = webapp_https()
        return send(chat, "📱 NVPRO" if url else t(L, "need_https"),
                    {"inline_keyboard": [[{"text": t(L, "open"), "web_app": {"url": f"{url}/?tg=1&lang={L}"}}]]} if url else None)
    if text.startswith("/"):
        return send(chat, t(L, "cmds"), main_kb(L))
    if text:
        return ai_reply(chat, text, L)


def lang_kb():
    return {"inline_keyboard": [[{"text": LANG_NAMES[x], "callback_data": f"lang:{x}"} for x in LANGS]]}


def settings_text(uid) -> str:
    u = store.user(uid)
    L = u.get("lang", "uz")
    mode = {"all": t(L, "nt_all"), "manual": t(L, "nt_manual"), "off": t(L, "nt_off")}[u.get("notify", "all")]
    onoff = lambda v: t(L, "on") if v else t(L, "off")
    return (f"{t(L, 'set_head')}\n\n{t(L, 'set_notify')}: <b>{mode}</b>\n"
            f"{t(L, 'set_daily')} ({DAILY_REPORT_HOUR}:00): <b>{onoff(u.get('daily', True))}</b>\n"
            f"{t(L, 'set_voice')}: <b>{onoff(u.get('voice_reply', True))}</b>\n"
            f"{t(L, 'set_lang')}: <b>{LANG_NAMES[L]}</b>\n{t(L, 'set_role')}: <b>{u.get('role')}</b>")


def settings_kb(uid):
    u = store.user(uid)
    L = u.get("lang", "uz")
    kb = [[{"text": ("✓ " if u.get("notify", "all") == x else "") + t(L, "nt_" + x), "callback_data": f"nt:{x}"}] for x in ("all", "manual", "off")]
    kb.append([{"text": ("✓ " if u.get("daily", True) else "") + t(L, "b_daily"), "callback_data": "daily"},
               {"text": ("✓ " if u.get("voice_reply", True) else "") + t(L, "b_voice"), "callback_data": "vr"}])
    kb.append([{"text": t(L, "b_lang"), "callback_data": "langs"}])
    if u.get("role") == "owner" and ACCESS_CODE and bot_username():
        kb.append([{"text": t(L, "b_invite"), "callback_data": "invite"}])
    return {"inline_keyboard": kb}


def on_callback(cq):
    uid = cq["from"]["id"]
    data = cq.get("data", "")
    msg = cq.get("message") or {}
    chat = msg.get("chat", {}).get("id", uid)
    mid = msg.get("message_id")
    api("answerCallbackQuery", callback_query_id=cq["id"])
    if not allowed(uid):
        return
    L = ulang(uid)
    parts = data.split(":")
    cmd = parts[0]
    st = state.setdefault(chat, {})
    if cmd == "all":
        edit(chat, mid, overall_text(parts[1], L), overall_kb(parts[1], L))
    elif cmd == "brlist":
        edit(chat, mid, t(L, "pick_branch"), branches_kb("br"))
    elif cmd == "br":
        p = parts[2] if len(parts) > 2 else "today"
        edit(chat, mid, branch_text(parts[1], p, L), branch_kb(parts[1], p, L))
    elif cmd == "last":
        send(chat, last_text(parts[1], L))
    elif cmd == "aib":
        b = store.branch(parts[1])
        q = {"uz": f"{b['name']} filialini chuqur tahlil qil: kuchli va zaif tomonlari, xavflar va 3 ta aniq tavsiya.",
             "ru": f"Сделай глубокий анализ филиала {b['name']}: сильные и слабые стороны, риски и 3 конкретные рекомендации.",
             "en": f"Deep-dive analysis of the {b['name']} branch: strengths, weaknesses, risks and 3 concrete recommendations."}[L]
        ai_reply(chat, q, L)
    elif cmd == "addb":
        typ, bid = parts[1], parts[2]
        st.update(type=typ, branch=bid)
        cats = INCOME_CATS if typ == "in" else EXPENSE_CATS
        btns = [{"text": f"{CAT_ICONS.get(c, '•')} {cat(c, L)}", "callback_data": f"cat:{i}"} for i, c in enumerate(cats)]
        b = store.branch(bid)
        edit(chat, mid, f"{t(L, 'w_' + typ)} · {b['emoji']} <b>{esc(b['name'])}</b>\n{t(L, 'pick_cat')}",
             {"inline_keyboard": [btns[i:i + 2] for i in range(0, len(btns), 2)]})
    elif cmd == "cat":
        if "type" not in st or "branch" not in st:
            return
        cats = INCOME_CATS if st["type"] == "in" else EXPENSE_CATS
        st.update(cat=cats[int(parts[1])], step="amount")
        b = store.branch(st["branch"])
        edit(chat, mid, f"{t(L, 'w_' + st['type'])} · {b['emoji']} <b>{esc(b['name'])}</b> · {esc(cat(st['cat'], L))}\n\n{t(L, 'enter_amount')}")
    elif cmd == "nt":
        store.upsert_user(uid, notify=parts[1])
        edit(chat, mid, settings_text(uid), settings_kb(uid))
    elif cmd == "daily":
        store.upsert_user(uid, daily=not store.user(uid).get("daily", True))
        edit(chat, mid, settings_text(uid), settings_kb(uid))
    elif cmd == "vr":
        store.upsert_user(uid, voice_reply=not store.user(uid).get("voice_reply", True))
        edit(chat, mid, settings_text(uid), settings_kb(uid))
    elif cmd == "langs":
        edit(chat, mid, t(L, "lang_pick"), lang_kb())
    elif cmd == "lang":
        NL = parts[1] if parts[1] in LANGS else "uz"
        store.upsert_user(uid, lang=NL)
        edit(chat, mid, t(NL, "lang_ok"))
        send(chat, t(NL, "cmds"), main_kb(NL))
    elif cmd == "invite":
        send(chat, t(L, "invite", u=f"https://t.me/{bot_username()}?start={ACCESS_CODE}"))
    elif cmd in ("ok", "no") and store.user(uid).get("role") == "owner":
        target = store.user(parts[1])
        if not target:
            return
        if cmd == "ok":
            store.upsert_user(parts[1], role="admin")
            edit(chat, mid, t(L, "approved", n=esc(target.get("name", ""))))
            send(target.get("chat_id", target["id"]), t(target.get("lang", "uz"), "you_ok"))
        else:
            store.upsert_user(parts[1], role="blocked")
            edit(chat, mid, t(L, "denied", n=esc(target.get("name", ""))))


# ---------------------------------------------------------------- bildirishnomalar
def on_event(ev: dict):
    if ev.get("type") != "tx":
        return
    x = ev["tx"]
    b = store.branch(x["branch_id"])
    big = x["amount"] >= b["base"] * 0.5
    for u in store.approved_users():
        mode = u.get("notify", "all")
        if mode == "off" or (mode == "manual" and x["source"] == "kassa" and not big):
            continue
        L = u.get("lang", "uz")
        text = tx_notify_text(x, L)
        if x["type"] == "out" and big:
            text = t(L, "big_out") + "\n" + text
        send(u.get("chat_id", u["id"]), text,
             {"inline_keyboard": [[{"text": f"{b['emoji']} {t(L, 'br_report')}", "callback_data": f"br:{b['id']}:today"}]]},
             disable_notification=(x["source"] == "kassa" and not big))


def send_daily(force: bool = False) -> int:
    """Kunlik hisobot (lokalda daily_loop, Vercel'da Cron chaqiradi). Kuniga bir marta."""
    key = now().date().isoformat()
    if not force and store.data["meta"].get("daily_sent") == key:
        return 0
    store.set_meta("daily_sent", key)
    n = 0
    for u in store.approved_users():
        if u.get("daily", True):
            L = u.get("lang", "uz")
            send(u.get("chat_id", u["id"]), t(L, "daily") + "\n\n" + overall_text("today", L), overall_kb("today", L))
            n += 1
    return n


def daily_loop():
    while True:
        time.sleep(30)
        if now().hour == DAILY_REPORT_HOUR:
            send_daily()


# ---------------------------------------------------------------- ishga tushirish
def setup(webhook: bool = False) -> dict:
    """Buyruqlar, tavsiflar, menyu tugmasi; webhook=True bo'lsa — Telegram'ni /api/telegram ga yo'naltiradi."""
    global BOT_USERNAME
    me = api("getMe") or {}
    BOT_USERNAME = me.get("username", "")
    for L in LANGS:
        cmds = [{"command": k, "description": v[L]} for k, v in CMD_DESC.items()]
        api("setMyCommands", commands=cmds, language_code=None if L == "uz" else L)
    api("setMyDescription", description="NVPRO — restoran va kafe tarmog'i uchun filiallar nazorati, hisobotlar va AI tahlilchi. "
                                        "Har bir kirim-chiqim haqida darhol xabar, ovozli AI agent.")
    api("setMyDescription", language_code="ru", description="NVPRO — контроль филиалов ресторанной сети, отчёты и AI-аналитик. "
                                                             "Уведомления о каждом приходе и расходе, голосовой AI-агент.")
    api("setMyDescription", language_code="en", description="NVPRO — branch control, reports and an AI analyst for restaurant chains. "
                                                             "Instant alerts on every transaction and a voice AI agent.")
    api("setMyShortDescription", short_description="Filiallar nazorati · hisobotlar · AI agent")
    url = webapp_https()
    if url:
        api("setChatMenuButton", menu_button={"type": "web_app", "text": "NVPRO", "web_app": {"url": url + "/?tg=1"}})
    else:
        api("setChatMenuButton", menu_button={"type": "commands"})
    hook = None
    if webhook and url:
        hook = api("setWebhook", url=url + "/api/telegram", secret_token=WEBHOOK_SECRET,
                   allowed_updates=["message", "callback_query"], max_connections=40)
    print(f"[bot] @{BOT_USERNAME} ishga tushdi" + (f" · mini app: {url}" if url else " · mini app: WEBAPP_URL yo'q")
          + (" · webhook" if hook else ""))
    return {"bot": BOT_USERNAME, "webapp": url, "webhook": bool(hook)}


def handle_update(up: dict):
    """Webhook (Vercel) orqali kelgan bitta yangilanishni sinxron qayta ishlaydi.
    Suhbat holati (bosqichlar, AI tarixi) so'rovlar orasida omborda saqlanadi."""
    msg, cq = up.get("message"), up.get("callback_query")
    chat = ((msg or (cq or {}).get("message") or {}).get("chat") or {}).get("id")
    if chat is not None:
        try:
            state[chat] = store.get_chat(chat)
        except Exception:
            state[chat] = {}
    try:
        if msg:
            on_message(msg)
        elif cq:
            on_callback(cq)
    except Exception:
        traceback.print_exc()
    finally:
        if chat is not None:
            try:
                store.set_chat(chat, state.pop(chat, {}))
            except Exception:
                traceback.print_exc()


def webhook_url() -> str:
    """Telegram'da faol webhook bo'lsa (Vercel), uning manzili."""
    if not BOT_TOKEN:
        return ""
    return (api("getWebhookInfo") or {}).get("url", "")


def poll_loop():
    offset = 0
    info = api("getWebhookInfo") or {}
    if info.get("url") and env("BOT_FORCE_POLL") != "1":
        print(f"[bot] ⚠️ webhook faol ({info['url']}) — bot Vercel'da ishlayapti, lokal polling o'chirildi. "
              f"Lokalda ishlatish uchun BOT_FORCE_POLL=1 qo'ying.")
        return
    api("deleteWebhook", drop_pending_updates=False)
    while True:
        try:
            ups = api("getUpdates", offset=offset, timeout=25, allowed_updates=["message", "callback_query"])
            for up in ups or []:
                offset = up["update_id"] + 1
                if "message" in up:
                    pool.submit(_safe, on_message, up["message"])
                elif "callback_query" in up:
                    pool.submit(_safe, on_callback, up["callback_query"])
            if ups is None:
                time.sleep(3)
        except Exception:
            traceback.print_exc()
            time.sleep(3)


def _safe(fn, arg):
    try:
        fn(arg)
    except Exception:
        traceback.print_exc()


def start():
    if not BOT_TOKEN:
        print("[bot] TELEGRAM_BOT_TOKEN yo'q — bot o'chiq")
        return
    setup()
    bus.listeners.append(on_event)
    threading.Thread(target=poll_loop, daemon=True).start()
    threading.Thread(target=daily_loop, daemon=True).start()
