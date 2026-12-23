#!/usr/bin/env python3
"""NVPRO → Vercel deploy (Node/CLI shart emas — Vercel REST API, faqat Python standart kutubxonasi).

    VERCEL_TOKEN=xxxx python3 deploy/vercel_deploy.py            # production deploy
    VERCEL_TOKEN=xxxx python3 deploy/vercel_deploy.py --env-only # faqat env o'zgaruvchilarini yangilash

Ixtiyoriy: VERCEL_TEAM_ID (jamoa hisobi), VERCEL_PROJECT (nom, standart "nvpro").
Token: https://vercel.com/account/tokens
"""
import hashlib
import json
import os
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKEN = os.environ.get("VERCEL_TOKEN", "").strip()
TEAM = os.environ.get("VERCEL_TEAM_ID", "").strip()
PROJECT = os.environ.get("VERCEL_PROJECT", "nvpro").strip()
CTX = ssl.create_default_context()
if CTX.cert_store_stats().get("x509_ca", 0) == 0 and Path("/etc/ssl/cert.pem").exists():
    CTX.load_verify_locations(cafile="/etc/ssl/cert.pem")

# Vercel'ga yuboriladigan env o'zgaruvchilari (.env dan)
ENV_KEYS = ["TELEGRAM_BOT_TOKEN", "GEMINI_API_KEY", "GEMINI_MODEL", "GEMINI_FALLBACK_MODELS", "ADMIN_PIN", "ACCESS_CODE",
            "SESSION_SECRET", "DAILY_REPORT_HOUR", "ELEVENLABS_API_KEY", "ELEVENLABS_AGENT_ID", "ELEVENLABS_TOOL_ID",
            "ELEVENLABS_VOICE_ID", "ELEVENLABS_LLM", "ELEVENLABS_TTS_MODEL", "OWNER_ID", "CRON_SECRET", "WEBAPP_URL"]
INCLUDE = ["api", "nvpro", "public", "vercel.json", "requirements.txt"]
SKIP = {"__pycache__", ".DS_Store"}


def q(path: str) -> str:
    if TEAM:
        path += ("&" if "?" in path else "?") + "teamId=" + urllib.parse.quote(TEAM)
    return "https://api.vercel.com" + path


def call(method, path, body=None, raw=None, headers=None):
    h = {"Authorization": "Bearer " + TOKEN, **(headers or {})}
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(q(path), data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=120) as r:
            t = r.read()
            return r.status, (json.loads(t) if t else {})
    except urllib.error.HTTPError as e:
        t = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(t)
        except Exception:
            return e.code, {"error": {"message": t[:400]}}


def read_env() -> dict:
    out = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def owner_id() -> str:
    try:
        d = json.loads((ROOT / "data" / "db.json").read_text(encoding="utf-8"))
        return next((k for k, u in d.get("users", {}).items() if u.get("role") == "owner"), "")
    except Exception:
        return ""


def ensure_project():
    st, res = call("GET", f"/v9/projects/{PROJECT}")
    if st == 200:
        return res
    st, res = call("POST", "/v11/projects", {"name": PROJECT, "framework": None})
    if st not in (200, 201):
        sys.exit(f"✗ Loyiha yaratilmadi: {st} {res}")
    print(f"✓ Vercel loyihasi yaratildi: {PROJECT}")
    return res


