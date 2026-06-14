# Safeguard Financial Fragility Dashboard

Safeguard is a financial fragility dashboard for collecting company balance-sheet data, storing normalized records in PostgreSQL, running risk analysis, and serving a React dashboard through a FastAPI backend.

## Quick Start: Docker

Use this path for the standard local run. Docker Compose starts the frontend, backend, and Redis. PostgreSQL is external and must be supplied through `DATABASE_URL`.

### 1. Prerequisites

- Docker Desktop or Docker Engine with Docker Compose
- Access to the external PostgreSQL project database
- A valid database connection string

Docker Compose does not start a local PostgreSQL container.

### 2. Create The Root `.env`

From the repository root:

```bash
cp .env.example .env
```

Edit `.env` and set at least:

```env
DATABASE_URL=postgresql://<username>:<password>@<external-host>:5432/<database>
REDIS_URL=redis://redis:6379/0
APP_ENV=development
ENABLE_API_DOCS=true
EXPOSE_STARTUP_STATUS_DETAIL=true
```

For Docker, `REDIS_URL` should normally stay as `redis://redis:6379/0` because Redis runs as a Compose service named `redis`.

### 3. Build And Start

```bash
docker compose up -d --build
```

If an older local-Postgres Compose container exists, remove orphaned containers:

```bash
docker compose up -d --build --remove-orphans
```

### 4. Verify Services

```bash
docker compose ps
curl http://127.0.0.1:8000/
curl http://127.0.0.1:8080/api/startup-status
```

Expected health check response:

```json
{"status":"ok"}
```

Open the dashboard:

```text
http://127.0.0.1:8080
```

### 5. Common Docker Commands

```bash
docker compose logs -f backend
docker compose logs -f frontend
docker compose restart backend
docker compose down
```

Delete the Redis volume as well:

```bash
docker compose down -v
```

## Quick Start: Without Docker

Use this path when developing backend or frontend code directly on the host machine.

### 1. Prerequisites

- Python 3.10+ recommended
- Node.js 18+
- npm 9+
- Redis reachable from the host
- External PostgreSQL reachable from the host

### 2. Create `backend/.env`

For non-Docker backend runs, create `backend/.env`:

```env
DATABASE_URL=postgresql://<username>:<password>@<external-host>:5432/<database>
REDIS_URL=redis://127.0.0.1:6379/0
APP_ENV=development
ENABLE_API_DOCS=true
EXPOSE_STARTUP_STATUS_DETAIL=true
LOG_LEVEL=INFO
```

### 3. Install Python Dependencies

From the repository root:

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r backend/requirements.txt
```

macOS/Linux:

```bash
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r backend/requirements.txt
```

### 4. Start Redis

Use an existing Redis instance, or start one with Docker:

```bash
docker run -d --name redis-safeguard -p 6379:6379 redis:7-alpine
docker exec redis-safeguard redis-cli ping
```

If the container already exists:

```bash
docker start redis-safeguard
```

### 5. Start The Backend

```bash
cd backend
python run.py
```

Backend URLs:

- API root: `http://127.0.0.1:8000`
- Health check: `http://127.0.0.1:8000/`
- OpenAPI docs: `http://127.0.0.1:8000/docs`
- Startup status: `http://127.0.0.1:8000/api/startup-status`

### 6. Start The Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open:

```text
http://127.0.0.1:5173
```

The Vite dev server proxies `/api` to `http://127.0.0.1:8000`.

## Environment File Rules

- Docker Compose reads the root `.env`.
- Non-Docker backend runs commonly use `backend/.env`.
- `run_sync.py` and orchestration scripts are designed for local workflows and should use host-reachable values such as `REDIS_URL=redis://127.0.0.1:6379/0`.
- The backend also accepts real environment variables exported in the shell.

Optional M5/OpenAI variables:

```env
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.4-mini
OPENAI_TEXT_VERBOSITY=low
OPENAI_REASONING_EFFORT=low
OPENAI_WEB_SEARCH_ENABLED=true
OPENAI_SEARCH_CONTEXT_SIZE=low
OPENAI_STORE=true
OPENAI_INCLUDE=reasoning.encrypted_content,web_search_call.action.sources
```

## What Starts In Docker

```text
frontend container
  Nginx serves React build on http://127.0.0.1:8080
  Nginx proxies /api to backend:8000

backend container
  waits for external PostgreSQL
  runs SQLAlchemy init_db()
  starts Uvicorn on port 8000

redis container
  provides Redis for orchestration
```

`init_db()` creates missing SQLAlchemy tables, but this repository does not include a database migration framework. Existing schema changes still need to be handled carefully.

## Data Availability

The dashboard reads M4 artifact tables from PostgreSQL. If the app starts successfully but the dashboard is empty, the selected year probably has no artifact rows yet.

Country tables use lowercase slugs, for example:

- `netherlands_company_years`
- `netherlands_line_items`
- `netherlands_artifact`

## Data Collection

The root `run_sync.py` script is the preferred entrypoint for M1/M2 data collection. It writes normalized records to country-specific PostgreSQL tables and publishes Redis events when Redis is available.

Examples:

```bash
python run_sync.py sync-country "United States"
python run_sync.py sync-country "United States" --limit 50
python run_sync.py sync-country "United States" --year-list 2020,2021,2022,2023,2024,2025
python run_sync.py sync-all --year-list 2020,2021,2022,2023,2024,2025 --max-workers 8 --batch-size 500
```

First-run example:

```bash
python run_sync.py sync-country "Netherlands" --limit 20 --init-db
```

Useful flags:

- `--limit`: maximum number of symbols to attempt for one country
- `--year-list`: explicit fiscal years to keep
- `--years`: keep the most recent N years when `--year-list` is not provided
- `--max-workers`: Yahoo fetch concurrency
- `--batch-size`: database commit batch size
- `--init-db`: run SQLAlchemy `create_all` before syncing

Important caveat: `--limit 50` means the first 50 symbols returned by the Yahoo screener, not 50 guaranteed companies with complete annual statements.

## M2 -> M3 -> M4 Orchestration

For non-Docker local orchestration, start these processes separately.

### 1. Start Redis

```bash
docker start redis-safeguard
docker exec redis-safeguard redis-cli ping
```

### 2. Start Celery Worker

From `backend/`:

```bash
python -m celery -A app.celery_config worker -l info -Q celery,batch,analysis -c 4 -I app.orchestration
```

The `-I app.orchestration` import flag is required so orchestration tasks are registered.

### 3. Start Event Listener

From the repository root:

```bash
python backend/app/orchestration/start_event_listener.py
```

### 4. Run Data Collection

```bash
python run_sync.py sync-country "Turkey" --limit 50 --year-list 2020,2021,2022,2023,2024,2025
```

Expected flow:

```text
M2 sync completes
-> Redis event m2_data_updated is published
-> listener receives the event
-> Celery queues batch_analyze_country
-> M4 writes {country_slug}_artifact
```

## API Reference

Main delivery endpoints:

- `GET /api/markets`
- `GET /api/markets/{market_id}`
- `GET /api/dashboard/kpis`
- `GET /api/dashboard/overview`
- `GET /api/dashboard/initial`
- `GET /api/companies`
- `GET /api/markets/{market_id}/companies`
- `GET /api/companies/{company_id}`
- `GET /api/companies/{company_id}/insight`
- `GET /api/companies/{company_id}/history`
- `GET /api/companies/{company_id}/balance-sheet`
- `GET /api/filters`
- `GET /api/startup-status`

Example:

```bash
curl "http://127.0.0.1:8000/api/dashboard/overview?year=2026"
```

## Database Verification

Check country source and artifact tables:

