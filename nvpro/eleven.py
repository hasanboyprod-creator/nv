"""NVPRO — ElevenLabs Conversational AI "call centre" integratsiyasi.

* Agentni avtomatik yaratadi (yoki mavjudini yangilaydi): uz / ru / en, jonli ovoz.
* Agent jonli ma'lumotni NVPRO serveridan oladi: webhook tool → /api/agent-tool (maxfiy kalit bilan).
* Ilovadagi 📞 tugma uchun bir martalik signed URL beradi (agent ochiq emas — faqat server orqali).
* Tunnel manzili har ishga tushganda o'zgarsa — tool URL avtomatik yangilanadi.
"""
import hashlib
import hmac
import json
import os
import re
import threading
import urllib.parse
import urllib.request

from .config import ROOT, SESSION_SECRET, SSL_CTX, env, webapp_https

API = "https://api.elevenlabs.io"
KEY = env("ELEVENLABS_API_KEY")
TOOL_SECRET = env("AGENT_TOOL_SECRET") or hmac.new(SESSION_SECRET.encode(), b"eleven-tool", hashlib.sha256).hexdigest()[:40]
VOICE_ID = env("ELEVENLABS_VOICE_ID", "cjVigY5qzO86Huf0OWal")
LLM = env("ELEVENLABS_LLM", "gemini-2.5-flash")
TTS_MODEL = env("ELEVENLABS_TTS_MODEL", "eleven_v4_turbo")
NAME = "NVPRO Call Centre"
TOOL_NAME = "nvpro_live_data"

state = {"agent_id": env("ELEVENLABS_AGENT_ID"), "tool_id": env("ELEVENLABS_TOOL_ID"), "ready": False, "error": ""}

FIRST = {
    "uz": "Assalomu alaykum! NVPRO call-markazi aloqada. Filiallaringiz bo'yicha qanday ma'lumot kerak?",
    "ru": "Здравствуйте! Колл-центр NVPRO на связи. Какая информация по филиалам вам нужна?",
    "en": "Hello! NVPRO call centre here. What would you like to know about your branches?",
}

PROMPT = """You are the NVPRO call centre — a live voice assistant for the owner of a restaurant chain
(NVBurger, NVPizza, NVCoffee, NVSushi, NVDoner branches in Uzbekistan).

LANGUAGE: Always answer in the language the caller speaks: Uzbek (Latin script), Russian or English.
If the caller switches language, switch too.

DATA: You have NO data of your own. For ANY question about revenue, expenses, profit, branches, plans,
staff, recent transactions or comparisons, FIRST call the tool `nvpro_live_data` with the caller's question
(in their words) and their language code (uz/ru/en). Base every number strictly on the tool result.
Never invent figures. If the tool fails, say the data is temporarily unavailable.

STYLE (this is a phone call):
- Short, natural spoken sentences; 1–3 sentences per turn, then offer more detail.
- Round numbers for speech: "12 million so'm", "15 percent". No markdown, lists, emoji or tables.
- Currency is Uzbek so'm (сум / UZS).
- Be proactive: if the data shows a risk (falling sales, high expenses), mention it briefly and give one concrete recommendation.
- Be warm and professional, like a top executive assistant."""


def enabled() -> bool:
    return bool(KEY)


def _api(method: str, path: str, body=None, timeout=30):
    req = urllib.request.Request(API + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"xi-api-key": KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:800]
    except Exception as e:  # tarmoq
        return 0, str(e)


def _save_env(key: str, val: str) -> None:
    os.environ[key] = val
    try:
        _write_env(key, val)
    except OSError:  # Vercel: fayl tizimi faqat o'qish uchun — env o'zgaruvchisini panelda qo'ying
        print(f"[eleven] {key}={val} — buni Vercel Environment Variables'ga qo'shing")


def _write_env(key: str, val: str) -> None:
    path = ROOT / ".env"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    line = f"{key}={val}"
    if re.search(rf"^{key}=.*$", text, re.M):
        text = re.sub(rf"^{key}=.*$", line, text, flags=re.M)
    else:
        text = text.rstrip("\n") + "\n" + line + "\n"
    path.write_text(text, encoding="utf-8")
    os.environ[key] = val


def _tool_config(base: str) -> dict:
    return {
        "type": "webhook",
        "name": TOOL_NAME,
        "description": "Returns LIVE NVPRO business data for all branches (today, 7 days, 30 days: income, expenses, "
                       "profit, margin, monthly plan, alerts, recent transactions) plus a direct answer to the question. "
                       "Call it for every business question.",
        "response_timeout_secs": 10,
        "api_schema": {
            "url": f"{base}/api/agent-tool",
            "method": "GET",
            "query_params_schema": {
                "properties": {
                    "q": {"type": "string", "description": "The caller's question, verbatim, in their language"},
                    "lang": {"type": "string", "description": "Caller language code: uz, ru or en"},
                },
                "required": ["q"],
            },
            "request_headers": {"X-Agent-Secret": TOOL_SECRET},
        },
    }


