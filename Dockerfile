FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/matosman40/cinemaison"
WORKDIR /app
COPY app/ /app/
ENV DATA_DIR=/data PORT=8787 TZ=Europe/Paris PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8787
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s \
  CMD ["python", "-c", "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/manifest.json' % os.getenv('PORT', '8787'), timeout=8)"]
CMD ["python", "server.py"]
