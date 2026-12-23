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
    bot.start()
    voice.warmup()
    eleven.start()
    threading.Thread(target=demo_live_loop, args=(DEMO_LIVE_INTERVAL,), daemon=True).start()
    try:
        web.serve(HOST, PORT)
    except KeyboardInterrupt:
        from nvpro.store import store
        store.flush()
        print("\nNVPRO to'xtatildi.")