def _agent_body() -> dict:
    presets = {L: {"overrides": {"agent": {"first_message": FIRST[L], "language": L}}} for L in ("ru", "en")}
    return {
        "name": NAME,
        "conversation_config": {
            "agent": {
                "first_message": FIRST["uz"],
                "language": "uz",
                "prompt": {"prompt": PROMPT, "llm": LLM, "temperature": 0.3, "tool_ids": [state["tool_id"]],
                           "built_in_tools": {"language_detection": {"name": "language_detection", "params": {"system_tool_type": "language_detection"}},
                                              "end_call": {"name": "end_call", "params": {"system_tool_type": "end_call"}}}},
            },
            "language_presets": presets,
            "tts": {"model_id": TTS_MODEL, "voice_id": VOICE_ID, "agent_output_audio_format": "pcm_16000"},
            "asr": {"user_input_audio_format": "pcm_16000",
                    "keywords": ["NVPRO", "NVBurger", "NVPizza", "NVCoffee", "NVSushi", "NVDoner", "Chilonzor", "Yunusobod",
                                 "Mirzo Ulug'bek", "Sergeli", "Mirobod", "Samarqand", "filial", "kirim", "chiqim", "foyda"]},
        },
        "platform_settings": {"auth": {"enable_auth": True},
                              "overrides": {"conversation_config_override": {"agent": {"language": True, "first_message": True}}}},
    }


def sync(verbose: bool = True) -> bool:
    """Tool + agentni yaratadi yoki yangilaydi. Server ishga tushganda fon oqimida chaqiriladi."""
    if not KEY:
        return False
    base = webapp_https()
    if not base:
        state["error"] = "WEBAPP_URL https emas — agent serverga ulana olmaydi"
        if verbose:
            print("[eleven]", state["error"])
        return False
    cfg = _tool_config(base)
    # 1) tool
    if state["tool_id"]:
        st, res = _api("PATCH", f"/v1/convai/tools/{state['tool_id']}", {"tool_config": cfg})
        if st == 404:
            state["tool_id"] = ""
        elif st != 200:
            state["error"] = f"tool yangilanmadi: {st} {res}"
            print("[eleven]", state["error"])
            return False
    if not state["tool_id"]:
        st, res = _api("POST", "/v1/convai/tools", {"tool_config": cfg})
        if st != 200:
            state["error"] = f"tool yaratilmadi: {st} {res}"
            print("[eleven]", state["error"])
            return False
        state["tool_id"] = res["id"]
        _save_env("ELEVENLABS_TOOL_ID", state["tool_id"])
    # 2) agent
    body = _agent_body()
    if state["agent_id"]:
        st, res = _api("PATCH", f"/v1/convai/agents/{state['agent_id']}", body)
        if st == 404:
            state["agent_id"] = ""
        elif st != 200:
            state["error"] = f"agent yangilanmadi: {st} {res}"
            print("[eleven]", state["error"])
            return False
    if not state["agent_id"]:
        st, res = _api("POST", "/v1/convai/agents/create", body)
        if st != 200:
            state["error"] = f"agent yaratilmadi: {st} {res}"
            print("[eleven]", state["error"])
            return False
        state["agent_id"] = res["agent_id"]
        _save_env("ELEVENLABS_AGENT_ID", state["agent_id"])
    state["ready"], state["error"] = True, ""
    if verbose:
        print(f"[eleven] call-markaz tayyor · agent {state['agent_id']} · tool → {base}/api/agent-tool")
    return True


def start() -> None:
    if KEY:
        threading.Thread(target=sync, daemon=True).start()


def signed_url() -> tuple[str, str]:
    if not state["agent_id"]:
        return "", state["error"] or "call-markaz sozlanmagan"
    st, res = _api("GET", "/v1/convai/conversation/get-signed-url?agent_id=" + urllib.parse.quote(state["agent_id"]), timeout=10)
    if st == 200 and isinstance(res, dict) and res.get("signed_url"):
        return res["signed_url"], ""
    return "", f"signed url: {st} {res if isinstance(res, str) else ''}"[:300]


def check_secret(given: str) -> bool:
    return bool(given) and hmac.compare_digest(given, TOOL_SECRET)


def tool_answer(q: str, lang: str = "uz") -> dict:
    from . import agent
    from .i18n import norm_lang
    L = agent.detect_lang(q, norm_lang(lang))
    direct = agent.fast_answer(q, L) or ""
    direct = re.sub(r"[*_`#>]+", "", direct)
    return {"lang": L, "direct_answer": direct, "live_data": agent.context_block(),
            "note": "Figures are in Uzbek so'm. 'mln' = million, 'mlrd' = billion."}
