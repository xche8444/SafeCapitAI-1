# Infra / Docker Map

## 1. Scope

This file describes the local container/runtime layout used by the project.

Primary infrastructure files:

- `docker-compose.yml`
- `docker-compose.dev.yml`
- `DOCKER.md`
- `scripts/docker-rebuild.ps1`

## 2. Production-like compose stack

Defined in:

- `docker-compose.yml`

Services:

- `redis`
  - Redis 7 alpine
  - cache and refresh coordination

- `db`
  - `timescale/timescaledb:latest-pg17`
  - primary PostgreSQL/Timescale database

- `db-init`
  - reuses `protfolio2-backend` image
  - runs `python -m database.scripts.run_create`
  - one-shot initialization task

- `backend`
  - FastAPI app
  - mounts `./data` read-only to access CSV/news assets

- `frontend`
  - built from `frontend/Dockerfile`
  - served on port 80 in container
  - exposed at local `${FRONTEND_PORT:-3000}`

- `data`
  - ingestion scheduler worker
  - mounts `./data:/app/data`
  - waits for db and schema readiness before launching

## 3. Development compose stack

Defined in:

- `docker-compose.dev.yml`

Key differences from production compose:

- `backend` mounts `./backend:/app`
- `frontend` uses Vite dev server and mounts `./frontend:/app`
- `frontend` also uses a persistent `frontend_node_modules` volume
- `db-init` reuses `protfolio2-backend-dev` image and mounts backend source
- `backend` runs `uvicorn ... --reload`

## 4. Backend/frontend networking behavior

The frontend is configured to use `/` as API base and relies on proxy/reverse-proxy behavior.

In practice:

- frontend calls `/api/...` and `/v1/...`
- backend serves on port `8000`
- frontend local entry is typically `http://localhost:3000`

## 5. Database initialization flow

Container order is intentionally chained:

1. `db` becomes healthy
2. `db-init` runs schema bootstrap
3. `backend` waits for `db-init` success
4. `data` waits for both DB health and schema completion
5. `frontend` waits for backend health

This keeps the stack from racing the database bootstrap.

## 6. Volumes

### Production compose

- `pgdata`
  - PostgreSQL persistent data

- bind mount `./data:/app/data:ro` in backend
  - market-shake CSV and related data assets available to backend

- bind mount `./data:/app/data` in data container
  - writable access for ingestion outputs and archives

### Development compose

- `pgdata`
- `frontend_node_modules`
- source bind mounts for backend/frontend/data

## 7. Rebuild automation

Helper script:

- `scripts/docker-rebuild.ps1`

Purpose:

- one-command rebuild workflow
- supports dev/prod modes
- can optionally prune dangling or unused images

This script exists because simple container restarts do not pick up code changes for built images.

## 8. Current image consolidation status

Already improved:

- `db-init` no longer builds and maintains its own separate Python image
- it now reuses the backend image

Not intentionally merged:

- `backend` and `data` remain separate images

Reason:

- `data` carries heavier scraping/AI/browser-related dependencies
- merging it into backend would unnecessarily enlarge the API image

## 9. Important environment variables

Examples used in compose:

- `POSTGRES_USER`
- `POSTGRES_PASSWORD`
- `POSTGRES_DB`
- `POSTGRES_PORT`
- `BACKEND_PORT`
- `FRONTEND_PORT`
- `DATABASE_URL`
- `REDIS_URL`
- `STRIPE_PUBLISHABLE_KEY`
- `PAYPAL_CLIENT_ID`
- `OTP_DEV_MODE`
- `FRONTEND_ORIGINS`

## 10. Runtime notes

- `db-init` exiting with code `0` after completion is expected.
- `frontend` is the main browser entrypoint.
- `backend` serves docs directly on its own port, while the frontend can proxy access depending on environment.
- `data` is a long-running worker and should stay up if ingestion is expected to continue.

## 11. Recommended operator workflow

### Rebuild after code changes

Use the rebuild script instead of only restarting containers.

### Full stack health checks

Useful checks after rebuild:

- frontend page loads
- backend root or `/v1/health`
- docs page under backend
- a representative news endpoint
- a representative admin endpoint when dev admin bypass is enabled

## 12. Related docs

- `DOCKER.md`
- `doc/2026-03-30-docker-rebuild-image-reuse.md`
