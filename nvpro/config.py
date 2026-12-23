"""NVPRO — konfiguratsiya (.env fayldan o'qiladi, tashqi kutubxonasiz)."""
import os
from datetime import timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT / "public"
DATA_DIR = ROOT / "data"
DB_FILE = DATA_DIR / "db.json"

TZ = timezone(timedelta(hours=5), "Asia/Tashkent")


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), val)


_load_env(ROOT / ".env")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
GEMINI_KEY = env("GEMINI_API_KEY")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-3.1-flash-lite")
GEMINI_FALLBACKS = [m.strip() for m in env("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-2.5-flash-lite").split(",") if m.strip()]

ADMIN_PIN = env("ADMIN_PIN", "123456")
ACCESS_CODE = env("ACCESS_CODE")
SESSION_SECRET = env("SESSION_SECRET", "nvpro-dev-secret")
OWNER_ID = env("OWNER_ID")

HOST = env("HOST", "0.0.0.0")
PORT = int(env("PORT", "8080") or 8080)
WEBAPP_URL = env("WEBAPP_URL").rstrip("/")

DEMO_LIVE_INTERVAL = int(env("DEMO_LIVE_INTERVAL", "35") or 0)
DAILY_REPORT_HOUR = int(env("DAILY_REPORT_HOUR", "21") or 21)


# ---- Vercel (serverless) rejimi
SERVERLESS = bool(os.environ.get("VERCEL")) or env("SERVERLESS") == "1"
KV_URL = (env("KV_REST_API_URL") or env("UPSTASH_REDIS_REST_URL")).rstrip("/")
KV_TOKEN = env("KV_REST_API_TOKEN") or env("UPSTASH_REDIS_REST_TOKEN")
KV_PREFIX = env("KV_PREFIX", "nv")
CRON_SECRET = env("CRON_SECRET")
if SERVERLESS:
    DATA_DIR = Path("/tmp/nvpro")
    DB_FILE = DATA_DIR / "db.json"


def webapp_https() -> str:
    """Telegram faqat HTTPS manzilni mini app sifatida qabul qiladi.
    Vercel'da WEBAPP_URL berilmasa — loyihaning doimiy production domeni olinadi."""
    url = os.environ.get("WEBAPP_URL", WEBAPP_URL).strip().rstrip("/")
    if not url.startswith("https://"):
        host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL") or ""
        url = f"https://{host}" if host else ""
    return url if url.startswith("https://") else ""


def _ssl_context():
    """macOS'dagi python.org Python'da sertifikatlar bo'lmasligi mumkin — tizim to'plamini ulaymiz."""
    import ssl
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) == 0:
        for path in ("/etc/ssl/cert.pem", "/usr/local/etc/openssl/cert.pem", "/opt/homebrew/etc/openssl@3/cert.pem",
                     "/etc/ssl/certs/ca-certificates.crt"):
            if Path(path).exists():
                ctx.load_verify_locations(cafile=path)
                break
        else:
            try:
                import certifi  # type: ignore
                ctx.load_verify_locations(cafile=certifi.where())
            except Exception:
                pass
    return ctx


SSL_CTX = _ssl_context()
