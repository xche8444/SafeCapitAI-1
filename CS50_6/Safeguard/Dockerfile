# CS50_6 "Safeguard" Chart Pattern backend (Flask) — production image.
# Served only inside the compose network; the main frontend nginx reverse-proxies
# /chart-api/ to this service. Secrets come from compose env_file at runtime.
FROM python:3.11-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# build-essential + libpq-dev for psycopg2/builds; libgomp1 for lightgbm/xgboost (OpenMP).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       build-essential \
       libpq-dev \
       libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt \
    && pip install "gunicorn>=21,<23"

COPY . .

EXPOSE 5001

# Web workers only. The background scheduler / bulk refresh run in the separate
# `chart-scheduler` service, so here they are disabled via env (set in compose):
#   SAFEGUARD_DISABLE_SCHEDULER=1, SAFEGUARD_BULK_REFRESH_MODE=off,
#   SAFEGUARD_DISABLE_STARTUP_REFRESH=1
# --chdir backend so gunicorn imports backend/app.py -> `app`.
CMD ["gunicorn", "--chdir", "backend", "app:app", \
     "--bind", "0.0.0.0:5001", \
     "--workers", "2", \
     "--threads", "4", \
     "--timeout", "120"]
