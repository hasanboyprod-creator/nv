"""NVPRO — ko'p tillilik: o'zbek (uz), rus (ru), ingliz (en)."""

LANGS = ("uz", "ru", "en")
LANG_NAMES = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}
AI_LANG = {"uz": "o'zbek (lotin)", "ru": "rus", "en": "ingliz"}


def norm_lang(lang) -> str:
    lang = (lang or "").lower()[:2]
    if lang in LANGS:
        return lang
    if lang in ("kk", "ky", "tg", "be", "uk"):
        return "ru"
    return "en" if lang else "uz"


STR = {
    # ---- pul / davrlar
    "som": {"uz": "so'm", "ru": "сум", "en": "UZS"},
    "mlrd": {"uz": "mlrd", "ru": "млрд", "en": "B"},
    "mln": {"uz": "mln", "ru": "млн", "en": "M"},
    "ming": {"uz": "ming", "ru": "тыс", "en": "K"},
    "p_today": {"uz": "Bugun", "ru": "Сегодня", "en": "Today"},
    "p_yesterday": {"uz": "Kecha", "ru": "Вчера", "en": "Yesterday"},
    "p_7d": {"uz": "So'nggi 7 kun", "ru": "Последние 7 дней", "en": "Last 7 days"},
    "p_30d": {"uz": "So'nggi 30 kun", "ru": "Последние 30 дней", "en": "Last 30 days"},
    "p_month": {"uz": "Shu oy", "ru": "Этот месяц", "en": "This month"},
    "p_90d": {"uz": "So'nggi 90 kun", "ru": "Последние 90 дней", "en": "Last 90 days"},
    # ---- signallar
    "ins_leader_t": {"uz": "{e} {n} — haftaning lideri", "ru": "{e} {n} — лидер недели", "en": "{e} {n} — leader of the week"},
    "ins_leader_x": {"uz": "7 kunda sof foyda {p}, marja {m}%.", "ru": "Чистая прибыль за 7 дней {p}, маржа {m}%.", "en": "Net profit over 7 days {p}, margin {m}%."},
    "ins_drop_t": {"uz": "{e} {n}: savdo {d}% tushdi", "ru": "{e} {n}: продажи упали на {d}%", "en": "{e} {n}: sales down {d}%"},
    "ins_drop_x": {"uz": "Oldingi haftaga nisbatan kirim kamaygan. Menyu, xizmat sifati va marketingni tekshiring.",
                   "ru": "Выручка ниже прошлой недели. Проверьте меню, качество сервиса и маркетинг.",
                   "en": "Revenue is below last week. Review the menu, service quality and marketing."},
    "ins_up_t": {"uz": "{e} {n}: +{d}% o'sish", "ru": "{e} {n}: рост +{d}%", "en": "{e} {n}: +{d}% growth"},
    "ins_up_x": {"uz": "Kirim oldingi haftadan yuqori. Muvaffaqiyatli amaliyotni boshqa filiallarga ham joriy qiling.",
                 "ru": "Выручка выше прошлой недели. Масштабируйте удачные практики на другие филиалы.",
                 "en": "Revenue beats last week. Roll out what works to the other branches."},
    "ins_food_t": {"uz": "{e} {n}: tannarx yuqori", "ru": "{e} {n}: высокая себестоимость", "en": "{e} {n}: high food cost"},
    "ins_food_x": {"uz": "Mahsulot xaridi kirimning {p}% ini tashkil qilmoqda (me'yor ≤ 33%).",
                   "ru": "Закупка продуктов составляет {p}% выручки (норма ≤ 33%).",
                   "en": "Food purchasing is {p}% of revenue (target ≤ 33%)."},
    "ins_target_t": {"uz": "{e} {n}: oylik reja xavf ostida", "ru": "{e} {n}: месячный план под угрозой", "en": "{e} {n}: monthly target at risk"},
    "ins_target_x": {"uz": "Prognoz rejaning {p}% i. Rejaga yetish uchun kunlik savdoni oshirish kerak.",
                     "ru": "Прогноз — {p}% плана. Нужно увеличить ежедневные продажи.",
                     "en": "Forecast is {p}% of target. Daily sales need to increase."},
    # ---- tezkor AI
    "all_branches": {"uz": "Barcha filiallar", "ru": "Все филиалы", "en": "All branches"},
    "n_branches": {"uz": "filial", "ru": "фил.", "en": "branches"},
    "f_income": {"uz": "Kirim", "ru": "Выручка", "en": "Income"},
    "f_expense": {"uz": "Chiqim", "ru": "Расходы", "en": "Expenses"},
    "f_profit": {"uz": "Sof foyda", "ru": "Чистая прибыль", "en": "Net profit"},
    "f_margin": {"uz": "marja", "ru": "маржа", "en": "margin"},
    "f_count": {"uz": "Amallar soni", "ru": "Операций", "en": "Transactions"},
    "f_target": {"uz": "Oylik reja: {p}% bajarildi (prognoz {f}%)", "ru": "Месячный план: выполнено {p}% (прогноз {f}%)", "en": "Monthly target: {p}% done (forecast {f}%)"},
    "f_leader": {"uz": "Lider", "ru": "Лидер", "en": "Leader"},
    "f_attention": {"uz": "E'tibor", "ru": "Внимание", "en": "Attention"},
    "fa_greet": {"uz": "Assalomu alaykum! 👋 Men **NVPRO AI** — filiallaringiz bo'yicha shaxsiy tahlilchingizman.\n\nBugun hozircha: kirim **{i}**, sof foyda **{p}**.\nIstalgan savol bering: «Chilonzor bugun qancha savdo qildi?», «Eng foydali filial qaysi?», «Sergeli nega pasaymoqda?»",
                 "ru": "Здравствуйте! 👋 Я **NVPRO AI** — ваш персональный аналитик по филиалам.\n\nСегодня на текущий момент: выручка **{i}**, чистая прибыль **{p}**.\nСпрашивайте: «Какая выручка у Чиланзара сегодня?», «Какой филиал самый прибыльный?», «Почему падает Сергели?»",
                 "en": "Hello! 👋 I'm **NVPRO AI** — your personal branch analyst.\n\nToday so far: income **{i}**, net profit **{p}**.\nAsk anything: “How much did Chilonzor sell today?”, “Which branch is most profitable?”, “Why is Sergeli declining?”"},
    "fa_list": {"uz": "Sizda **{n} ta filial** bor:", "ru": "У вас **{n} филиалов**:", "en": "You have **{n} branches**:"},
    "fa_manager": {"uz": "menejer", "ru": "менеджер", "en": "manager"},
    "fa_rank_best": {"uz": "🏆 **{p} — filiallar reytingi** (sof foyda bo'yicha):", "ru": "🏆 **{p} — рейтинг филиалов** (по чистой прибыли):", "en": "🏆 **{p} — branch ranking** (by net profit):"},
    "fa_rank_worst": {"uz": "📉 **{p} — eng past natija** (sof foyda bo'yicha):", "ru": "📉 **{p} — худшие результаты** (по чистой прибыли):", "en": "📉 **{p} — weakest results** (by net profit):"},
    "fa_income_w": {"uz": "kirim", "ru": "выручка", "en": "income"},
    "fa_recent": {"uz": "🧾 **So'nggi amallar — {s}:**", "ru": "🧾 **Последние операции — {s}:**", "en": "🧾 **Latest transactions — {s}:**"},
    "fa_exp_head": {"uz": "🔴 **{s} — {p}, chiqim:** {v}", "ru": "🔴 **{s} — {p}, расходы:** {v}", "en": "🔴 **{s} — {p}, expenses:** {v}"},
    "fa_inc_head": {"uz": "🟢 **{s} — {p}, kirim:** {v}", "ru": "🟢 **{s} — {p}, выручка:** {v}", "en": "🟢 **{s} — {p}, income:** {v}"},
    "fa_main_dirs": {"uz": "Asosiy yo'nalishlar:", "ru": "Основные статьи:", "en": "Main items:"},
    "fa_sources": {"uz": "Manbalar:", "ru": "Источники:", "en": "Sources:"},
    "fa_leaders": {"uz": "Kirim bo'yicha yetakchilar", "ru": "Лидеры по выручке", "en": "Top by income"},
    "fa_none": {"uz": "— hali ma'lumot yo'q", "ru": "— пока нет данных", "en": "— no data yet"},
    "fa_profit_head": {"uz": "💰 **{s} — {p}, sof foyda:** {v}", "ru": "💰 **{s} — {p}, чистая прибыль:** {v}", "en": "💰 **{s} — {p}, net profit:** {v}"},
    "fa_report_head": {"uz": "📊 **{s} — {p}, hisobot**", "ru": "📊 **{s} — {p}, отчёт**", "en": "📊 **{s} — {p}, report**"},
    "ai_off": {"uz": "Gemini kaliti sozlanmagan. Hozircha tezkor rejimda ishlayapman.", "ru": "Ключ Gemini не настроен. Работаю в быстром режиме.", "en": "Gemini key is not configured. Running in fast mode only."},
    "ai_err": {"uz": "⚠️ AI xizmati hozir javob bermadi. Tezkor ma'lumot uchun: «bugungi hisobot», «eng foydali filial».",
               "ru": "⚠️ AI-сервис сейчас не ответил. Для быстрых данных: «отчёт за сегодня», «самый прибыльный филиал».",
               "en": "⚠️ The AI service did not respond. For quick data try: “today's report”, “most profitable branch”."},
    # ---- ovoz
    "v_up": {"uz": "foiz o'sish", "ru": "процента рост", "en": "percent up"},
    "v_down": {"uz": "foiz pasayish", "ru": "процента снижение", "en": "percent down"},
    "v_pct": {"uz": "foiz", "ru": "процентов", "en": "percent"},
    "v_bn": {"uz": "milliard", "ru": "миллиарда", "en": "billion"},
    "v_mn": {"uz": "million", "ru": "миллиона", "en": "million"},
    "v_k": {"uz": "ming", "ru": "тысяч", "en": "thousand"},
    "v_minus": {"uz": "minus", "ru": "минус", "en": "minus"},
    "v_greet": {"uz": "Assalomu alaykum! NVPRO AI aloqada. Filiallaringiz haqida istalgan savolni bering.",
                "ru": "Здравствуйте! NVPRO AI на связи. Задайте любой вопрос о ваших филиалах.",
                "en": "Hello! NVPRO AI here. Ask me anything about your branches."},
    "v_tts": {"uz": "Iliq, ishonchli va tez sur'atda, professional biznes-assistent ohangida o'zbek tilida o'qi:",
              "ru": "Прочитай по-русски тепло, уверенно и в бодром темпе, как профессиональный бизнес-ассистент:",
              "en": "Read in English, warm, confident and brisk, like a professional business assistant:"},
    "v_unclear": {"uz": "Ovoz tushunilmadi, qayta gapiring.", "ru": "Не удалось распознать голос, повторите.", "en": "Couldn't understand the audio, please try again."},
}

