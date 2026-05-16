# Docker Deployment Guide

This document is the teammate-facing Docker runbook for this repository.

It has been checked against the current compose files:

- [docker-compose.yml](docker-compose.yml)
- [docker-compose.dev.yml](docker-compose.dev.yml)
- [docker-compose.gpu.yml](docker-compose.gpu.yml)

## Stack Overview

Default Docker services:

- `frontend`: React app served by Nginx on port `3000`
- `backend`: FastAPI app on port `8000`
- `db`: Timescale/PostgreSQL on host port `5433`
- `redis`: Redis on host port `6379`
- `db-init`: one-shot schema/bootstrap job
- `data`: ETL and scheduler worker

## Prerequisites

Required:

- Docker Desktop
- Docker Compose v2

Optional:

- NVIDIA GPU + Docker GPU support for CUDA-backed FinBERT

Quick checks:

```powershell
docker --version
docker compose version
```

## Environment Setup

Use a repository-root `.env`.

Minimum variables that should be present:

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=password123
POSTGRES_DB=financeHub
POSTGRES_PORT=5433
BACKEND_PORT=8000
FRONTEND_PORT=3000
REDIS_PORT=6379
```

Optional but useful keys:

- Polygon / market data keys
- news API keys
- mail / auth related keys
- Stripe / PayPal frontend values

If some upstream keys are missing:

- the stack should still boot
- some market/news refresh jobs may return partial coverage

## Production-Style Local Deployment

This is the recommended path for teammates who just want the app running.

### Start

```powershell
docker compose up --build -d
```

### Verify

```powershell
docker compose ps
```

Expected result:

- `db` healthy
- `redis` healthy
- `backend` healthy
- `frontend` healthy
- `data` running
- `db-init` exited successfully

### Open

- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend: [http://localhost:8000](http://localhost:8000)
- API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

### Route Smoke Tests

```powershell
Invoke-WebRequest http://localhost:3000 -UseBasicParsing
Invoke-WebRequest http://localhost:3000/dashboard -UseBasicParsing
Invoke-WebRequest http://localhost:3000/analysis/messages -UseBasicParsing
Invoke-WebRequest http://localhost:8000/docs -UseBasicParsing
```

## Development Mode

Use the dev compose file if you want hot reload.

### Start

```powershell
docker compose -f docker-compose.dev.yml up --build
```

### What changes in dev mode

- `frontend` runs Vite on host `3000`
- `backend` runs `uvicorn --reload`
- source directories are mounted into containers
- frontend dependencies persist through `frontend_node_modules`

This is the better choice for rapid UI and API iteration.

## GPU Mode

Use GPU mode only on machines with CUDA Docker support.

### Start

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
```

### What it enables

- `backend.gpus: all`
- CUDA-first FinBERT for Message Impact Scoring
- configurable batch sizing through:
  - `MESSAGE_FINBERT_DEVICE`
  - `MESSAGE_IMPACT_BATCH_SIZE`
  - `MESSAGE_FINBERT_GPU_BATCH_SIZE`
  - `MESSAGE_FINBERT_CPU_BATCH_SIZE`

### Verify CUDA from the backend container

```powershell
docker compose exec backend python -c "import torch; print(torch.cuda.is_available(), torch.cuda.device_count())"
```

## Common Operations

### Rebuild frontend only

```powershell
docker compose build frontend
docker compose up -d frontend
```

### Rebuild backend only

```powershell
docker compose build backend
docker compose up -d backend
```

### Follow logs

```powershell
docker compose logs -f backend
docker compose logs -f frontend
docker compose logs -f data
```

### Inspect running containers

```powershell
docker ps
docker compose ps
```

## Message Intelligence Deployment Notes

Message Intelligence relies on all of these being healthy:

- `frontend`
- `backend`
- `db`
- `redis`
- `data`

Important current behavior:

- page is DB-first
- refresh is manual plus once-per-day noon auto window
- pipeline tasks are queue-backed
- News is live
- Government and Social are stubbed

Useful routes:

```text
/analysis/messages
/analysis/messages/pipeline
/api/messages/news/page
/api/messages/news/pipeline-status
```

## Current Verified Compose Behavior

The current compose files are aligned as follows:

- `docker-compose.yml`
  - production-style local stack
  - frontend served by Nginx
  - backend served on `8000`
  - db-init runs schema bootstrap before backend/data dependents
- `docker-compose.dev.yml`
  - source-mounted development workflow
  - Vite + uvicorn reload
- `docker-compose.gpu.yml`
  - backend-only GPU overlay

## Troubleshooting

### Frontend container name changes during rapid rebuilds

On Windows, repeated remove/recreate cycles can briefly lead to hashed frontend container names.

Use:

```powershell
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Image}}"
```

Do not assume the old container name still exists.

### `db-init` exits

That is normal if it exits with status `0`.

### Message page seems stale

Check:

```powershell
Invoke-WebRequest http://localhost:3000/analysis/messages -UseBasicParsing
docker compose logs -f backend
```

### Optional upstream jobs fail in `data`

This often means missing API keys or provider throttling. It does not automatically mean the frontend stack is broken.

### Windows PowerShell profile warning

If you see a local `profile.ps1` execution-policy warning while running commands, that is a shell policy issue on the host and not a repository Docker failure.

## Recommended Teammate Workflow

For most teammates:

1. Copy the repo
2. Add `.env`
3. Run `docker compose up --build -d`
4. Confirm `docker compose ps`
5. Open `/dashboard`
6. Open `/analysis/messages`

For frontend/backend feature work:

1. Use `docker-compose.dev.yml`
2. Keep the stack up
3. Rebuild only when base dependencies or Dockerfiles change