def push_env(env: dict):
    vals = {k: env[k] for k in ENV_KEYS if env.get(k)}
    vals.setdefault("OWNER_ID", owner_id())
    vals.setdefault("CRON_SECRET", secrets.token_hex(24))
    if not vals.get("WEBAPP_URL", "").startswith("https://") or "trycloudflare.com" in vals.get("WEBAPP_URL", ""):
        vals.pop("WEBAPP_URL", None)  # Vercel production domeni avtomatik olinadi
    vals = {k: v for k, v in vals.items() if v}
    # CRON_SECRET allaqachon bo'lsa — almashtirmaymiz
    st, cur = call("GET", f"/v9/projects/{PROJECT}/env")
    have = {e["key"] for e in cur.get("envs", [])} if st == 200 else set()
    if "CRON_SECRET" in have and "CRON_SECRET" not in env:
        vals.pop("CRON_SECRET", None)
    body = [{"key": k, "value": v, "type": "encrypted", "target": ["production", "preview"]} for k, v in vals.items()]
    st, res = call("POST", f"/v10/projects/{PROJECT}/env?upsert=true", body)
    if st not in (200, 201):
        sys.exit(f"✗ Env yuklanmadi: {st} {res}")
    print(f"✓ {len(body)} ta env o'zgaruvchisi yangilandi: {', '.join(sorted(vals))}")
    kv_ok = any(k in have for k in ("KV_REST_API_URL", "UPSTASH_REDIS_REST_URL"))
    if not kv_ok:
        print("⚠️  Redis ulanmagan! Vercel → loyiha → Storage → Upstash (Redis) → Create & Connect.\n"
              "   Busiz ma'lumotlar (foydalanuvchilar, qo'lda kiritilgan amallar) saqlanmaydi. Ulagach skriptni qayta ishga tushiring.")
    return kv_ok


def collect():
    files = []
    for item in INCLUDE:
        p = ROOT / item
        paths = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file())
        for f in paths:
            if any(part in SKIP for part in f.parts) or f.suffix == ".pyc":
                continue
            files.append(f)
    return files


def upload(files):
    out = []
    for f in files:
        data = f.read_bytes()
        sha = hashlib.sha1(data).hexdigest()
        st, res = call("POST", "/v2/files", raw=data, headers={"Content-Type": "application/octet-stream",
                                                               "x-vercel-digest": sha, "Content-Length": str(len(data))})
        if st not in (200, 201):
            sys.exit(f"✗ Fayl yuklanmadi {f}: {st} {res}")
        out.append({"file": str(f.relative_to(ROOT)).replace(os.sep, "/"), "sha": sha, "size": len(data)})
    print(f"✓ {len(out)} ta fayl yuklandi")
    return out


def deploy(manifest):
    body = {"name": PROJECT, "project": PROJECT, "target": "production", "files": manifest,
            "projectSettings": {"framework": None, "buildCommand": "", "outputDirectory": "public", "installCommand": ""}}
    st, res = call("POST", "/v13/deployments?skipAutoDetectionConfirmation=1", body)
    if st not in (200, 201):
        sys.exit(f"✗ Deploy xatosi: {st} {res}")
    did = res["id"]
    print(f"… deploy boshlandi: https://{res.get('url')}")
    for _ in range(120):
        time.sleep(3)
        st, d = call("GET", f"/v13/deployments/{did}")
        state = d.get("readyState") or d.get("status")
        if state in ("READY", "ERROR", "CANCELED"):
            break
    if state != "READY":
        sys.exit(f"✗ Deploy holati: {state} — Vercel panelidagi Build Logs'ni ko'ring")
    st, p = call("GET", f"/v9/projects/{PROJECT}")
    alias = next((a for a in (d.get("alias") or []) if a.endswith(".vercel.app")), None) or d.get("url")
    return alias


def main():
    if not TOKEN:
        sys.exit("VERCEL_TOKEN kerak: https://vercel.com/account/tokens")
    env = read_env()
    ensure_project()
    kv_ok = push_env(env)
    if "--env-only" in sys.argv:
        return
    url = deploy(upload(collect()))
    print(f"\n✓ NVPRO Vercel'da: https://{url}")
    # birinchi so'rov — webhook va call-markazni avtomatik sozlaydi
    try:
        with urllib.request.urlopen(f"https://{url}/api/setup?pin={urllib.parse.quote(env.get('ADMIN_PIN', ''))}",
                                    context=CTX, timeout=60) as r:
            print("✓ Sozlash:", r.read().decode()[:400])
    except Exception as e:
        print("⚠️ Sozlash so'rovi:", e)
    if not kv_ok:
        print("⚠️ Eslatma: Upstash Redis'ni ulang va skriptni qayta ishga tushiring.")


if __name__ == "__main__":
    main()
