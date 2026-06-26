# Safeguard AI

**Multi-signal stock analysis platform — CS50 / CAPSTONE5703 Project**

Safeguard AI combines rule-based chart pattern recognition, machine-learning
forecasting, news/social sentiment, and fundamental data into a single technical
context for a stock. It detects **36 candlestick, chart, and harmonic patterns**
from OHLCV data across three timeframes (1h / 1d / 1wk), scores and aggregates
them into a Positive / Neutral / Negative outlook, enriches the result with an
ML ensemble and LLM commentary, and serves everything through a Flask API and a
React dashboard.

---

## Features

- **Pattern detection** — 36 detectors across three families: 10 candlestick,
  20 chart, and 6 harmonic (Fibonacci-based) patterns. Each detector exposes a
  `detect(df)` function and is registered in `pipeline/runner.py`.
- **Scoring & aggregation** — family-aware real-time scoring (`pipeline/scorer.py`)
  and batch scoring for the scheduler path, aggregated by weighted vote
  (candlestick = 1, harmonic = 2, chart = 3) into a composite technical context.
- **ML boosting & ensemble** — per-pattern, per-timeframe LightGBM models
  (`models/`, `pipeline/boost/`) plus an ensemble that blends technical,
  fundamental, and sentiment signals through a meta-learner
  (`ensemble_model/`).
- **News & social sentiment** — ingestion from NewsAPI, Finnhub, Alpha Vantage,
  Reddit, StockTwits, and X, scored with FinBERT / VADER and an LLM agent
  (`news_analysis/`).
- **Fundamentals** — financial metrics, events, and SEC/FRED-backed report
  summaries (`backend/report_fetcher.py`, `backend/routes/fundamentals.py`).
- **LLM commentary & deep reports** — natural-language commentary (Groq /
  Gemini) in `Layer3_model/`, and a streaming bull/bear deep report powered by
  the vendored `tradingagents` package.
- **Portfolio backtesting** — backtest engine and performance metrics in
  `portfolio/`.
- **Accounts & billing** — JWT auth, credit-based usage, and plan tiers
  (`backend/auth`, `backend/billing/`, `backend/routes/auth.py`,
  `backend/routes/billing.py`).
- **Background scheduler** — automatic fetch → detect → score → persist runs on
  the watchlist (1h, 1d, 1wk), periodic news refresh, and chart cleanup
  (`pipeline/scheduler.py`, started from `backend/app.py`).
- **React dashboard** — React 19 + Vite + Tailwind v4 SPA with landing, login,
  register, pricing, and app pages, candlestick charting, and i18n in 8 locales.

---

## Tech Stack

| Layer | Technologies |
|-------|--------------|
| Backend | Python, Flask, Flask-CORS, SQLAlchemy, psycopg2 (PostgreSQL / Neon) |
| ML / data | pandas, numpy, scikit-learn, LightGBM, yfinance, matplotlib |
| NLP / LLM | NLTK, FinBERT, VADER, OpenAI / Groq / Google Generative AI (Gemini) |
| Async / queue | APScheduler, Redis + RQ (optional; in-process fallback) |
| External data | Yahoo Finance, NewsAPI, Finnhub, Alpha Vantage, FRED, SEC, Reddit, StockTwits, X |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS v4, React Router, axios, i18next |

---

## Project Structure

```
CS50_6/
├── README.md
├── docker-compose.backend.yml      # Optional Redis service for the distributed queue
├── docs/                           # API contract, architecture, and design notes
├── frontend/                       # React + Vite + Tailwind dashboard
│   └── src/
│       ├── components/             # KLineChart, panels, cards, modals
│       ├── pages/                  # Landing, Login, Register, Pricing, Home
│       ├── services/               # Axios API + auth layer
│       ├── locales/                # i18n translations (8 languages)
│       └── types/                  # TypeScript type definitions
├── pattern_test_output/            # Sample pattern-detection chart images
└── Safeguard/                      # Python backend and detection engine
    ├── backend/                    # Flask app (entry point: app.py)
    │   ├── routes/                 # Blueprint route modules
    │   └── billing/                # Auth + billing service
    ├── db/                         # Database connection, writers, migrations
    ├── detect/                     # Shared detection utilities (pivots, slope, etc.)
    ├── patterns/                   # Pattern implementations
    │   ├── candlestick/            # 10 candlestick patterns
    │   ├── chart/                  # 20 chart patterns
    │   └── harmonic/               # 6 harmonic patterns
    ├── pipeline/                   # Detection orchestration, scoring, scheduler
    │   └── boost/                  # Per-pattern LightGBM feature/label/train/predict
    ├── ensemble_model/             # Multi-signal ensemble + meta-learner
    ├── news_analysis/              # News/social ingestion, sentiment, agent scoring
    ├── Layer3_model/               # LLM commentary generation
    ├── portfolio/                  # Backtesting engine and metrics
    ├── vendor/tradingagents/       # Vendored bull/bear research agents
    ├── models/                     # Trained model artifacts (.pkl)
    ├── data/                       # CSV snapshots and generated charts
    └── test/                       # Pattern validation and API system tests
```

