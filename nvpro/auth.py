"""NVPRO — autentifikatsiya: web PIN kodi va Telegram Mini App initData tekshiruvi."""
import hashlib
import hmac
import json
import time
import urllib.parse

from .config import BOT_TOKEN, ADMIN_PIN
from .store import store

_fails: dict[str, list[float]] = {}
_global_fails: list[float] = []


def pin_login(pin: str, ip: str) -> tuple[str | None, str]:
    now = time.time()
    hist = [t for t in _fails.get(ip, []) if now - t < 300]
    _fails[ip] = hist
    _global_fails[:] = [t for t in _global_fails if now - t < 600]
    # IP bo'yicha va umumiy (IP soxtalashtirishga qarshi) cheklov
    if len(hist) >= 5 or len(_global_fails) >= 25:
        return None, "Juda ko'p urinish. Birozdan so'ng qayta urinib ko'ring."
    if not hmac.compare_digest(str(pin or ""), ADMIN_PIN):
        hist.append(now)
        _global_fails.append(now)
        return None, "PIN kod noto'g'ri"
    return store.new_session("web-admin"), ""


def verify_init_data(init_data: str, max_age: int = 86400) -> dict | None:
    """Telegram WebApp initData imzosini tekshiradi (rasmiy algoritm)."""
    if not init_data or not BOT_TOKEN:
        return None
    pairs = dict(urllib.parse.parse_qsl(init_data, keep_blank_values=True))
    their = pairs.pop("hash", "")
    # "signature" maydoni ham data_check_string tarkibida qoladi (faqat hash olib tashlanadi)
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, their):
        return None
    try:
        if time.time() - int(pairs.get("auth_date", "0")) > max_age:
            return None
        return json.loads(pairs.get("user", "{}"))
    except Exception:
        return None


def tg_login(init_data: str) -> tuple[str | None, str, dict | None]:
    user = verify_init_data(init_data)
    if not user:
        return None, "Telegram imzosi tasdiqlanmadi", None
    u = store.user(user.get("id"))
    if not u or u.get("role") not in ("owner", "admin"):
        return None, "Sizda ruxsat yo'q. Avval botda /start bosing va egasi tasdiqlashini kuting.", user
    return store.new_session(f"tg:{user['id']}"), "", user


def check(token: str) -> bool:
    return store.session(token) is not None
