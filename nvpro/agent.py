"""NVPRO AI agent.

Ikki bosqichli tezkor arxitektura:
  1) ⚡ Tezkor yadro — oddiy savollarni (kirim, chiqim, foyda, reyting, hisobot...) mahalliy tahlil
     orqali millisekundlarda javob beradi.
  2) ✦ Gemini — tahlil, maslahat, prognoz kabi murakkab savollar uchun; javob oqim (stream)
     ko'rinishida bo'lak-bo'lak keladi, birinchi so'z ~0.6 soniyada.
"""
import json
import re
import time
import urllib.request
import urllib.error

from . import analytics as A
from .config import GEMINI_KEY, GEMINI_MODEL, GEMINI_FALLBACKS, SSL_CTX
from .store import store, now
from .i18n import tr, cat, period, LANGS, AI_LANG

# ---------------------------------------------------------------- matnni tahlil qilish
ALIASES = {
    "nvburger-chilonzor": ["chilonzor", "чиланзар"],
    "nvburger-yunusobod": ["yunusobod", "юнусабад"],
    "nvpizza-mirzo": ["mirzo", "ulug'bek", "ulugbek", "улугбек"],
    "nvpizza-sergeli": ["sergeli", "сергели"],
    "nvcoffee-center": ["coffee", "kofe", "qahva", "city center", "кофе"],
    "nvsushi-mirobod": ["sushi", "mirobod", "суши"],
    "nvdoner-samarqand": ["doner", "donar", "samarqand", "shaurma", "lavash", "донер"],
}
BRAND_WORDS = {"burger": "NVBurger", "бургер": "NVBurger", "pizza": "NVPizza", "pitsa": "NVPizza", "пицц": "NVPizza"}

AI_TRIGGERS = ["nega", "nima uchun", "maslahat", "tavsiya", "qanday qilib", "prognoz", "bashorat", "tahlil qil",
               "strateg", "reja tuz", "fikr", "sabab", "yaxshila", "oshir", "kamaytir", "почему", "совет",
               "прогноз", "анализ", "how", "why", "recommend", "forecast", "advice", "suggest", "improve", "reduce", "analy", "посоветуй", "как увелич", "как сниз", "idea", "g'oya", "taklif", "solishtirib tahlil", "xulosa"]


def norm(q: str) -> str:
    q = q.lower()
    for ch in "ʻʼ’‘`´":
        q = q.replace(ch, "'")
    return re.sub(r"\s+", " ", q).strip()


def detect_branches(q: str) -> list[str]:
    found = [bid for bid, words in ALIASES.items() if any(w in q for w in words)]
    for w, brand in BRAND_WORDS.items():
        if w in q:
            found += [b["id"] for b in store.branches() if b["brand"] == brand and b["id"] not in found]
    return found


def detect_period(q: str) -> str | None:
    if re.search(r"\bbugun|сегодня|today|now", q):
        return "today"
    if re.search(r"\bkecha\b|вчера|yesterday", q):
        return "yesterday"
    if re.search(r"90 kun|3 oy|uch oy|chorak|квартал", q):
        return "90d"
    if re.search(r"shu oy|bu oy|joriy oy|этот месяц", q):
        return "month"
    if re.search(r"hafta|7 kun|недел|week|7 days", q):
        return "7d"
    if re.search(r"30 kun|\boy\b|\boylik|\boyda\b|\boy davomida|месяц|month", q):
        return "30d"
    return None


def has(q: str, *words) -> bool:
    return any(w in q for w in words)


# ---------------------------------------------------------------- ⚡ tezkor javoblar
def detect_lang(question: str, ui_lang: str = "uz") -> str:
    """Savol kirillchada bo'lsa — rus, aks holda interfeys tili."""
    if re.search(r"[а-яё]", question.lower()):
        return "ru"
    return ui_lang if ui_lang in LANGS else "uz"


def _m(v, L):
    return A.fmt_money(v, lang=L)


def _line(s: dict, L: str) -> str:
    return (f"• {tr('f_income', L)}: **{_m(s['income'], L)}** {A.fmt_delta(s['delta']['income'])}\n"
            f"• {tr('f_expense', L)}: **{_m(s['expense'], L)}** {A.fmt_delta(s['delta']['expense'])}\n"
            f"• {tr('f_profit', L)}: **{_m(s['profit'], L)}** · {tr('f_margin', L)} {s['margin']}%")