---

## Getting Started

### Prerequisites

- Python 3.11+ and Node.js 18+
- A PostgreSQL database (the project uses Neon)
- (macOS only) `libomp` for the LightGBM/ensemble runtime: `brew install libomp`
- (Optional) Redis for the distributed detection queue

### 1. Configure environment variables

Create `Safeguard/.env` with at least a `DATABASE_URL`. Other keys enable
optional features:

```env
DATABASE_URL=postgresql://...
DATABASE_URL_NEWS=postgresql://...      # separate news store (optional)
NEWS_API_KEY=...                        # NewsAPI
FINNHUB_API_KEY=...
ALPHA_VANTAGE_API_KEY=...
FRED_API_KEY=...
SEC_USER_AGENT=...
GROQ_API_KEY=...                        # LLM commentary (Groq)
GEMINI_API_KEY=...                      # LLM commentary (Gemini)
LLM_PROVIDER=groq
REDIS_URL=                              # leave empty for in-process fallback
```

### 2. Backend (Terminal 1)

```bash
cd Safeguard
pip install -r requirements.txt
python backend/app.py
```

The API server starts at `http://localhost:5001`. On boot it warms the ensemble
model cache and starts a background scheduler (1h / 1d / 1wk pattern refresh,
3-hourly news refresh, and daily chart cleanup).

Detection runs in-process, so **no separate worker is required** — it falls back
automatically when no RQ worker is online. For the optional distributed queue,
start Redis (`docker compose -f docker-compose.backend.yml up -d`), set
`REDIS_URL`, and run `python backend/worker.py`.

For a faster development start, disable the background work:

```bash
SAFEGUARD_DISABLE_SCHEDULER=1 SAFEGUARD_BULK_REFRESH_MODE=off python backend/app.py
```

### 3. Frontend (Terminal 2)

```bash
cd frontend
npm install
npm run dev
```

The dev server starts at `http://localhost:3100` and proxies `/api` to the
backend. Open `http://localhost:3100` in your browser; the dashboard lives at
`/app`.

> Note: this project was merged into the SafeCapitAI-1 repo as a self-contained
> module under `CS50_6/`. The frontend dev port was moved from 3000 to **3100**
> so it does not clash with the SafeCapitAI-1 frontend (port 3000). The backend
> still runs on port 5001.

---

## API Overview

All routes are served from `http://localhost:5001`. Selected endpoints:

| Area | Endpoints |
|------|-----------|
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/verify-token`, `POST /auth/dev-token` |
| Billing | `GET /billing/status`, `POST /billing/demo/add-credits`, `POST /billing/demo/set-plan` |
| Detection | `POST /run-detection` (202 async), `GET /run-detection/status/<job_id>`, `GET /detection/cached` |
| Patterns | `GET /patterns`, `GET /patterns/summary`, `GET /patterns/recent-boosted`, `PUT/DELETE /pattern/<id>` |
| Market | `GET /kline`, `GET /watchlist`, `GET /watchlist/quotes`, `GET /charts`, `GET /charts/<family>/<filename>` |
| Social | `GET /news`, `GET /reddit`, `GET /x_posts`, `POST /refresh/news`, `POST /refresh/social` |
| Fundamentals | `GET /metrics`, `GET /events`, `GET /financial-events`, `GET /score`, `GET /report-summary` |
| Ensemble | `GET /ensemble/performance`, `GET /ensemble/performance/all` |
| Commentary / Reports | `GET /commentary`, `POST /deep-report/stream`, `GET /agent/score`, `GET /portfolio/snapshot` |

See `docs/API_CONTRACT.md` for full request/response schemas.

---

## Testing

Pattern validation and backend API system tests live under `Safeguard/test/`.
Run from the `Safeguard` directory:

```bash
cd Safeguard
python -m pytest test/system -q     # API system tests
python -m pytest test/pattern -q    # pattern-detection unit/integration tests
```

The system suite covers health, authentication, market, billing, async
detection, social, fundamentals, commentary, and deep-report streaming
endpoints.

---

## Encoding & Line Endings

All source files **must be saved as UTF-8 without BOM**. Two mechanisms enforce
this so the May-2026 GBK round-trip regression cannot recur:

1. [`.editorconfig`](./.editorconfig) — configures editors (VS Code, PyCharm,
   etc.) to open and save files as UTF-8 with LF line endings.
2. [`.gitattributes`](./.gitattributes) — tells Git to commit files in UTF-8
   regardless of the local checkout and marks binary artifacts so they are
   never normalized.


---

## Documentation

Further design and reference material is in `docs/`:

- `architecture.md` — system architecture
- `Technical Specifications.md` — pattern definitions and scoring
- `API_CONTRACT.md` — REST contract and database schema