```sql
select table_name
from information_schema.tables
where table_schema = 'public'
  and table_name like 'netherlands_%'
order by table_name;
```

Count artifact rows:

```sql
select count(*) from netherlands_artifact;
```

Inspect a sample:

```sql
select company_code, fiscal_year, fragility_score, risk_state
from netherlands_artifact
order by company_code, fiscal_year desc
limit 20;
```

## Tests And Quality Checks

Backend API tests:

```bash
python -m unittest backend/tests/test_api.py
```

M4 artifact persistence tests:

```bash
python -m unittest backend/tests/test_m4_artifact_store.py
```

M4 adapter tests:

```bash
python -m unittest tests/test_m4_adapter.py
```

Frontend checks:

```bash
cd frontend
npm run lint
npm run build
```

Docker build check:

```bash
docker compose build
```

## Project Structure

```text
backend/                    FastAPI app, DB access, orchestration, M4/M5 services
dataCollection/             Yahoo Finance collection and normalization pipeline
frontend/                   Vite + React dashboard
docs/                       API, design, deployment, and project documentation
mock/                       Static UI mock assets
run_sync.py                 Root entrypoint for M1/M2 data sync
docker-compose.yml          Docker Compose stack for backend, frontend, and Redis
nginx/default.conf          Nginx frontend server and /api reverse proxy
```

## System Flow

```text
Yahoo Finance
-> M1/M2 data collection and normalization
-> external PostgreSQL source tables
-> M3 Redis event orchestration
-> M4 fragility analysis artifacts
-> FastAPI delivery API
-> React dashboard
```

## Troubleshooting

### `DATABASE_URL is required`

For Docker, create the root `.env` and set `DATABASE_URL`.

For non-Docker backend runs, create `backend/.env` or export `DATABASE_URL` before starting the backend.

### Docker backend cannot connect to the external database

Check that:

- `DATABASE_URL` uses a hostname reachable from Docker containers
- the database firewall allows your machine
- SSL requirements match the external database provider
- credentials are URL-encoded if they contain special characters

### Frontend loads but data is empty

The API is running, but the external database likely has no M4 artifact rows for the selected year. Run data collection and M3/M4 orchestration, then refresh the dashboard.

### Celery reports an unregistered orchestration task

Restart the worker with the import flag:

```bash
cd backend
python -m celery -A app.celery_config worker -l info -Q celery,batch,analysis -c 4 -I app.orchestration
```

### Data collection runs but no artifact tables appear

Verify Redis, the Celery worker, and the M3 event listener are all running. Data collection writes M1/M2 source tables; M4 artifacts are produced by orchestration.

### Yahoo Finance returns many empty symbols

Reduce `--max-workers`, retry the run, or use a smaller curated symbol set for data-quality-sensitive testing.

## Additional Documentation

- `docs/week11_deployment_documentation_plan.md`: deployment and documentation task plan
- `backend/app/orchestration/README.md`: detailed M3 orchestration runbook
- `dataCollection/DATA_COLLECTION_UNIFIED_GUIDE.md`: M1/M2 data collection guide
- `docs/README.md`: backend data contract notes
- `docs/api/`: API module documentation
- `docs/design/`: module design documentation

## Test Coverage Summary

Current module coverage snapshot:

| Module | Coverage | Notes |
|---|---:|---|
| M1 Source Intake | 99% | `dataSourceConnector`, `statementFetcher`, `run_sync`; 496 stmts, 3 missed |
| M2 Canonical Data | 100% / 96% | `dataCollection` canonical processing is 100%; backend DB/repository slice is 96% |
| M3 Orchestration | 98% | `backend/app/orchestration/*` + `celery_config`; 294 stmts, 5 missed |
| M4 Risk Analytics | 99% | `m4_analysis` + related dashboard/peer services; 1999 stmts, 2 missed |
| M5 Artifact & Explanation | 98% | `backend/app/m5/**`; 1843 stmts, 43 missed |
