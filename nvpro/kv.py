"""NVPRO — Upstash Redis REST mijozi (Vercel Storage → Upstash). Faqat standart kutubxona."""
import json
import urllib.request

from .config import KV_URL, KV_TOKEN, SSL_CTX


def enabled() -> bool:
    return bool(KV_URL and KV_TOKEN)


def pipeline(*cmds):
    """Bir nechta buyruqni bitta HTTP so'rovda bajaradi. Natijalar ro'yxati qaytadi."""
    req = urllib.request.Request(KV_URL + "/pipeline", method="POST",
                                 data=json.dumps([[str(x) for x in c] for c in cmds]).encode(),
                                 headers={"Authorization": "Bearer " + KV_TOKEN, "Content-Type": "application/json"})
    ctx = SSL_CTX if KV_URL.startswith("https") else None
    with urllib.request.urlopen(req, context=ctx, timeout=10) as r:
        out = json.loads(r.read())
    res = []
    for item in out:
        if "error" in item:
            raise RuntimeError("KV: " + str(item["error"]))
        res.append(item.get("result"))
    return res


def cmd(*args):
    return pipeline(args)[0]
