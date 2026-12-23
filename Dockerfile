# NVPRO — doimiy server uchun konteyner (faqat Python standart kutubxonasi + ffmpeg ovozli javoblar uchun)
FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/*
ENV TZ=Asia/Tashkent PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8080
WORKDIR /app
COPY server.py ./
COPY nvpro ./nvpro
COPY public ./public
RUN mkdir -p data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python3 -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/api/config',timeout=4)"
CMD ["python3", "-u", "server.py"]
