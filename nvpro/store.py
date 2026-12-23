"""NVPRO — ma'lumotlar ombori: filiallar, tranzaksiyalar, foydalanuvchilar va jonli hodisalar oqimi."""
import json
import queue
import random
import threading
import time
import uuid
from datetime import datetime, timedelta

from . import kv
from .config import DATA_DIR, DB_FILE, TZ, SERVERLESS, KV_PREFIX

# ---------------------------------------------------------------- namuna filiallar
BRANCHES = [
    {"id": "nvburger-chilonzor", "brand": "NVBurger", "name": "NVBurger Chilonzor", "short": "Chilonzor",
     "emoji": "🍔", "color": "#FF7A1A", "color2": "#FFB347", "city": "Toshkent",
     "address": "Chilonzor 9-kvartal, Bunyodkor ko'chasi 12", "manager": "Jasur Karimov",
     "phone": "+998 90 123 45 01", "hours": "09:00 – 02:00", "staff": 18, "seats": 64,
     "opened": "2021-03-14", "rating": 4.8, "base": 12_500_000, "target": 420_000_000, "trend": 0.0022},
    {"id": "nvburger-yunusobod", "brand": "NVBurger", "name": "NVBurger Yunusobod", "short": "Yunusobod",
     "emoji": "🍔", "color": "#FFA53A", "color2": "#FFD166", "city": "Toshkent",
     "address": "Yunusobod 4-mavze, Amir Temur shoh ko'chasi 108", "manager": "Dilshod Rahimov",
     "phone": "+998 90 123 45 02", "hours": "09:00 – 02:00", "staff": 21, "seats": 80,
     "opened": "2022-06-01", "rating": 4.9, "base": 14_200_000, "target": 470_000_000, "trend": 0.0028},
    {"id": "nvpizza-mirzo", "brand": "NVPizza", "name": "NVPizza Mirzo Ulug'bek", "short": "Mirzo Ulug'bek",
     "emoji": "🍕", "color": "#FF3D5A", "color2": "#FF8A65", "city": "Toshkent",
     "address": "Buyuk Ipak Yo'li ko'chasi 154", "manager": "Madina Yusupova",
     "phone": "+998 90 123 45 03", "hours": "10:00 – 00:00", "staff": 16, "seats": 56,
     "opened": "2021-11-20", "rating": 4.7, "base": 11_000_000, "target": 360_000_000, "trend": 0.0015},
    {"id": "nvpizza-sergeli", "brand": "NVPizza", "name": "NVPizza Sergeli", "short": "Sergeli",
     "emoji": "🍕", "color": "#FF5C8A", "color2": "#FFA1C0", "city": "Toshkent",
     "address": "Yangi Sergeli ko'chasi 45", "manager": "Sardor Aliyev",
     "phone": "+998 90 123 45 04", "hours": "10:00 – 00:00", "staff": 12, "seats": 40,
     "opened": "2023-04-08", "rating": 4.5, "base": 8_600_000, "target": 290_000_000, "trend": -0.0010,
     "slump": True},
    {"id": "nvcoffee-center", "brand": "NVCoffee", "name": "NVCoffee City Center", "short": "City Center",
     "emoji": "☕", "color": "#D29B6B", "color2": "#F3D1A8", "city": "Toshkent",
     "address": "Amir Temur ko'chasi 15", "manager": "Nilufar Tosheva",
     "phone": "+998 90 123 45 05", "hours": "07:30 – 23:00", "staff": 9, "seats": 36,
     "opened": "2022-09-12", "rating": 4.9, "base": 6_400_000, "target": 210_000_000, "trend": 0.0035},
    {"id": "nvsushi-mirobod", "brand": "NVSushi", "name": "NVSushi Mirobod", "short": "Mirobod",
     "emoji": "🍣", "color": "#22D3EE", "color2": "#7DD3FC", "city": "Toshkent",
     "address": "Mirobod, Shahrisabz ko'chasi 31", "manager": "Akmal Nazarov",
     "phone": "+998 90 123 45 06", "hours": "11:00 – 00:00", "staff": 14, "seats": 44,
     "opened": "2022-02-02", "rating": 4.8, "base": 9_800_000, "target": 320_000_000, "trend": 0.0018},
    {"id": "nvdoner-samarqand", "brand": "NVDoner", "name": "NVDoner Samarqand", "short": "Samarqand",
     "emoji": "🌯", "color": "#A3E635", "color2": "#D9F99D", "city": "Samarqand",
     "address": "Samarqand sh., Registon ko'chasi 8", "manager": "Bekzod Umarov",
     "phone": "+998 90 123 45 07", "hours": "08:00 – 01:00", "staff": 11, "seats": 32,
     "opened": "2023-08-19", "rating": 4.7, "base": 7_100_000, "target": 230_000_000, "trend": 0.0025},
]

