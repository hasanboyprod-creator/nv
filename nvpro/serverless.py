"""NVPRO — Vercel (serverless) uchun yordamchilar: bir martalik sozlash (webhook, call-markaz) va ulanishlar."""
import json
import threading

from . import bot, eleven, kv
from .config import BOT_TOKEN, KV_PREFIX, SERVERLESS, webapp_https
from .store import bus, store

SETUP_VERSION = "2"  # kod o'zgarsa oshiriladi → webhook/agent qayta sozlanadi
_lock = threading.Lock()
_done = {"key": None}


def attach():
    """Bot bildirishnomalarini ulash (serverless'da listener sinxron chaqiriladi)."""
    if BOT_TOKEN and bot.on_event not in bus.listeners:
        bus.listeners.append(bot.on_event)


def run_setup() -> dict:
    res = {"webapp": webapp_https()}
    if BOT_TOKEN:
        res["bot"] = bot.setup(webhook=True)
    if eleven.enabled():
        res["eleven"] = eleven.sync(verbose=False)
        res["eleven_error"] = eleven.state.get("error", "")
    return res


def ensure_setup():
    """Yangi deploy (yoki yangi domen)dan keyingi birinchi so'rovda bir marta avtomatik sozlaydi."""
    if not SERVERLESS:
        return
    url = webapp_https()
    if not url:
        return
    key = f"{url}|{SETUP_VERSION}"
    if _done["key"] == key:
        return
    with _lock:
        if _done["key"] == key:
            return
        try:
            if kv.enabled():
                cur = kv.cmd("GET", f"{KV_PREFIX}:setup")
                if cur != key:
                    print("[setup]", json.dumps(run_setup(), ensure_ascii=False))
                    kv.cmd("SET", f"{KV_PREFIX}:setup", key)
                elif eleven.enabled() and not eleven.state["ready"]:
                    eleven.state["ready"] = bool(eleven.state["agent_id"])
            else:
                print("[setup]", json.dumps(run_setup(), ensure_ascii=False))
            _done["key"] = key
        except Exception as e:
            print(f"[setup] xato: {e}")
