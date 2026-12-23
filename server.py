#!/usr/bin/env python3
"""NVPRO — filiallar nazorati, hisobotlar va AI agent. Ishga tushirish: python3 server.py"""
import threading

from nvpro.config import HOST, PORT, DEMO_LIVE_INTERVAL
from nvpro.store import demo_live_loop
from nvpro import bot, web, voice, eleven

if __name__ == "__main__":
    print("""
   ███╗   ██╗██╗   ██╗██████╗ ██████╗  ██████╗
   ████╗  ██║██║   ██║██╔══██╗██╔══██╗██╔═══██╗
   ██╔██╗ ██║██║   ██║██████╔╝██████╔╝██║   ██║
   ██║╚██╗██║╚██╗ ██╔╝██╔═══╝ ██╔══██╗██║   ██║
   ██║ ╚████║ ╚████╔╝ ██║     ██║  ██║╚██████╔╝
   ╚═╝  ╚═══╝  ╚═══╝  ╚═╝     ╚═╝  ╚═╝ ╚═════╝   filiallar nazorati · AI
""")
    from nvpro.config import env
    hook = bot.webhook_url() if env("BOT_FORCE_POLL") != "1" else ""
    if hook:
        # Vercel asosiy: lokal server faqat web panel sifatida ishlaydi, bot va call-markazga tegmaydi
        print(f"[main] ⚠️ Bot Vercel'da ishlayapti ({hook.rsplit('/api/', 1)[0]}). Lokal: faqat web panel.")
    else:
        bot.start()
        eleven.start()
    voice.warmup()
    threading.Thread(target=demo_live_loop, args=(DEMO_LIVE_INTERVAL,), daemon=True).start()
    try:
        web.serve(HOST, PORT)
    except KeyboardInterrupt:
        from nvpro.store import store
        store.flush()
        print("\nNVPRO to'xtatildi.")
