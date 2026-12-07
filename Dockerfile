# Multi-platform manifest pinned after checking linux/amd64 and linux/arm64.
FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ARENA_MODE=public \
    ROUND_INTERVAL_SECONDS=0 \
    DATABASE_URL=sqlite:////app/data/arena.db

WORKDIR /app
COPY requirements-runtime.txt ./
RUN pip install --no-cache-dir --requirement requirements-runtime.txt \
    && groupadd --gid 10001 arena \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin arena \
    && mkdir /app/data \
    && chown 10001:10001 /app/data

# .dockerignore removes local data, secrets and development-only files.
COPY arena/ ./arena/
COPY main.py ./
COPY static/ ./static/
USER 10001:10001
VOLUME ["/app/data"]
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3).read()"

# Exactly one worker: SQLite is local and Prometheus counters are in-process.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