INCOME_CATS = ["Kassa savdosi", "Click / Payme", "Yetkazib berish", "Korporativ buyurtma"]
EXPENSE_CATS = ["Mahsulot xaridi", "Ish haqi", "Ijara", "Kommunal", "Marketing", "Qadoqlash", "Jihoz va ta'mir", "Soliq"]
CAT_ICONS = {
    "Kassa savdosi": "💵", "Click / Payme": "💳", "Yetkazib berish": "🛵", "Korporativ buyurtma": "🏢",
    "Mahsulot xaridi": "🥩", "Ish haqi": "👥", "Ijara": "🏠", "Kommunal": "💡", "Marketing": "📣",
    "Qadoqlash": "📦", "Jihoz va ta'mir": "🛠", "Soliq": "🧾", "Boshqa": "•",
}


def now() -> datetime:
    return datetime.now(TZ)


def r1000(x: float) -> int:
    return max(1000, int(round(x / 1000.0)) * 1000)


# ---------------------------------------------------------------- hodisalar oqimi (SSE)
class Bus:
    def __init__(self):
        self._subs: list[queue.Queue] = []
        self._lock = threading.Lock()
        self.listeners = []  # python callbacklar (bot bildirishnomalari)

    def subscribe(self) -> queue.Queue:
        q = queue.Queue(maxsize=200)
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def publish(self, event: dict):
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass
        for cb in list(self.listeners):
            try:
                if SERVERLESS:  # serverless'da javobdan keyin oqimlar muzlatiladi — darhol bajaramiz
                    cb(event)
                else:
                    threading.Thread(target=cb, args=(event,), daemon=True).start()
            except Exception:
                pass


bus = Bus()


