"""NVPRO ovoz moduli: nutqni matnga (Gemini audio) va matnni nutqqa (Gemini TTS) aylantirish."""
import base64
import json
import re
import struct
import threading
import urllib.error
import urllib.request
from collections import OrderedDict

from .config import GEMINI_KEY, GEMINI_MODEL, GEMINI_FALLBACKS, SSL_CTX, env
from .store import store
from .i18n import tr

TTS_MODELS = [m.strip() for m in env("GEMINI_TTS_MODELS", "gemini-3.8-flash-lite-tts,gemini-3.8-flash-tts,gemini-3.1-flash-tts-preview").split(",") if m.strip()]
TTS_VOICE = env("GEMINI_TTS_VOICE", "Kore")

_tts_cache: "OrderedDict[str, bytes]" = OrderedDict()
_lock = threading.Lock()


def _post(model: str, body: dict, timeout: int = 45) -> dict:
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
        return json.loads(r.read())


def _vocab() -> str:
    names = []
    for b in store.branches():
        names += [b["name"], b["short"], b["manager"]]
    return ", ".join(names)


# ---------------------------------------------------------------- nutq → matn
def transcribe(audio: bytes, mime: str = "audio/wav") -> str:
    if not GEMINI_KEY or not audio:
        return ""
    mime = mime.split(";")[0] or "audio/wav"
    prompt = ("Bu audio — restoran tarmog'i egasining ovozli savoli (asosan o'zbek tilida, ba'zan rus tilida). "
              "Uni so'zma-so'z, to'g'ri imlo bilan matnga aylantir. Faqat matnni qaytar, izoh yozma. "
              f"Imlo uchun yordamchi nomlar (faqat audioda aniq aytilgan bo'lsa ishlat): {_vocab()}. "
              "MUHIM: hech narsa to'qib chiqarma. Agar audioda aniq inson nutqi bo'lmasa (jimlik, shovqin, signal, musiqa) — "
              "faqat bitta belgi qaytar: -")
    body = {"contents": [{"role": "user", "parts": [
        {"inline_data": {"mime_type": mime, "data": base64.b64encode(audio).decode()}}, {"text": prompt}]}],
        "generationConfig": {"temperature": 0, "maxOutputTokens": 300, "thinkingConfig": {"thinkingLevel": "minimal"}}}
    for model in [GEMINI_MODEL] + GEMINI_FALLBACKS:
        b = body
        if model.startswith("gemini-2"):
            b = {**body, "generationConfig": {**body["generationConfig"], "thinkingConfig": {"thinkingBudget": 0}}}
        try:
            d = _post(model, b)
            parts = d.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            txt = " ".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            txt = txt.strip('"« »')
            return "" if len(txt.strip("-–—. []")) < 2 else txt
        except Exception as e:
            print(f"[voice] transcribe {model}: {e}")
    return ""


# ---------------------------------------------------------------- matn → nutq
def speech_text(md: str, limit: int = 700, lang: str = "uz") -> str:
    """Markdown/emoji'larni olib tashlab, ovozda o'qish uchun tabiiy matn tayyorlaydi."""
    t = md
    t = re.sub(r"▲\s*([\d.,]+)%", lambda m: f"({m.group(1)} {tr('v_up', lang)})", t)
    t = re.sub(r"▼\s*([\d.,]+)%", lambda m: f"({m.group(1)} {tr('v_down', lang)})", t)
    units = [(tr("mlrd", lang), tr("v_bn", lang)), (tr("mln", lang), tr("v_mn", lang)), (tr("ming", lang), tr("v_k", lang))]
    for short, word in units:
        t = re.sub(r"(\d(?:[.,]\d+)?)\s*" + re.escape(short) + r"(?![\w])", lambda m, w=word: f"{m.group(1)} {w}", t)
    if lang == "en":
        t = t.replace("UZS", "sum")
    t = t.replace("%", " " + tr("v_pct", lang)).replace("·", ",").replace("—", ",").replace("–", ",")
    t = re.sub(r"[*_`#>]", "", t)
    t = re.sub(r"^\s*(?:[•\-▫️]|\d+[.)])\s*", "", t, flags=re.M)
    t = re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F\u200d]", "", t)
    t = re.sub(r"(\d) (\d{3})", r"\1\2", t)
    t = re.sub(r"(\d) (\d{3})", r"\1\2", t)
    t = re.sub(r"(?<![\w])-(\d)", lambda m: f"{tr('v_minus', lang)} {m.group(1)}", t)
    t = re.sub(r"\n+", ". ", t)
    t = re.sub(r"\s+([,.:;!?])", r"\1", t)
    t = re.sub(r":\.", ":", t)
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"\s*([.,!?])(\s*[.,])+", r"\1", t).strip(" .,")
    if len(t) > limit:
        cut = t[:limit]
        t = cut[: max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "), 200) + 1]
    return t


def split_chunks(text: str, first: int = 110, size: int = 260) -> list[str]:
    """Birinchi bo'lak qisqa — ovoz tezroq boshlanadi; qolganlari parallel tayyorlanadi."""
    sents = re.split(r"(?<=[.!?])\s+", text)
    out, cur = [], ""
    for s in sents:
        lim = first if not out else size
        if cur and len(cur) + len(s) > lim:
            out.append(cur.strip())
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        out.append(cur.strip())
    return [c for c in out if c]


def _wav_from_pcm(pcm: bytes, rate: int = 24000) -> bytes:
    hdr = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    return hdr + b"data" + struct.pack("<I", len(pcm)) + pcm


def tts(text: str, lang: str = "uz") -> bytes | None:
    text = (text or "").strip()[:900]
    if not text or not GEMINI_KEY:
        return None
    key = lang + "|" + text
    with _lock:
        if key in _tts_cache:
            _tts_cache.move_to_end(key)
            return _tts_cache[key]
    body = {"contents": [{"parts": [{"text": tr("v_tts", lang) + "\n" + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": TTS_VOICE}}}}}
    for model in TTS_MODELS:
        try:
            d = _post(model, body, timeout=60)
            p = d["candidates"][0]["content"]["parts"][0]["inlineData"]
            raw = base64.b64decode(p["data"])
            mt = p.get("mimeType", "").lower()
            if "wav" not in mt and not raw.startswith(b"RIFF"):
                m = re.search(r"rate=(\d+)", mt)
                raw = _wav_from_pcm(raw, int(m.group(1)) if m else 24000)
            with _lock:
                _tts_cache[key] = raw
                while len(_tts_cache) > 120:
                    _tts_cache.popitem(last=False)
            return raw
        except Exception as e:
            print(f"[voice] tts {model}: {e}")
    return None


def greeting(lang: str = "uz") -> str:
    return tr("v_greet", lang)


def warmup():
    def run():
        for L in ("uz", "ru", "en"):
            tts(greeting(L), L)
    threading.Thread(target=run, daemon=True).start()
