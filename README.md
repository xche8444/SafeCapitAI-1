Lasted Version for COMP9900 W19A Eclair
# SafeCapitAI

## Installation and Tester Manual

**Course:** COMP3900/9900  
**Team:** W19A Eclair  
**Main Delivery:** Cross-source Sentiment Analysis  
**Deployment:** Docker Compose  

SafeCapitAI is an inherited investment-information platform extended by W19A Eclair. Our main contribution is the **Cross-source Sentiment Analysis** page, which combines News, Reddit/Social, and Government/Macro sentiment using dynamic importance, source risk, integrity-risk indicators, and risk-adjusted final weights.

> The system provides market-context information only. It is not financial advice and does not claim to prove misinformation, manipulation, or automated account activity.

---

## 1. Prerequisites

Install:

- Docker Desktop
- Docker Compose v2
- Google Chrome or Microsoft Edge
- At least 8 GB RAM
- Approximately 10 GB free disk space

Verify Docker:

```powershell
docker --version
docker compose version
```

GPU support is not required.

---

## 2. Environment Configuration

The project should include a safe environment template:

```text
.env.example
```

Create a local `.env` file.

### Windows PowerShell

```powershell
Copy-Item .env.example .env
```

### macOS/Linux

```bash
cp .env.example .env
```

Example development configuration:

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=password123
POSTGRES_DB=financeHub
POSTGRES_PORT=5433

BACKEND_PORT=8000
FRONTEND_PORT=3000
REDIS_PORT=6379

OTP_DEV_MODE=true
SMTP_FORCE_IPV4=true
SECRET_KEY=dev-secret-key

GOVERNMENT_NEWS_REFRESH_HOUR_UTC=2
GOVERNMENT_NEWS_REFRESH_MINUTE_UTC=30

HTTP_PROXY=
HTTPS_PROXY=
NO_PROXY=localhost,127.0.0.1,db,backend,redis

ALPHAVANTAGE_API_KEY=placeholder
FMP_API_KEY=placeholder
TWELVE_DATA_API_KEY=placeholder
CHATGPT_API_KEY=placeholder
```

Do not commit `.env` or real API keys. Only `.env.example` should be included in Git and the submission package.

Optional API keys may improve live-data coverage. Missing keys may cause some providers to use fallback data or show an unavailable state, but the core application should still start.

---

## 3. Start the System

Run the following command from the repository root:

```powershell
docker compose up --build -d db redis backend frontend
```

This starts:

- PostgreSQL database
- Redis
- FastAPI backend
- React frontend

Check service status:

```powershell
docker compose ps
```

Expected running services:

```text
db
redis
backend
frontend
```

Check logs:

```powershell
docker compose logs backend --tail=100
docker compose logs frontend --tail=100
docker compose logs db --tail=100
```

---

## 4. Access the Application

| Service | URL |
|---|---|
| Frontend | http://localhost:3000 |
| Dashboard | http://localhost:3000/dashboard |
| Backend | http://localhost:8000 |
| API Documentation | http://localhost:8000/docs |

With `OTP_DEV_MODE=true`, use the application's development login flow.

Live News, Reddit, and economic-calendar values may change over time. Testers should verify behaviour, fallbacks, and explanations rather than expect the exact values shown in the final demo.

---

## 5. Core Feature Verification

### Step 1: Open the Dashboard

Open:

```text
http://localhost:3000/dashboard
```

Select an asset with available data, preferably:

```text
BTC
ETH
```

Open **Cross-source Sentiment Analysis** from the Dashboard.

### Step 2: Check the Source Cards

The page should display:

- News Sentiment
- Reddit / Social Sentiment
- Government / Macro Sentiment

Each available source should show:

- Sentiment Score and Label
- Item Count
- Status and Scope
- Source Importance
- Dynamic Base Weight
- Existing Source Risk
- Existing Reliability
- Integrity Risk and Integrity Reliability
- Final Weight

Government should display:

```text
Integrity Risk: Not enabled
```

Government still uses Dynamic Importance and Existing Source Risk.

### Step 3: Check Government Meeting Watch

Click the calendar control in the Government/Macro card.

Confirm that it shows:

- ten-day calculation window;
- qualifying meetings;
- contributing countries;
- Government Importance;
- meeting tier;
- days until the event;
- time proximity;
- impact multiplier;
- whether the event contributes to the weight.

Calendar provider order:

```text
Yahoo Finance
→ Trading Economics fallback
→ Local database fallback
```

### Step 4: Check the Final Explanation

Confirm that the page shows:

- Source Risk Breakdown
- Integrity Risk Breakdown
- Overall Sentiment
- Disagreement/Ambiguity
- Spread
- Sign Conflict
- Plain-language explanation

Valid Final Weights should sum to approximately `100%`.

Missing ownership, conflict, or Reddit account-history data should be displayed as a limitation rather than treated as confirmed suspicious evidence.

---

## 6. Automated Testing

Detailed testing strategy, mocks, fixtures, and test matrices are documented separately in the Technical/Test Report.

### Frontend Tests

```powershell
cd frontend
npm ci
npm test -- --run
npm run build
```

Run the targeted Cross-source and Dashboard tests:

```powershell
npx vitest run --reporter=verbose `
  src/pages/__tests__/crossSource-pure.test.js `
  src/pages/__tests__/CrossSourceSentimentPage.test.jsx `
  src/pages/__tests__/Dashboard.test.jsx `
  src/components/__tests__/DashboardTradeChartSingle.test.jsx `
  src/components/__tests__/DashboardTradeComparison.test.jsx
```