# ---------------------------------------------------------------- ombor
class Store:
    """Namuna tarix (90 kun) har bir filial+kun uchun deterministik generatsiya qilinadi — saqlanmaydi,
    barcha serverless nusxalarda bir xil chiqadi. Bugungi kassa amallari vaqti kelganda "jonli" paydo bo'ladi.
    Saqlanadigan qism: qo'lda kiritilgan amallar (extra), foydalanuvchilar, meta, bot suhbat holati.
    Ombor: Upstash Redis (KV_REST_API_URL) yoki lokal JSON fayl."""

    def __init__(self):
        self.lock = threading.RLock()
        self.data = {"branches": [dict(b) for b in BRANCHES], "tx": [], "users": {}, "meta": {}}
        self.extra: list[dict] = []
        self._ids: set[str] = set()
        self._pending: list[dict] = []
        self._base_date = None
        self._kv_len = 0
        self._ver = None
        self._chats: dict = {}
        self._dirty = False
        self.kv = kv.enabled()
        self.load()
        if not self.kv and not SERVERLESS:
            threading.Thread(target=self._saver, daemon=True).start()

    # --- yuklash / saqlash
    def load(self):
        if self.kv:
            self._kv_pull(force=True)
        else:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            d = {}
            if DB_FILE.exists():
                try:
                    d = json.loads(DB_FILE.read_text(encoding="utf-8"))
                except Exception:
                    d = {}
            if "extra" not in d and "tx" in d:  # eski format → faqat qo'lda kiritilganlarni olib qolamiz
                d["extra"] = [t for t in d["tx"] if t.get("source") != "kassa"]
            self.extra = list(d.get("extra", []))
            self._ids = {t["id"] for t in self.extra}
            self.data["users"] = d.get("users", {})
            self.data["meta"] = d.get("meta", {})
            self._chats = d.get("chats", {})
            if "tx" in d:
                self.flush()
        self._rebuild()

    def _kv_key(self, k: str) -> str:
        return f"{KV_PREFIX}:{k}"

    def _kv_pull(self, force: bool = False):
        ver, = kv.pipeline(["GET", self._kv_key("ver")])
        if not force and ver == self._ver:
            return False
        new, users, meta = kv.pipeline(["LRANGE", self._kv_key("tx"), self._kv_len, -1],
                                       ["HGETALL", self._kv_key("users")],
                                       ["GET", self._kv_key("meta")])
        self._ver = ver
        added = []
        with self.lock:
            for raw in new or []:
                self._kv_len += 1
                t = json.loads(raw)
                if t["id"] not in self._ids:
                    self._ids.add(t["id"])
                    self.extra.append(t)
                    added.append(t)
            users = users or []
            self.data["users"] = {users[i]: json.loads(users[i + 1]) for i in range(0, len(users), 2)}
            self.data["meta"] = json.loads(meta) if meta else {}
            if added and self._base_date:
                self.data["tx"].extend(added)
                self.data["tx"].sort(key=lambda t: t["ts"])
        return True

    def sync(self):
        """Serverless: har so'rov boshida boshqa nusxalar yozgan o'zgarishlarni oladi (1 ta KV so'rovi)."""
        if self.kv:
            try:
                self._kv_pull()
            except Exception as e:
                print(f"[store] KV sync xatosi: {e}")
        self.tick()

    def save_soon(self):
        if self.kv:
            return
        if SERVERLESS:
            self.flush()
        else:
            self._dirty = True

    def _saver(self):
        while True:
            time.sleep(2)
            if self._dirty:
                self.flush()

    def flush(self):
        if self.kv:
            return
        with self.lock:
            self._dirty = False
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            tmp = DB_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"extra": self.extra, "users": self.data["users"], "meta": self.data["meta"],
                                       "chats": self._chats}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            tmp.replace(DB_FILE)

    # --- namuna tarix (deterministik)
    def _gen_day(self, b: dict, day: datetime, today) -> list[dict]:
        rnd = random.Random(f"{b['id']}|{day.date().isoformat()}")
        out = []
        days_ago = (today - day.date()).days
        trend = 1 + b["trend"] * (90 - days_ago)
        wk = {4: 1.18, 5: 1.32, 6: 1.26}.get(day.weekday(), 1.0)
        mult = trend * wk * rnd.uniform(0.86, 1.14)
        if b.get("slump") and days_ago <= 12:
            mult *= 0.72 - 0.01 * (12 - days_ago)
        revenue = b["base"] * mult
        open_h = 9 if b["id"] != "nvcoffee-center" else 8

        def ts(h0=open_h, h1=23):
            return day.replace(hour=max(0, min(23, rnd.randint(h0, max(h0, h1)))), minute=rnd.randint(0, 59),
                               second=rnd.randint(0, 59), microsecond=0)

        def add(typ, amount, cat, note, t):
            out.append({"id": "g%011x" % rnd.getrandbits(44), "branch_id": b["id"], "type": typ, "amount": r1000(amount),
                        "category": cat, "note": note, "ts": t.isoformat(), "source": "kassa", "by": "Kassa tizimi"})

        # kirimlar — kun davomida ko'p bo'lakli (jonli oqim uchun)
        kassa_slots = list(range(open_h, 23))
        for i, h0 in enumerate(kassa_slots):
            add("in", revenue * 0.56 / len(kassa_slots) * rnd.uniform(0.7, 1.3), "Kassa savdosi",
                rnd.choice(["Smena tushumi", "Zal buyurtmalari", "Olib ketish"]), ts(h0, h0 + 1))
        for cat, sh, note, n in (("Click / Payme", 0.24, "Onlayn to'lovlar", rnd.randint(3, 5)),
                                 ("Yetkazib berish", 0.17, "Yetkazib berish xizmati", rnd.randint(3, 4))):
            for i in range(n):
                h0 = open_h + i * ((23 - open_h) // n)
                add("in", revenue * sh / n * rnd.uniform(0.8, 1.2), cat, note, ts(h0, h0 + 3))
        if rnd.random() < 0.18:
            add("in", revenue * rnd.uniform(0.15, 0.35), "Korporativ buyurtma",
                rnd.choice(["Ofis tushligi", "Tadbir uchun buyurtma", "Banket", "Korporativ set"]), ts(11, 16))
        # chiqimlar
        add("out", revenue * rnd.uniform(0.27, 0.34) * (1.25 if b.get("slump") and days_ago <= 9 else 1),
            "Mahsulot xaridi", rnd.choice(["Go'sht va tovuq", "Un, pishloq, sabzavot", "Ichimliklar",
                                           "Ziravorlar va souslar", "Kunlik xarid"]), ts(7, 11))
        if rnd.random() < 0.35:
            add("out", revenue * rnd.uniform(0.02, 0.04), "Qadoqlash", "Qutilar va paketlar", ts(9, 18))
        if day.weekday() == 0:
            add("out", revenue * rnd.uniform(0.25, 0.45), "Marketing",
                rnd.choice(["Instagram reklama", "Telegram kanal reklama", "Bloger bilan hamkorlik", "Banner"]), ts(10, 17))
        if day.day == 1:
            add("out", b["base"] * 4.2, "Ijara", "Oylik ijara to'lovi", ts(10, 12))
        if day.day == 10:
            add("out", b["base"] * rnd.uniform(0.9, 1.3), "Kommunal", "Elektr, gaz, suv", ts(10, 15))
        if day.day == 5:
            add("out", b["staff"] * 1_450_000, "Ish haqi", "Avans", ts(17, 19))
        if day.day == 20:
            add("out", b["staff"] * 2_600_000, "Ish haqi", "Oylik maosh", ts(17, 19))
        if day.day == 15:
            add("out", revenue * rnd.uniform(1.6, 2.2), "Soliq", "Aylanma soliq", ts(10, 13))
        if rnd.random() < 0.05 or (b.get("slump") and days_ago == 4):
            add("out", b["base"] * rnd.uniform(0.6, 1.4) * (2.2 if b.get("slump") else 1), "Jihoz va ta'mir",
                rnd.choice(["Pech ta'miri", "Muzlatgich ta'miri", "Yangi kofe-mashina", "Konditsioner xizmati"]), ts(10, 18))
        return out

    def _rebuild(self):
        n = now()
        today = n.date()
        cut = n.isoformat(timespec="seconds")
        base, pending = [], []
        for b in self.data["branches"]:
            for d in range(89, -1, -1):
                day = (n - timedelta(days=d)).replace(hour=0, minute=0, second=0, microsecond=0)
                for t in self._gen_day(b, day, today):
                    (pending if d == 0 and t["ts"] > cut else base).append(t)
        with self.lock:
            self.data["tx"] = sorted(base + self.extra, key=lambda t: t["ts"])
            self._pending = sorted(pending, key=lambda t: t["ts"])
            self._base_date = today

    def tick(self):
        """Vaqti kelgan bugungi kassa amallarini chiqaradi; yangi kun boshlansa tarixni qayta quradi."""
        n = now()
        if n.date() != self._base_date:
            self._rebuild()
            return
        if not self._pending:
            return
        cut = n.isoformat(timespec="seconds")
        if self._pending[0]["ts"] > cut:
            return
        out = []
        with self.lock:
            while self._pending and self._pending[0]["ts"] <= cut:
                t = self._pending.pop(0)
                self.data["tx"].append(t)
                out.append(t)
        if not SERVERLESS:
            for t in out:
                bus.publish({"type": "tx", "tx": t})

    # --- o'qish
    def branches(self) -> list[dict]:
        return self.data["branches"]

    def branch(self, bid: str) -> dict | None:
        return next((b for b in self.data["branches"] if b["id"] == bid), None)

    def tx(self) -> list[dict]:
        if self._pending and self._pending[0]["ts"] <= now().isoformat(timespec="seconds") or now().date() != self._base_date:
            self.tick()
        return self.data["tx"]

    def since(self, ts: str, limit: int = 50) -> list[dict]:
        """ts dan keyingi amallar (polling uchun)."""
        out = []
        for t in reversed(self.tx()):
            if t["ts"] <= ts:
                break
            out.append(t)
            if len(out) >= limit:
                break
        return out[::-1]

    # --- yozish
    def add_tx(self, branch_id: str, typ: str, amount: int, category: str, note: str = "",
               source: str = "web", by: str = "Admin", ts: datetime | None = None) -> dict:
        b = self.branch(branch_id)
        if not b:
            raise ValueError("Filial topilmadi")
        if typ not in ("in", "out"):
            raise ValueError("Tur noto'g'ri")
        amount = int(amount)
        if amount <= 0 or amount > 10_000_000_000:
            raise ValueError("Summa noto'g'ri")
        cats = INCOME_CATS if typ == "in" else EXPENSE_CATS
        if category not in cats:
            category = category if category else ("Kassa savdosi" if typ == "in" else "Boshqa")
        t = {"id": uuid.uuid4().hex[:12], "branch_id": branch_id, "type": typ, "amount": amount,
             "category": category[:40], "note": (note or "")[:160], "ts": (ts or now()).isoformat(timespec="seconds"),
             "source": source, "by": (by or "")[:60]}
        if self.kv:
            kv.pipeline(["RPUSH", self._kv_key("tx"), json.dumps(t, ensure_ascii=False)], ["INCR", self._kv_key("ver")])
        with self.lock:
            self.extra.append(t)
            self._ids.add(t["id"])
            self.data["tx"].append(t)
        self.save_soon()
        bus.publish({"type": "tx", "tx": t})
        return t

    # --- meta
    def set_meta(self, key: str, val):
        with self.lock:
            self.data["meta"][key] = val
        if self.kv:
            kv.pipeline(["SET", self._kv_key("meta"), json.dumps(self.data["meta"], ensure_ascii=False)], ["INCR", self._kv_key("ver")])
        self.save_soon()

    # --- bot suhbat holati (serverless'da so'rovlar orasida saqlanadi)
    def get_chat(self, cid) -> dict:
        if self.kv:
            raw = kv.cmd("GET", self._kv_key(f"chat:{cid}"))
            return json.loads(raw) if raw else {}
        return dict(self._chats.get(str(cid), {}))

    def set_chat(self, cid, st: dict):
        if self.kv:
            kv.cmd("SET", self._kv_key(f"chat:{cid}"), json.dumps(st, ensure_ascii=False), "EX", 7 * 86400)
            return
        self._chats[str(cid)] = st
        self.save_soon()

    # --- foydalanuvchilar (Telegram)
    def users(self) -> dict:
        return self.data["users"]

    def user(self, uid) -> dict | None:
        return self.data["users"].get(str(uid))

    def upsert_user(self, uid, **fields) -> dict:
        with self.lock:
            u = self.data["users"].setdefault(str(uid), {"id": int(uid), "role": "pending", "notify": "all",
                                                         "joined": now().isoformat(timespec="seconds")})
            u.update(fields)
        if self.kv:
            kv.pipeline(["HSET", self._kv_key("users"), str(uid), json.dumps(u, ensure_ascii=False)], ["INCR", self._kv_key("ver")])
        self.save_soon()
        return u

    def approved_users(self) -> list[dict]:
        return [u for u in self.data["users"].values() if u.get("role") in ("owner", "admin")]

    def has_owner(self) -> bool:
        return any(u.get("role") == "owner" for u in self.data["users"].values())


store = Store()


# ---------------------------------------------------------------- jonli demo kassa oqimi
def demo_live_loop(interval: int):
    if interval <= 0:
        return
    rnd = random.Random()
    while True:
        time.sleep(interval * rnd.uniform(0.6, 1.4))
        h = now().hour
        if 3 <= h < 7:
            continue
        b = rnd.choice(store.branches())
        if rnd.random() < 0.84:
            cat = rnd.choices(INCOME_CATS, weights=[55, 25, 17, 3])[0]
            amount = b["base"] * rnd.uniform(0.012, 0.05) * (6 if cat == "Korporativ buyurtma" else 1)
            note = {"Kassa savdosi": rnd.choice(["Chek #%d" % rnd.randint(1000, 9999), "Zal buyurtmasi", "Olib ketish"]),
                    "Click / Payme": rnd.choice(["Click to'lovi", "Payme to'lovi", "Uzum to'lovi"]),
                    "Yetkazib berish": rnd.choice(["Yandex Eda", "Uzum Tezkor", "O'z kuryerimiz"]),
                    "Korporativ buyurtma": "Ofis uchun set"}[cat]
            store.add_tx(b["id"], "in", r1000(amount), cat, note, source="kassa", by="Kassa tizimi")
        else:
            cat = rnd.choice(["Mahsulot xaridi", "Qadoqlash", "Kommunal", "Jihoz va ta'mir"])
            amount = b["base"] * rnd.uniform(0.02, 0.09)
            store.add_tx(b["id"], "out", r1000(amount), cat, rnd.choice(["Ta'minotchi to'lovi", "Naqd xarid", "Kichik xarajat"]),
                         source="kassa", by="Kassa tizimi")
