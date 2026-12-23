"""NVPRO — tahlil: davrlar, ko'rsatkichlar, grafiklar, reyting va avtomatik tavsiyalar."""
from collections import defaultdict
from datetime import datetime, timedelta

from .config import TZ
from .store import store, now, CAT_ICONS
from .i18n import tr

_cache: dict = {}


def cached(fn):
    """Natijani tranzaksiyalar soni + daqiqa bo'yicha keshlaydi — javoblar millisekundlarda."""
    def wrap(*args, **kw):
        ver = (len(store.tx()), now().strftime("%Y%m%d%H%M"))
        key = (fn.__name__, ver, tuple(tuple(sorted(a)) if isinstance(a, (set, frozenset)) else a for a in args),
               tuple(sorted((k, tuple(sorted(v)) if isinstance(v, (set, frozenset)) else v) for k, v in kw.items())))
        hit = _cache.get(key)
        if hit is not None:
            return hit
        if len(_cache) > 4000:
            _cache.clear()
        res = fn(*args, **kw)
        _cache[key] = res
        return res
    wrap.__name__ = fn.__name__
    return wrap


PERIODS = {
    "today": "Bugun", "yesterday": "Kecha", "7d": "So'nggi 7 kun", "30d": "So'nggi 30 kun",
    "month": "Shu oy", "90d": "So'nggi 90 kun",
}


def period_range(p: str, ref: datetime | None = None) -> tuple[datetime, datetime]:
    n = ref or now()
    d0 = n.replace(hour=0, minute=0, second=0, microsecond=0)
    if p == "yesterday":
        return d0 - timedelta(days=1), d0
    if p == "7d":
        return d0 - timedelta(days=6), n
    if p == "30d":
        return d0 - timedelta(days=29), n
    if p == "90d":
        return d0 - timedelta(days=89), n
    if p == "month":
        return d0.replace(day=1), n
    return d0, n  # today


def prev_range(p: str) -> tuple[datetime, datetime]:
    a, b = period_range(p)
    if p == "today":  # kechaning shu vaqtigacha — adolatli taqqoslash
        return a - timedelta(days=1), b - timedelta(days=1)
    if p == "month":
        pa = (a - timedelta(days=1)).replace(day=1)
        return pa, pa + (b - a)
    span = b - a
    return a - span, a


def _in(t, a: datetime, b: datetime, ids=None):
    ts = datetime.fromisoformat(t["ts"])
    return a <= ts < b and (ids is None or t["branch_id"] in ids)


def select(a: datetime, b: datetime, ids=None) -> list[dict]:
    sa, sb = a.isoformat(), b.isoformat()
    # ISO qatorlari bir xil zonada — tez filtrlash
    return [t for t in store.tx() if sa <= t["ts"] < sb and (ids is None or t["branch_id"] in ids)]


def totals(rows: list[dict]) -> dict:
    inc = sum(t["amount"] for t in rows if t["type"] == "in")
    exp = sum(t["amount"] for t in rows if t["type"] == "out")
    return {"income": inc, "expense": exp, "profit": inc - exp, "count": len(rows),
            "margin": round((inc - exp) / inc * 100, 1) if inc else 0.0}


def pct(cur: float, prev: float) -> float | None:
    if not prev:
        return None
    return round((cur - prev) / abs(prev) * 100, 1)


@cached
def summary(p: str = "today", ids=None) -> dict:
    a, b = period_range(p)
    pa, pb = prev_range(p)
    cur = totals(select(a, b, ids))
    prv = totals(select(pa, pb, ids))
    cur["delta"] = {k: pct(cur[k], prv[k]) for k in ("income", "expense", "profit")}
    cur["prev"] = prv
    cur["period"] = p
    cur["label"] = PERIODS.get(p, p)
    return cur


@cached
def series(days: int = 30, ids=None) -> dict:
    n = now()
    d0 = n.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    inc = defaultdict(int)
    exp = defaultdict(int)
    for t in select(d0, n + timedelta(seconds=1), ids):
        k = t["ts"][:10]
        (inc if t["type"] == "in" else exp)[k] += t["amount"]
    labels, i_, e_ = [], [], []
    for i in range(days):
        k = (d0 + timedelta(days=i)).date().isoformat()
        labels.append(k)
        i_.append(inc[k])
        e_.append(exp[k])
    return {"labels": labels, "income": i_, "expense": e_, "profit": [x - y for x, y in zip(i_, e_)]}


