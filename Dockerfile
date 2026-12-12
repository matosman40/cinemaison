FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/matosman40/plexnettoyeur"
WORKDIR /app
COPY app/ /app/
ENV DATA_DIR=/data PORT=8787 TZ=Europe/Paris PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8787
CMD ["python", "server.py"]