These frontend tests mock external providers and therefore do not require live News, Reddit, Yahoo Finance, or Trading Economics access.

### Backend Cross-source Test

From the repository root:

```powershell
python -m pytest backend/test_cross_source_extended.py -v
```

Alternatively, inside Docker:

```powershell
docker compose exec backend python -m pytest test_cross_source_extended.py -v
```

Test counts and results should be taken from the latest final `main` branch run.

---

## 7. Common Commands

Rebuild frontend:

```powershell
docker compose up --build -d frontend
```

Rebuild backend:

```powershell
docker compose up --build -d backend
```

Restart core services without rebuilding:

```powershell
docker compose up -d db redis backend frontend
```

Stop the system:

```powershell
docker compose down
```

Stop the system and remove local database volumes:

```powershell
docker compose down -v
```

> `docker compose down -v` deletes local database data.

---

## 8. Troubleshooting

### Docker is unavailable

Start Docker Desktop and retry:

```powershell
docker compose up --build -d db redis backend frontend
```

### Frontend displays old code

```powershell
docker compose up --build -d frontend
```

### A container is not running

```powershell
docker compose ps
docker compose logs backend --tail=200
docker compose logs frontend --tail=200
```

### News, Social, or calendar data is missing

- Try BTC or ETH.
- Wait for requests to complete.
- Refresh the page once.
- Check source status and limitation messages.
- Check backend logs.
- Confirm optional API credentials in `.env`.

Trading Economics fallback is an expected supported state when Yahoo data is unavailable, stale, incomplete, or rate-limited.

### Tests cannot find dependencies

```powershell
cd frontend
npm ci
```

Node-version, peer-dependency, or bundle-size warnings do not necessarily mean the build failed. Check whether `npm run build` completes successfully.

---

## 9. Known Limitations

- Live provider data may change between runs.
- External APIs may be unavailable or rate-limited.
- News publisher-ownership metadata is incomplete.
- A verified publisher-owner-asset conflict database is not included.
- Reddit account age, karma, and historical activity may be unavailable.
- News and Social Integrity Risk are rule-based screening indicators, not proof of manipulation.
- Government/Macro is broader policy context rather than fully asset-specific evidence.
- Government Integrity Risk is not enabled.
- Optional ingestion services may require additional credentials.

---OLD version














# Safeguard Investment Platform

Safeguard is a multi-module investment platform with:

- `frontend/`: React + Vite user interface
- `backend/`: FastAPI application and API surface
- `data/`: scheduler, ingestion, and ETL jobs
- `database/`: schema, procedures, and bootstrap scripts inside `backend/database/`
- `doc/`: implementation notes, task writeups, and architecture docs

This repository now supports a stable Docker-first workflow for both local development and teammate onboarding.

## What Is Included

- Dashboard with persistent multi-asset watchlist management
- Market summary and historical price analysis
- Message Intelligence page at `/analysis/messages`
- News-only phase-1 Message Intelligence pipeline
- Unified Message Impact Scoring with:
  - relevance scoring
  - FinBERT sentiment
  - event-strength scoring
  - cached article enrichment
  - next-day reaction / expected move estimation
- Background data worker and queue-backed enrichment flow

## Recent Updates

The repo has been updated with these major user-facing improvements:

- Message Intelligence now reads saved analysis from the database first, instead of forcing a fresh crawl on page open.
- Message Intelligence supports buffered fallback for sparse assets such as `TSLA`, so the page can show the most recent saved matched news instead of a blank state.
- Message Intelligence uses a wider layout and now reuses the Dashboard `Summary` card on the right side.
- Expected Impact values are color-coded green/red by sign.
- Dashboard watchlist now supports direct search, add, remove, better local persistence, and improved picker UX.
- Duplicate legal disclaimer behavior was removed so acceptance is not repeatedly requested.
- Forex normalization was fixed so requests like `USD/CAD` resolve correctly.
- Stock snapshot ingestion and DB-first market data loading were tightened so recent price data is served from the database/cache path.
- Docker deployment was simplified and documented for both production-style and hot-reload development usage.

Deep-dive implementation notes live in:

- [doc/readme](C:/Users/pxp/Desktop/k/protfolio2/doc/readme)
- [doc/task](C:/Users/pxp/Desktop/k/protfolio2/doc/task)

## Quick Start With Docker

### 1. Prerequisites

Install:

- Docker Desktop
- Docker Compose v2

Optional:

- NVIDIA Container Toolkit if you want GPU-backed FinBERT inference

### 2. Environment

Create or update the repository root `.env`.

Minimum values you should confirm:

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=password123
POSTGRES_DB=financeHub
POSTGRES_PORT=5433
BACKEND_PORT=8000
FRONTEND_PORT=3000
REDIS_PORT=6379
```

Feature-specific upstream APIs are optional for basic boot, but missing keys will reduce coverage for some live market/news jobs.

### 3. Production-Style Local Run

```powershell
docker compose up --build -d
```

Open:

- Frontend: [http://localhost:3000](http://localhost:3000)
- Backend direct: [http://localhost:8000](http://localhost:8000)
- API docs: [http://localhost:8000/docs](http://localhost:8000/docs)

Useful checks:

```powershell
docker compose ps
docker compose logs -f backend frontend data
```

### 4. Development Run With Hot Reload

```powershell
docker compose -f docker-compose.dev.yml up --build
```

This mode gives:

- Vite dev server for `frontend`
- `uvicorn --reload` for `backend`
- source mounts for frontend/backend/data

### 5. GPU Run For Message Impact Scoring

Use this only on machines with Docker GPU support:

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
```

This enables CUDA-first FinBERT inference in the backend container.

## Teammate Deployment Checklist

If a teammate clones this repo onto a new machine, this is the recommended path:

1. Install Docker Desktop and confirm `docker compose version`.
2. Clone the repository.
3. Copy in a valid root `.env`.
4. Run:

```powershell
docker compose up --build -d
```

5. Wait for health checks:

```powershell
docker compose ps
```

Healthy state should include:

- `db`
- `redis`
- `backend`
- `frontend`

`db-init` is expected to exit successfully after bootstrapping schema.

6. Verify the main routes:

```powershell
Invoke-WebRequest http://localhost:3000 -UseBasicParsing
Invoke-WebRequest http://localhost:3000/dashboard -UseBasicParsing
Invoke-WebRequest http://localhost:3000/analysis/messages -UseBasicParsing
Invoke-WebRequest http://localhost:8000/docs -UseBasicParsing
```

## Message Intelligence Notes

Current behavior:

- `News` is fully implemented.
- `Government` and `Social` remain structured stubs.
- The page reads saved results first.
- Auto-refresh is limited to the once-per-day noon window.
- Manual refresh remains available from the UI.
- Sparse assets can fall back to a buffered recent-history window instead of showing a false empty state.

Important routes:

- `GET /api/messages/news/summary`
- `GET /api/messages/news/feed`
- `GET /api/messages/news/coverage`
- `GET /api/messages/news/page`
- `POST /api/messages/news/refresh`
- `GET /api/messages/news/pipeline-status`

## Common Commands

Rebuild only frontend:

```powershell
docker compose build frontend
docker compose up -d frontend
```

Rebuild only backend:

```powershell
docker compose build backend
docker compose up -d backend
```

Full stack status:

```powershell
docker compose ps
```

Follow backend logs:

```powershell
docker compose logs -f backend
```

## Known Operational Notes

- `Signup.js` still has a pre-existing duplicate key warning for `influencerCode`.
- Optional upstream API outages or missing keys can reduce live data freshness, but the stack should still boot.
- The `data` container can log upstream ingestion failures without meaning the web app itself is down.
- Docker on Windows may occasionally recreate frontend containers with hashed names during rapid rebuild cycles; verify with `docker ps` rather than assuming the old container name persists.

## More Docker Details

For a fuller Docker guide, including verification steps and troubleshooting, see [DOCKER.md](C:/Users/pxp/Desktop/k/protfolio2/DOCKER.md).
