FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/matosman40/plexnettoyeur"
WORKDIR /app
COPY app/ /app/
ENV DATA_DIR=/data PORT=8787 TZ=Europe/Paris PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8787
HEALTHCHECK --interval=60s --timeout=10s --start-period=30s \
  CMD ["python", "-c", "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\'PORT\']}/manifest.json', timeout=8)"]
CMD ["python", "server.py"]