def _scope_name(ids: list[str], L: str = "uz") -> str:
    if not ids:
        return tr("all_branches", L)
    if len(ids) == 1:
        b = store.branch(ids[0])
        return f"{b['emoji']} {b['name']}"
    brands = {store.branch(i)["brand"] for i in ids}
    if len(brands) == 1:
        return f"{store.branch(ids[0])['emoji']} {brands.pop()} ({len(ids)} {tr('n_branches', L)})"
    return ", ".join(store.branch(i)["short"] for i in ids)


def fast_answer(question: str, ui_lang: str = "uz") -> str | None:
    q = norm(question)
    if not q:
        return None
    if any(t in q for t in AI_TRIGGERS):
        return None
    L = detect_lang(question, ui_lang)
    ids = detect_branches(q)
    per = detect_period(q)
    idset = set(ids) if ids else None

    if re.fullmatch(r"(salom|assalomu? alaykum|assalom|hi|hello|привет|здравствуйте|hey|good (morning|evening|afternoon))[!. ]*", q):
        s = A.summary("today")
        return tr("fa_greet", L, i=_m(s["income"], L), p=_m(s["profit"], L))

    if has(q, "filiallar ro'yxat", "qanday filial", "nechta filial", "filiallar qaysi", "ro'yxati", "список филиал",
           "сколько филиал", "какие филиал", "list of branches", "how many branches", "which branches", "branch list"):
        rows = "\n".join(f"• {b['emoji']} **{b['name']}** — {b['address']}, {tr('fa_manager', L)}: {b['manager']}" for b in store.branches())
        return tr("fa_list", L, n=len(store.branches())) + "\n" + rows

    is_rank = has(q, "reyting", "solishtir", "taqqos", "рейтинг", "сравни", "ranking", "compare", "rank")
    best_w = has(q, "yaxshi", "ko'p", "top", "yuqori", "lider", "foydali", "kuchli", "лучш", "прибыльн", "best", "most", "top", "leader")
    worst_w = has(q, "yomon", "kam", "past", "zarar", "kuchsiz", "худш", "слаб", "убыт", "worst", "weakest", "least", "loss")
    superl = has(q, "eng ", "самы", "most", "best", "worst", "лучш", "худш", "least", "weakest")
    p = per or ("30d" if (is_rank or superl) else "today")
    label = period(p, L)

    if is_rank or (superl and (best_w or worst_w)):
        rk = A.ranking(p)
        if worst_w:
            rk = list(reversed(rk))
            head = tr("fa_rank_worst", L, p=label)
        else:
            head = tr("fa_rank_best", L, p=label)
        medals = ["🥇", "🥈", "🥉"] + ["▫️"] * 10
        rows = "\n".join(f"{medals[i]} {r['emoji']} **{r['name']}** — {_m(r['profit'], L)} · {tr('fa_income_w', L)} {_m(r['income'], L)} {A.fmt_delta(r['delta'])}"
                         for i, r in enumerate(rk[:7]))
        return f"{head}\n{rows}"

    if has(q, "oxirgi", "so'nggi amal", "songgi amal", "tranzaksiya", "amallar", "последн", "операци", "latest", "recent", "transactions", "last "):
        lines = []
        for t in A.recent(8, idset):
            b = store.branch(t["branch_id"])
            sign = "🟢 +" if t["type"] == "in" else "🔴 −"
            lines.append(f"{sign}{A.fmt_money(t['amount'], False, L)} · {b['emoji']} {b['short']} · {cat(t['category'], L)} · {t['ts'][11:16]}")
        return tr("fa_recent", L, s=_scope_name(ids, L)) + "\n" + "\n".join(lines)

    is_inc = has(q, "kirim", "daromad", "tushum", "savdo", "sotuv", "выручк", "доход", "приход", "продаж", "revenue", "income", "sales", "sold")
    is_exp = has(q, "chiqim", "xarajat", "harajat", "расход", "затрат", "expense", "spend", "cost")
    is_pro = has(q, "foyda", "sof", "marja", "прибыл", "марж", "profit", "margin")
    is_rep = has(q, "hisobot", "holat", "umumiy", "natija", "statistika", "отчет", "отчёт", "итог", "статистик", "report", "summary",
                 "status", "overview", "qanday", "ahvol", "ko'rsatkich", "как дела")

    if not (is_inc or is_exp or is_pro or is_rep or ids):
        return None

    s = A.summary(p, idset)
    scope = _scope_name(ids, L)

    def cats_block(typ):
        cs = A.categories(p, idset, typ)[:4]
        return "\n".join(f"  {c['icon']} {cat(c['name'], L)} — {_m(c['amount'], L)} ({c['share']}%)" for c in cs) or "  " + tr("fa_none", L)

    if is_exp and not (is_inc or is_pro or is_rep):
        return (tr("fa_exp_head", L, s=scope, p=label.lower(), v=_m(s["expense"], L)) + f" {A.fmt_delta(s['delta']['expense'])}\n"
                + tr("fa_main_dirs", L) + "\n" + cats_block("out"))
    if is_inc and not (is_exp or is_pro or is_rep):
        extra = ""
        if not ids:
            top = sorted(A.ranking(p), key=lambda r: -r["income"])[:3]
            extra = f"\n{tr('fa_leaders', L)}: " + ", ".join(f"{r['emoji']} {store.branch(r['id'])['short']}" for r in top)
        return (tr("fa_inc_head", L, s=scope, p=label.lower(), v=_m(s["income"], L)) + f" {A.fmt_delta(s['delta']['income'])}\n"
                + tr("fa_sources", L) + "\n" + cats_block("in") + extra)
    if is_pro and not is_rep:
        return tr("fa_profit_head", L, s=scope, p=label.lower(), v=_m(s["profit"], L)) + f" {A.fmt_delta(s['delta']['profit'])}\n" + _line(s, L)

    txt = tr("fa_report_head", L, s=scope, p=label.lower()) + "\n" + _line(s, L) + f"\n• {tr('f_count', L)}: {s['count']}"
    if len(ids) == 1:
        tp = A.target_progress(ids[0])
        txt += "\n• " + tr("f_target", L, p=tp["pct"], f=tp["forecast_pct"])
        ins = [i for i in A.insights(L) if i.get("branch_id") == ids[0]]
        if ins:
            txt += f"\n\n{ins[0]['icon']} {ins[0]['text']}"
    elif not ids:
        rk = A.ranking(p)
        txt += f"\n\n🏆 {tr('f_leader', L)}: {rk[0]['emoji']} **{rk[0]['name']}** ({_m(rk[0]['profit'], L)})"
        txt += f"\n⚠️ {tr('f_attention', L)}: {rk[-1]['emoji']} **{rk[-1]['name']}** ({_m(rk[-1]['profit'], L)})"
    return txt


