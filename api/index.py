"""Vercel Python serverless funksiyasi: barcha /api/* so'rovlari shu yerga yo'naltiriladi (vercel.json)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from nvpro.web import Handler  # noqa: E402


class handler(Handler):  # Vercel aynan "handler" nomli BaseHTTPRequestHandler sinfini qidiradi
    protocol_version = "HTTP/1.0"
