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

## Pattern Signal Research Branches

Two branches preserve the existing Chart Pattern UI while developing the V2
pattern signal. Their current runtime scope is different from their research
scope, so use the following status when demonstrating them:

| Branch | What the Chart Pattern API serves | Current UI status |
| --- | --- | --- |
| `v2-signal-rulebase` | Live `/run-detection` jobs return the V2 actionable rule-based `final` and `score`, while retaining the legacy result for diagnostics. | The headline direction badge receives V2 `final`. Some numeric confidence/timeframe fields can still come from the legacy database cache. |
| `v2-signal-lightgbm` | Inherits the same V2 rule-based production adapter. Rolling LightGBM aggregation, multi-horizon timing, and percentile calibration are currently offline research runners only. | It is **not yet a LightGBM-powered frontend demo**. A serving model, synchronized universe score cache, and API integration are still required. |

The visible pattern list and K-line markers remain backed by the legacy
`detected_patterns` records produced by `pipeline.runner.run_all_patterns`.
They are not the complete PatternSignalCandidateV2/AOI evidence set used by the
V2 aggregation engine. AOI is intentionally internal and is not displayed in
the frontend in these branches.

### Test the integrated Chart Pattern module

Choose the branch and rebuild the Docker services:

```powershell
git switch v2-signal-rulebase
# or: git switch v2-signal-lightgbm
docker compose up --build -d
```

Open the main gateway at [http://localhost:3000/chart/](http://localhost:3000/chart/)
(or the configured `FRONTEND_PORT`). A manual refresh in this module calls the
Flask Chart Pattern backend through `/chart-api/run-detection` and executes the
live detection path.

Do not use the root application's `/analysis` chart-pattern summary as proof of
V2 signal integration. That page calls the separate FastAPI
`/api/chart-pattern/summary` endpoint and continues to display database-backed
legacy pattern summaries.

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

## Product integration boundary (2026-08-12)

> This section supersedes any earlier wording that may imply the research signals are already connected to the production Chart Pattern UI.

The `v2-signal-rulebase` and `v2-signal-lightgbm` branches currently contain algorithm and backtest research. They do **not** yet provide an end-to-end replacement for the signal displayed by the production frontend.

### Why the current product interface is insufficient

- The existing `/chart-api/run-detection` workflow is centered on one ticker per request and the legacy result/cache contract.
- The proposed product score combines 4h, 1d, 5d, and 10d components.
- Both the rule-based and LightGBM versions require their own raw composite score to be converted into a same-decision-time cross-sectional percentile.
- An exact percentile requires a versioned asset universe and a batch snapshot containing raw scores for every eligible asset. It cannot be derived honestly from a single-ticker request.
- The production asset universe could not be verified through the current public interface. At the time of review, `/chart-api/watchlist` returned `502 Bad Gateway`, while the historical RDS endpoint had already been retired after the database migration.
- The current system has no confirmed production contract for universe versioning, batch score orchestration, score-cache freshness, or model retraining ownership.

For these reasons, no further frontend/backend integration is included in this research branch. Existing product displays and pattern visualizations remain unchanged.

### Research that remains valid

- The V2 Pattern-AOI pipeline and candidate construction remain available for experiments.
- The rule-based multi-horizon specification remains the transparent benchmark.
- The rolling LightGBM aggregation results remain the recommended ML research direction.
- The intended display calibration remains a 0-100 cross-sectional percentile, calculated separately for each engine. Rule-based and LightGBM scores must never share a calibration distribution.

### Client decisions required before product integration

1. Define the official and versioned equity universe.
2. Assign ownership of the production database and batch scheduler.
3. Define when a cross-sectional snapshot is complete and how long it remains fresh.
4. Define the rolling LightGBM retraining and model-promotion schedule.
5. Approve the frontend/API signal contract, including score timestamp, universe size, engine version, and partial-data behavior.
6. Decide how tickers outside the official universe should be displayed.

Until these decisions are made, the backtest outputs should be treated as research evidence rather than a production frontend signal.

## Temporary raw-score frontend integration (2026-08-12)

This branch now implements the limited single-asset integration agreed after the product-boundary review.

- The displayed result is a four-component 4h/1d/5d/10d raw composite score on a 0-100 scale.
- `50` is neutral. The score is explicitly uncalibrated and is neither a probability nor a cross-sectional percentile.
- The score may cluster near 50 and should be presented to the client with this limitation.
- The rule-based branch displays the rule-based raw score; the LightGBM branch displays the LightGBM raw score. Their scales must not be treated as interchangeable.
- A live detection response returns the V2 pattern candidates actually supplied to aggregation, including source horizon and eligibility metadata.
- Existing database-backed historical patterns and legacy chart images are retained. AOI visualization and chart-renderer replacement remain out of scope.
- Exact cross-sectional percentile calibration remains deferred until the client defines a production universe and batch snapshot service.

This temporary integration supersedes only the statement that no frontend signal is connected. All cross-sectional and infrastructure limitations in the preceding section remain in force.

### LightGBM deployment bundle in this branch

The `v2-signal-lightgbm` branch additionally ships four frozen latest-rolling LightGBM boosters for 4h, 1d, 5d and 10d targets. The models were built from cached V2 aggregation feature panels, so bundle refresh does not rerun pattern detection. Each model uses only label-mature observations from its configured latest rolling window. The production adapter applies `tanh(prediction_z)` and the frozen 1/6, 1/6, 1/3 and 1/3 weights to produce the temporary uncalibrated single-asset score.

The model manifest records training support, model-as-of timestamps, selected features and target clipping. These files support inference only; they do not solve cross-sectional calibration or replace the need for a production model-promotion schedule.