# ---------------------------------------------------------------- ✦ Gemini (stream)
SYSTEM = """Sen NVPRO AI — restoran tarmog'i egasining shaxsiy biznes-tahlilchisi va boshqaruv agentisan.
Qoidalar:
- Foydalanuvchi qaysi tilda yozsa, o'sha tilda javob ber (asosan o'zbek lotin).
- Tez, aniq va qisqa javob ber: odatda 60–140 so'z. Agar to'liq hisobot so'ralsa — batafsil.
- Faqat quyidagi REAL MA'LUMOTLARGA tayan, raqamlarni o'ylab topma. Raqamlarni "12,5 mln so'm" ko'rinishida yoz.
- Markdown: **qalin** va "• " ro'yxatlardan foydalan, sarlavha (#) ishlatma.
- Har doim amaliy, aniq tavsiya bilan yakunla (1–3 ta).
- Faol bo'l: muammo ko'rsang (savdo tushishi, tannarx yuqoriligi, reja xavfi) — o'zing ogohlantir."""


VOICE_RULES = """
OVOZLI SUHBAT REJIMI: javob ovoz bilan o'qiladi. 2–4 ta qisqa, tabiiy og'zaki jumla yoz (50 so'zgacha).
Markdown, ro'yxat, emoji va jadval ishlatma. Raqamlarni yaxlitla ("12 million", "15 foiz")."""