@cached
def hourly_today(ids=None) -> list[int]:
    a, b = period_range("today")
    h = [0] * 24
    for t in select(a, b, ids):
        if t["type"] == "in":
            h[int(t["ts"][11:13])] += t["amount"]
    return h


@cached
def categories(p: str = "30d", ids=None, typ: str = "out") -> list[dict]:
    a, b = period_range(p)
    agg = defaultdict(int)
    for t in select(a, b, ids):
        if t["type"] == typ:
            agg[t["category"]] += t["amount"]
    total = sum(agg.values()) or 1
    return [{"name": k, "icon": CAT_ICONS.get(k, "•"), "amount": v, "share": round(v / total * 100, 1)}
            for k, v in sorted(agg.items(), key=lambda x: -x[1])]


@cached
def weekday_profile(ids=None) -> list[int]:
    a, b = period_range("90d")
    w = [0] * 7
    days = defaultdict(set)
    for t in select(a, b, ids):
        if t["type"] == "in":
            d = datetime.fromisoformat(t["ts"])
            w[d.weekday()] += t["amount"]
            days[d.weekday()].add(t["ts"][:10])
    return [int(w[i] / max(1, len(days[i]))) for i in range(7)]


@cached
def ranking(p: str = "30d") -> list[dict]:
    out = []
    for b in store.branches():
        s = summary(p, {b["id"]})
        out.append({"id": b["id"], "name": b["name"], "emoji": b["emoji"], "color": b["color"],
                    "income": s["income"], "expense": s["expense"], "profit": s["profit"],
                    "margin": s["margin"], "delta": s["delta"]["income"]})
    out.sort(key=lambda x: -x["profit"])
    return out


@cached
def brands(p: str = "30d") -> list[dict]:
    agg = defaultdict(lambda: {"income": 0, "expense": 0, "branches": 0})
    for r in ranking(p):
        br = store.branch(r["id"])["brand"]
        agg[br]["income"] += r["income"]
        agg[br]["expense"] += r["expense"]
        agg[br]["branches"] += 1
    return [{"brand": k, **v, "profit": v["income"] - v["expense"]} for k, v in sorted(agg.items(), key=lambda x: -x[1]["income"])]


def recent(limit: int = 30, ids=None, typ: str | None = None, offset: int = 0) -> list[dict]:
    out = []
    skipped = 0
    for t in reversed(store.tx()):
        if ids is not None and t["branch_id"] not in ids:
            continue
        if typ and t["type"] != typ:
            continue
        if skipped < offset:
            skipped += 1
            continue
        out.append(t)
        if len(out) >= limit:
            break
    return out


@cached
def target_progress(bid: str) -> dict:
    b = store.branch(bid)
    s = summary("month", {bid})
    n = now()
    import calendar
    dim = calendar.monthrange(n.year, n.month)[1]
    elapsed = (n.day - 1 + n.hour / 24) / dim
    forecast = int(s["income"] / elapsed) if elapsed > 0.02 else 0
    return {"target": b["target"], "done": s["income"], "pct": round(s["income"] / b["target"] * 100, 1),
            "forecast": forecast, "forecast_pct": round(forecast / b["target"] * 100, 1) if forecast else 0}


@cached
def branch_status(bid: str) -> str:
    s7 = summary("7d", {bid})
    d = s7["delta"]["income"] or 0
    if s7["profit"] < 0 or d < -12:
        return "risk"
    if d > 4:
        return "growth"
    return "stable"


def branch_card(b: dict) -> dict:
    t = summary("today", {b["id"]})
    m = summary("30d", {b["id"]})
    sp = series(14, {b["id"]})
    return {**{k: v for k, v in b.items() if k not in ("base", "trend", "slump")},
            "today": t, "month": m, "spark": sp["income"], "status": branch_status(b["id"]),
            "target_info": target_progress(b["id"])}