CATS = {
    "Kassa savdosi": {"ru": "Кассовые продажи", "en": "POS sales"},
    "Click / Payme": {"ru": "Click / Payme", "en": "Click / Payme"},
    "Yetkazib berish": {"ru": "Доставка", "en": "Delivery"},
    "Korporativ buyurtma": {"ru": "Корпоративный заказ", "en": "Corporate order"},
    "Mahsulot xaridi": {"ru": "Закупка продуктов", "en": "Food purchasing"},
    "Ish haqi": {"ru": "Зарплата", "en": "Payroll"},
    "Ijara": {"ru": "Аренда", "en": "Rent"},
    "Kommunal": {"ru": "Коммунальные", "en": "Utilities"},
    "Marketing": {"ru": "Маркетинг", "en": "Marketing"},
    "Qadoqlash": {"ru": "Упаковка", "en": "Packaging"},
    "Jihoz va ta'mir": {"ru": "Оборудование и ремонт", "en": "Equipment & repair"},
    "Soliq": {"ru": "Налоги", "en": "Taxes"},
    "Boshqa": {"ru": "Другое", "en": "Other"},
}


def tr(key: str, lang: str = "uz", **kw) -> str:
    d = STR.get(key)
    if not d:
        return key
    s = d.get(lang) or d["uz"]
    return s.format(**kw) if kw else s


def cat(name: str, lang: str = "uz") -> str:
    if lang == "uz":
        return name
    return CATS.get(name, {}).get(lang, name)


def period(p: str, lang: str = "uz") -> str:
    return tr("p_" + p, lang)