def context_block() -> str:
    n = now()
    lines = [f"Hozirgi vaqt: {n.strftime('%Y-%m-%d %H:%M')} (Toshkent)", "",
             "FILIALLAR (bugun | 7 kun | 30 kun; kirim/chiqim/foyda, o'zgarish oldingi davrga nisbatan):"]
    for b in store.branches():
        ids = {b["id"]}
        t, w, m = A.summary("today", ids), A.summary("7d", ids), A.summary("30d", ids)
        tp = A.target_progress(b["id"])
        lines.append(
            f"- {b['name']} [{b['city']}, menejer {b['manager']}, xodim {b['staff']}]: "
            f"bugun {A.fmt_money(t['income'])}/{A.fmt_money(t['expense'])}/{A.fmt_money(t['profit'])}; "
            f"7k {A.fmt_money(w['income'])}/{A.fmt_money(w['expense'])}/{A.fmt_money(w['profit'])} (kirim {A.fmt_delta(w['delta']['income'])}); "
            f"30k {A.fmt_money(m['income'])}/{A.fmt_money(m['expense'])}/{A.fmt_money(m['profit'])} marja {m['margin']}%; "
            f"oylik reja {tp['pct']}% (prognoz {tp['forecast_pct']}%)")
    tot = A.summary("30d")
    lines += ["", f"JAMI 30 kun: kirim {A.fmt_money(tot['income'])}, chiqim {A.fmt_money(tot['expense'])}, foyda {A.fmt_money(tot['profit'])}, marja {tot['margin']}%"]
    lines.append("Chiqim tuzilmasi 30 kun: " + ", ".join(f"{c['name']} {c['share']}%" for c in A.categories("30d", None, "out")))
    lines.append("Kirim manbalari 30 kun: " + ", ".join(f"{c['name']} {c['share']}%" for c in A.categories("30d", None, "in")))
    lines.append("Brendlar 30 kun: " + "; ".join(f"{x['brand']} kirim {A.fmt_money(x['income'])} foyda {A.fmt_money(x['profit'])}" for x in A.brands("30d")))
    wd = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"]
    lines.append("Hafta kunlari bo'yicha o'rtacha kunlik kirim (barchasi): " + ", ".join(f"{wd[i]} {A.fmt_money(v)}" for i, v in enumerate(A.weekday_profile())))
    lines.append("")
    lines.append("AVTOMATIK SIGNALLAR: " + " | ".join(f"{i['title']}: {i['text']}" for i in A.insights()))
    lines.append("")
    lines.append("SO'NGGI 10 AMAL: " + "; ".join(
        f"{t['ts'][5:16]} {store.branch(t['branch_id'])['short']} {'+' if t['type'] == 'in' else '-'}{A.fmt_money(t['amount'])} {t['category']}"
        for t in A.recent(10)))
    return "\n".join(lines)


def _gemini_stream(model: str, payload: bytes):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse"
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY})
    with urllib.request.urlopen(req, timeout=40, context=SSL_CTX) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            try:
                obj = json.loads(line[5:].strip())
            except json.JSONDecodeError:
                continue
            for c in obj.get("candidates", []):
                for part in c.get("content", {}).get("parts", []):
                    if part.get("text") and not part.get("thought"):
                        yield part["text"]


def ai_stream(question: str, history: list[dict] | None = None, voice: bool = False, lang: str = "uz"):
    """Gemini javobini bo'lak-bo'lak qaytaradi (generator)."""
    if not GEMINI_KEY:
        yield tr("ai_off", lang)
        return
    contents = []
    for h in (history or [])[-6:]:
        role = "model" if h.get("role") in ("assistant", "model") else "user"
        txt = str(h.get("text", ""))[:1500]
        if txt:
            contents.append({"role": role, "parts": [{"text": txt}]})
    contents.append({"role": "user", "parts": [{"text": question[:2000]}]})
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM + (VOICE_RULES if voice else "") + f"\nJAVOB TILI: {AI_LANG.get(lang, 'o`zbek')} tilida javob ber (agar foydalanuvchi boshqa tilda yozsa — o'sha tilda). Pul birligi: {tr('som', lang)}." + "\n\nREAL MA'LUMOTLAR:\n" + context_block()}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 900,
                             "thinkingConfig": {"thinkingLevel": "minimal"}},
    }
    last_err = None
    for model in [GEMINI_MODEL] + [m for m in GEMINI_FALLBACKS if m != GEMINI_MODEL]:
        b = dict(body)
        if model.startswith("gemini-2"):
            b["generationConfig"] = {**body["generationConfig"], "thinkingConfig": {"thinkingBudget": 0}}
        got = False
        try:
            for chunk in _gemini_stream(model, json.dumps(b).encode()):
                got = True
                yield chunk
            if got:
                return
        except urllib.error.HTTPError as e:
            last_err = f"{model}: HTTP {e.code}"
            if got:
                return
        except Exception as e:  # tarmoq xatosi
            last_err = f"{model}: {e}"
            if got:
                return
    print(f"[agent] AI xato: {last_err}")
    yield tr("ai_err", lang)


def answer(question: str, history=None, voice: bool = False, lang: str = "uz"):
    """(mode, generator, ms) qaytaradi. mode: 'fast' | 'ai'."""
    t0 = time.perf_counter()
    try:
        fa = fast_answer(question, lang)
    except Exception:
        fa = None
    if fa:
        ms = (time.perf_counter() - t0) * 1000
        return "fast", iter([fa]), ms
    return "ai", ai_stream(question, history, voice, detect_lang(question, lang)), 0.0


# ---------------------------------------------------------------- Telegram uchun markdown → HTML
def md_to_tg(text: str) -> str:
    import html
    t = html.escape(text, quote=False)
    t = re.sub(r"^#{1,6}\s*(.+)$", r"<b>\1</b>", t, flags=re.M)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t, flags=re.S)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"^\s*[\*\-]\s+", "• ", t, flags=re.M)
    return t