def branch_detail(bid: str, p: str = "30d", lang: str = "uz") -> dict:
    b = store.branch(bid)
    ids = {bid}
    days = {"today": 14, "yesterday": 14, "7d": 14, "30d": 30, "month": 31, "90d": 90}.get(p, 30)
    return {"branch": branch_card(b), "summary": summary(p, ids), "series": series(days, ids),
            "income_cats": categories(p, ids, "in"), "expense_cats": categories(p, ids, "out"),
            "hourly": hourly_today(ids), "weekday": weekday_profile(ids), "target": target_progress(bid),
            "recent": recent(40, ids), "insights": [i for i in insights(lang) if i.get("branch_id") == bid]}


def overview(p: str = "today", lang: str = "uz") -> dict:
    days = {"today": 14, "yesterday": 14, "7d": 14, "30d": 30, "month": 31, "90d": 90}.get(p, 30)
    return {"summary": summary(p), "series": series(days), "ranking": ranking(p), "brands": brands(p),
            "expense_cats": categories(p, None, "out"), "income_cats": categories(p, None, "in"),
            "recent": recent(12), "insights": insights(lang), "hourly": hourly_today(),
            "branches": [branch_card(b) for b in store.branches()]}


# ---------------------------------------------------------------- faol AI tavsiyalar (qoidaga asoslangan, bir zumda)
@cached
def insights(lang: str = "uz") -> list[dict]:
    out = []
    rk = ranking("7d")
    if rk:
        best = rk[0]
        out.append({"level": "good", "icon": "🏆", "branch_id": best["id"],
                    "title": tr("ins_leader_t", lang, e=best["emoji"], n=best["name"]),
                    "text": tr("ins_leader_x", lang, p=fmt_money(best["profit"], lang=lang), m=best["margin"])})
    for b in store.branches():
        ids = {b["id"]}
        s7 = summary("7d", ids)
        d = s7["delta"]["income"]
        if d is not None and d <= -10:
            out.append({"level": "bad", "icon": "📉", "branch_id": b["id"],
                        "title": tr("ins_drop_t", lang, e=b["emoji"], n=b["name"], d=abs(d)), "text": tr("ins_drop_x", lang)})
        elif d is not None and d >= 8:
            out.append({"level": "good", "icon": "🚀", "branch_id": b["id"],
                        "title": tr("ins_up_t", lang, e=b["emoji"], n=b["name"], d=d), "text": tr("ins_up_x", lang)})
        food = sum(c["amount"] for c in categories("7d", ids, "out") if c["name"] == "Mahsulot xaridi")
        if s7["income"] and food / s7["income"] > 0.36:
            out.append({"level": "warn", "icon": "🥩", "branch_id": b["id"],
                        "title": tr("ins_food_t", lang, e=b["emoji"], n=b["name"]),
                        "text": tr("ins_food_x", lang, p=round(food / s7["income"] * 100))})
        tp = target_progress(b["id"])
        if tp["forecast_pct"] and tp["forecast_pct"] < 85:
            out.append({"level": "warn", "icon": "🎯", "branch_id": b["id"],
                        "title": tr("ins_target_t", lang, e=b["emoji"], n=b["short"]),
                        "text": tr("ins_target_x", lang, p=tp["forecast_pct"])})
    order = {"bad": 0, "warn": 1, "good": 2}
    out.sort(key=lambda x: order[x["level"]])
    return out[:10]


# ---------------------------------------------------------------- formatlash
def fmt_num(n: float) -> str:
    return f"{int(round(n)):,}".replace(",", " ")


def fmt_money(n: float, short: bool = True, lang: str = "uz") -> str:
    sign = "-" if n < 0 else ""
    a = abs(n)
    som = tr("som", lang)
    dec = "." if lang == "en" else ","
    if short and a >= 1_000_000_000:
        return f"{sign}{a / 1e9:.2f}".rstrip("0").rstrip(".").replace(".", dec) + f" {tr('mlrd', lang)} {som}"
    if short and a >= 1_000_000:
        return f"{sign}{a / 1e6:.1f}".rstrip("0").rstrip(".").replace(".", dec) + f" {tr('mln', lang)} {som}"
    return f"{sign}{fmt_num(a)} {som}"


def fmt_delta(d) -> str:
    if d is None:
        return ""
    arrow = "▲" if d >= 0 else "▼"
    return f"{arrow} {abs(d)}%"
