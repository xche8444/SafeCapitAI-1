# Project Overview

## 1. Project purpose

This repository is a multi-module investment assistant platform centered on:

- multi-asset market data
- news and social sentiment
- AI-assisted chat and analysis
- user personalization and subscription/payment flows
- scheduled ingestion pipelines and database-backed analytics

The codebase is not a single app. It is a workspace containing several cooperating modules:

- `frontend/`: Vite + React user-facing web app
- `backend/`: FastAPI API server, auth, payments, admin, cache-backed market/news/social endpoints
- `data/`: ingestion and scraping scheduler, ETL-style pipelines, raw artifact storage
- `ai/`: sentiment-related offline scripts and AI entry wrappers
- `motion/`: standalone Remotion video project
- `scripts/`: local developer and Docker helper scripts
- `doc/`: internal project notes and operational documentation

## 2. Top-level runtime architecture

In the current Docker setup, the main runtime services are:

- `frontend`: Nginx-served frontend bundle
- `backend`: FastAPI app
- `db`: Timescale/PostgreSQL
- `redis`: L2 cache / refresh coordination
- `db-init`: one-shot database bootstrap process
- `data`: long-running scheduler for ingestion and analysis jobs

Request and data flow at a high level:

1. User opens frontend pages under `frontend/src/App.js`.
2. Frontend calls backend APIs through `/api/*`, `/v1/*`, or `/api/v1/*`.
3. Backend serves live data, cached data, or database-backed results.
4. `data/` jobs continuously ingest raw prices, news, Reddit, YouTube, Telegram, and archival data.
5. Database stores raw, clean, analytics, payments, government, and cache layers.
6. AI-related scripts enrich or summarize data outside the main request path.

## 3. Main entry points

### Frontend

- App bootstrap: `frontend/src/main.jsx`
- Route shell: `frontend/src/App.js`
- API client: `frontend/src/services/api.js`
- Auth/session state: `frontend/src/context/AuthContext.js`

### Backend

- FastAPI app: `backend/application/main.py`
- Main router module: `backend/presentation/routes.py`
- Request/response models: `backend/presentation/models.py`
- DB pool bootstrap: `backend/database/db_pool.py`

### Database

- Schema bootstrap entry: `backend/database/scripts/run_create.py`
- Core schemas: `backend/database/schema/create_schema.sql`
- Core tables: `backend/database/schema/create_tables.sql`
- Government tables: `backend/database/schema/government_tables.sql`
- Cache table: `backend/database/schema/create_cache_schema.sql`

### Data pipeline

- Data container start: `data/start-data.sh`
- Wait-for-db gate: `data/wait-for-db-init.sh`
- Scheduler entry: `data/scheduler.py`

### Other modules

- AI wrapper: `ai/runner.py`
- Remotion video root: `motion/src/index.ts`, `motion/src/Root.tsx`

## 4. Module map

### `frontend/`

Primary user experience layer. Handles routing, auth state, dashboards, onboarding, admin UI, payment pages, chat, analysis pages, and market/news/social widgets.

### `backend/`

Primary application API. Combines:

- public market and research endpoints in `application/main.py`
- user/auth/payment/admin endpoints in `presentation/routes.py`
- DB access helpers under `database/scripts/`
- external clients under `application/clients/`
- cache logic under `application/cache/`

### `database` inside `backend/`

Contains schema SQL, procedures, migration-like updates, runtime DB pool, and utility scripts for initialization, ingestion support, user auth, preferences, payment operations, and archival.

### `data/`

Owns long-running ingestion and scraping. This module is operationally important because much of the backend’s “current” market/news/social data depends on these jobs having run successfully.

### `ai/`

Contains sentiment analysis logic and helper runners. This is not the same thing as the request-time chat endpoints in `backend/`; it is more of an offline or scheduled analysis area.

### `motion/`

Separate Remotion project for promotional/brand videos. It is not required for frontend/backend runtime.

### `scripts/`

Developer helper scripts, including Docker rebuild automation.

## 5. API namespaces

The backend currently exposes three major namespaces:

- `/api/*`: market, research, chat, news, social, government, billing helper endpoints from `backend/application/main.py`
- `/v1/*`: auth, user, current-data, payments, admin, subscription endpoints from `backend/presentation/routes.py`
- `/api/v1/*`: same router as `/v1/*`, mounted a second time for compatibility

This means some frontend calls go to `/api/...`, while others go to `/v1/...`.

## 6. Persistence and caching

The project currently uses:

- PostgreSQL / Timescale as primary persistence
- Redis as shared cache and refresh coordination
- in-process cache for hot responses
- persistent L3 cache table in `cache.price_snapshot`

The same cache table is now documented as serving market, news, social, and reference-like response snapshots.

## 7. Important operational files

- `docker-compose.yml`: production-like local stack
- `docker-compose.dev.yml`: development stack with mounted source
- `DOCKER.md`: Docker usage notes
- `scripts/docker-rebuild.ps1`: rebuild helper script

## 8. Current known gaps or inconsistencies

- `data/scheduler.py` still references `ai/forecasting/src/multicoin_run_pipeline.py`, but `ai/forecasting/` is not present in the current repository.
- Some frontend files are routed directly, while others exist as embedded/internal sub-pages rather than independent routes.
- The codebase contains both current implementations and mock/demo fallbacks, especially in admin and some market sentiment paths.
- Docker and runtime docs now exist, but older README descriptions may not fully match the current endpoint names or internal cache flow.

## 9. Documentation index

This round of documentation is split into:

- `2026-03-30-frontend-map.md`
- `2026-03-30-backend-map.md`
- `2026-03-30-database-map.md`
- `2026-03-30-data-pipeline.md`
- `2026-03-30-ai-modules.md`
- `2026-03-30-motion-remotion.md`
- `2026-03-30-infra-docker.md`

These files should be read together. This overview is the entry page.
