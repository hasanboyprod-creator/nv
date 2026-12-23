"""NVPRO web server — REST API, jonli SSE oqimi, AI streaming va statik fayllar (faqat standart kutubxona)."""
import gzip
import json
import mimetypes
import queue
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import analytics as A
from . import agent, auth, voice, eleven, bot, serverless
from .i18n import norm_lang, tr
from .config import PUBLIC_DIR, SERVERLESS, CRON_SECRET, ADMIN_PIN, webapp_https
from .store import store, bus, INCOME_CATS, EXPENSE_CATS, CAT_ICONS

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/manifest+json", ".webmanifest")


class Handler(BaseHTTPRequestHandler):
    server_version = "NVPRO/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # sokin log
        if "/api/" in (args[0] if args else "") and not str(args[1] if len(args) > 1 else "").startswith("2"):
            super().log_message(fmt, *args)

    # ------------------------------------------------ yordamchilar
    @property
    def path_only(self):
        p = urllib.parse.urlparse(self.path).path
        if p.startswith("/api/index"):  # Vercel rewrite: /api/(.*) → /api/index?__path=$1
            sub = self.query.get("__path")
            if sub is not None:
                return "/api/" + sub.lstrip("/")
        return p

    @property
    def query(self):
        return {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).items()}

    def prepare(self):
        """Serverless: bir martalik sozlash + boshqa nusxalardagi o'zgarishlarni olish."""
        if SERVERLESS:
            serverless.attach()
            serverless.ensure_setup()
            store.sync()

    def client_ip(self):
        return self.headers.get("X-Forwarded-For", self.client_address[0]).split(",")[0].strip()

    def token(self):
        h = self.headers.get("Authorization", "")
        if h.startswith("Bearer "):
            return h[7:]
        return self.query.get("token", "")

    def body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 6_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def send_json(self, obj, code=200):
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
        gz = "gzip" in self.headers.get("Accept-Encoding", "") and len(raw) > 1400
        if gz:
            raw = gzip.compress(raw, 5)
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def sse_start(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        self.close_connection = True

    def sse(self, obj) -> bool:
        try:
            self.wfile.write(f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode())
            self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, OSError):
            return False

    @property
    def lang(self) -> str:
        return norm_lang(self.query.get("lang") or self.headers.get("X-Lang") or "uz")

    def require(self) -> bool:
        if auth.check(self.token()):
            return True
        self.send_json({"error": "unauthorized"}, 401)
        return False

    # ------------------------------------------------ marshrutlar
    def do_GET(self):
        p = self.path_only
        try:
            if p.startswith("/api/"):
                return self.api_get(p)
            return self.static(p)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        p = self.path_only
        try:
            return self.api_post(p)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def api_get(self, p):
        q = self.query
        self.prepare()
        if p == "/api/cron/daily":  # Vercel Cron (har kuni 21:00 Toshkent)
            if CRON_SECRET and self.headers.get("Authorization", "") != f"Bearer {CRON_SECRET}":
                return self.send_json({"error": "forbidden"}, 403)
            return self.send_json({"sent": bot.send_daily(force=q.get("force") == "1" and bool(CRON_SECRET))})
        if p == "/api/setup":  # qo'lda qayta sozlash: /api/setup?pin=ADMIN_PIN
            if not auth.hmac.compare_digest(q.get("pin", ""), ADMIN_PIN):
                return self.send_json({"error": "forbidden"}, 403)
            return self.send_json(serverless.run_setup())
        if p == "/api/config":
            return self.send_json({"name": "NVPRO", "webapp": webapp_https(), "income_cats": INCOME_CATS,
                                   "expense_cats": EXPENSE_CATS, "icons": CAT_ICONS, "periods": A.PERIODS,
                                   "eleven": bool(eleven.state["ready"]), "serverless": SERVERLESS})
        if p == "/api/session":
            return self.send_json({"ok": auth.check(self.token())})
        if p == "/api/agent-tool":  # ElevenLabs call-markaz webhook (maxfiy kalit bilan)
            if not eleven.check_secret(self.headers.get("X-Agent-Secret", "")):
                return self.send_json({"error": "forbidden"}, 403)
            return self.send_json(eleven.tool_answer(str(q.get("q", ""))[:500], q.get("lang") or "uz"))
        if not self.require():
            return
        if p == "/api/call/eleven":
            url, err = eleven.signed_url()
            return self.send_json({"signed_url": url} if url else {"error": err}, 200 if url else 503)
        per = q.get("period", "today")
        if per not in A.PERIODS:
            per = "today"
        if p == "/api/overview":
            return self.send_json(A.overview(per, self.lang))
        if p == "/api/branches":
            return self.send_json([A.branch_card(b) for b in store.branches()])
        if p.startswith("/api/branch/"):
            bid = p.rsplit("/", 1)[1]
            if not store.branch(bid):
                return self.send_json({"error": "not found"}, 404)
            return self.send_json(A.branch_detail(bid, q.get("period") if q.get("period") in A.PERIODS else "30d", self.lang))
        if p == "/api/transactions":
            ids = {q["branch"]} if q.get("branch") else None
            typ = q.get("type") if q.get("type") in ("in", "out") else None
            return self.send_json(A.recent(min(200, int(q.get("limit", 60))), ids, typ, int(q.get("offset", 0))))
        if p == "/api/insights":
            return self.send_json(A.insights(self.lang))
        if p == "/api/export.csv":
            return self.export_csv(q)
        if p == "/api/stream":
            return self.stream()
        if p == "/api/events":  # serverless uchun jonli oqim o'rnini bosuvchi polling
            since = q.get("since") or ""
            items = store.since(since) if since else []
            last = store.tx()[-1]["ts"] if store.tx() else ""
            return self.send_json({"tx": items, "last": max([last] + [t["ts"] for t in items])})
        self.send_json({"error": "not found"}, 404)

    def api_post(self, p):
        if p == "/api/telegram":  # Telegram webhook (Vercel)
            if not auth.hmac.compare_digest(self.headers.get("X-Telegram-Bot-Api-Secret-Token", ""), bot.WEBHOOK_SECRET):
                return self.send_json({"error": "forbidden"}, 403)
            up = self.body()
            self.prepare()
            bot.handle_update(up)
            return self.send_json({"ok": True})
        b = self.body()
        self.prepare()
        if p == "/api/login":
            tok, err = auth.pin_login(str(b.get("pin", "")), self.client_ip())
            return self.send_json({"token": tok} if tok else {"error": err}, 200 if tok else 401)
        if p == "/api/tg-auth":
            tok, err, user = auth.tg_login(str(b.get("initData", "")))
            return self.send_json({"token": tok, "user": user} if tok else {"error": err}, 200 if tok else 403)
        if not self.require():
            return
        if p == "/api/transactions":
            sess = auth.session(self.token()) or {}
            who = sess.get("who", "")
            src = "miniapp" if who.startswith("tg:") else "web"
            by = "Web admin"
            if who.startswith("tg:"):
                u = store.user(who[3:]) or {}
                by = u.get("name") or "Telegram"
            try:
                t = store.add_tx(str(b.get("branch_id")), str(b.get("type")), int(float(b.get("amount", 0))),
                                 str(b.get("category", "")), str(b.get("note", "")), source=src, by=by)
            except (ValueError, TypeError) as e:
                return self.send_json({"error": str(e)}, 400)
            return self.send_json(t)
        if p == "/api/agent":
            return self.agent(b)
        if p == "/api/voice":
            return self.voice_q(b)
        if p == "/api/tts":
            return self.tts(b)
        self.send_json({"error": "not found"}, 404)

    # ------------------------------------------------ AI agent (SSE stream)
    def agent(self, b):
        question = str(b.get("q", "")).strip()[:2000]
        hist = b.get("history") if isinstance(b.get("history"), list) else []
        self.sse_start()
        if not question:
            self.sse({"t": "done"})
            return
        t0 = time.perf_counter()
        L = agent.detect_lang(question, norm_lang(b.get("lang") or self.lang))
        mode, gen, ms = agent.answer(question, hist, lang=L)
        self.sse({"t": "meta", "mode": mode})
        first = None
        full = ""
        for chunk in gen:
            if first is None:
                first = (time.perf_counter() - t0) * 1000
            full += chunk
            if not self.sse({"t": "delta", "text": chunk}):
                return
        self.sse({"t": "done", "mode": mode, "ms": round(ms if mode == "fast" else (time.perf_counter() - t0) * 1000),
                  "first_ms": round(first or 0), "lang": L, "speech": voice.split_chunks(voice.speech_text(full, lang=L))})

    # ------------------------------------------------ ovoz: savol (audio) → matn → javob
    def voice_q(self, b):
        import base64
        t0 = time.perf_counter()
        try:
            audio = base64.b64decode(str(b.get("audio", "")))
        except Exception:
            return self.send_json({"error": "audio noto'g'ri"}, 400)
        if len(audio) > 8_000_000:
            return self.send_json({"error": "audio juda katta"}, 413)
        transcript = voice.transcribe(audio, str(b.get("mime", "audio/wav")))
        t1 = time.perf_counter()
        ui = norm_lang(b.get("lang") or self.lang)
        if not transcript:
            return self.send_json({"transcript": "", "answer": "", "speech": [], "error": tr("v_unclear", ui)})
        hist = b.get("history") if isinstance(b.get("history"), list) else []
        call = bool(b.get("call"))
        L = agent.detect_lang(transcript, ui)
        mode, gen, ms = agent.answer(transcript, hist, voice=call, lang=L)
        ans = "".join(gen)
        speech = voice.split_chunks(voice.speech_text(ans, 420 if call else 700, L))
        return self.send_json({"transcript": transcript, "answer": ans, "mode": mode, "speech": speech, "lang": L,
                               "stt_ms": round((t1 - t0) * 1000), "ms": round((time.perf_counter() - t0) * 1000)})

    def tts(self, b):
        L = norm_lang(b.get("lang") or self.lang)
        text = str(b.get("text", ""))[:900]
        if b.get("greeting"):
            text = voice.greeting(L)
        wav = voice.tts(text, L)
        if not wav:
            return self.send_json({"error": "TTS ishlamadi"}, 502)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(wav)))
        self.end_headers()
        self.wfile.write(wav)

    # ------------------------------------------------ jonli oqim
    def stream(self):
        self.sse_start()
        q = bus.subscribe()
        try:
            self.sse({"type": "hello"})
            while True:
                try:
                    ev = q.get(timeout=15)
                    if not self.sse(ev):
                        break
                except queue.Empty:
                    try:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                    except OSError:
                        break
        finally:
            bus.unsubscribe(q)

    def export_csv(self, q):
        per = q.get("period", "30d")
        a, bnd = A.period_range(per if per in A.PERIODS else "30d")
        ids = {q["branch"]} if q.get("branch") else None
        rows = ["Sana;Filial;Tur;Toifa;Summa;Izoh;Manba;Kim"]
        for t in A.select(a, bnd, ids):
            br = store.branch(t["branch_id"])
            rows.append(";".join([t["ts"][:16].replace("T", " "), br["name"], "Kirim" if t["type"] == "in" else "Chiqim",
                                  t["category"], str(t["amount"]), (t["note"] or "").replace(";", ","), t["source"], t.get("by", "")]))
        raw = ("\ufeff" + "\n".join(rows)).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="nvpro-{per}.csv"')
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    # ------------------------------------------------ statik fayllar
    def static(self, p):
        if p in ("", "/"):
            p = "/index.html"
        f = (PUBLIC_DIR / p.lstrip("/")).resolve()
        if not str(f).startswith(str(PUBLIC_DIR.resolve())) or not f.is_file():
            f = PUBLIC_DIR / "index.html"
        raw = f.read_bytes()
        ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml", "application/json"):
            ctype += "; charset=utf-8"
        gz = "gzip" in self.headers.get("Accept-Encoding", "") and len(raw) > 1400 and f.suffix not in (".png", ".jpg", ".webp")
        if gz:
            raw = gzip.compress(raw, 6)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-cache")
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def serve(host: str, port: int):
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    print(f"[web] http://localhost:{port} ishga tushdi")
    httpd.serve_forever()
