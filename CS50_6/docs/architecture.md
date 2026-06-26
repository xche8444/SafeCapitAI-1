# Safeguard — Project Architecture

## Overview

Safeguard is a chart pattern recognition and technical context engine. The system detects candlestick, chart, and harmonic patterns from OHLC data across three timeframes (1h / 1d / 1wk), scores them via trend alignment and a per-pattern ML boost layer, and aggregates the most recent 5 detected patterns into a Positive / Neutral / Negative technical context. The pattern signal is then combined with news / social sentiment and fundamentals through an ensemble layer and surfaced with LLM commentary.

The system has two execution paths sharing the same pipeline:

1. **API path** — the user triggers `/run-detection` from the frontend; the backend enqueues the job and immediately returns a `job_id` (202 Accepted); the frontend polls `/run-detection/status/<job_id>` for results
2. **Scheduler path** — a background scheduler runs the full pipeline on the watchlist for each timeframe (1h hourly, 1d daily, 1wk weekly), plus periodic news refresh and chart cleanup

Core steps for both paths:

```
Fetch OHLCV (interval-aware) → write market_data
→ detect patterns (runner.py)
→ real-time score + filter (scorer.py)
→ ML boost gate (pipeline/boost/) — final_score = base_score × gate_multiplier
→ aggregate (aggregator.py)
→ batch write detected_patterns → update pattern_context_last5
→ generate candlestick chart PNG (visualization.py, API path only)
```

---

## Directory Structure

```
CS50_6-1/
├── README.md
├── docker-compose.backend.yml     # Optional Redis service for the distributed queue
├── docs/                          # Documentation
├── frontend/                      # React frontend dashboard
└── Safeguard/                     # Python backend and detection engine
    ├── .env                       # Environment variables (DATABASE_URL, API keys)
    ├── requirements.txt           # Python dependencies
    ├── pyproject.toml             # Package config (supports pip install -e .)
    ├── migrate.py                 # Database schema migrations
    ├── backend/                   # Flask API server
    │   ├── app.py                 # Entry point: creates app, registers Blueprints
    │   ├── routes/                # Route Blueprints (one module per area)
    │   ├── billing/               # Auth + billing service
    │   └── worker.py              # Optional RQ worker for the distributed queue
    ├── db/                        # Database connection and write layer
    ├── detect/                    # Shared detection utility functions
    ├── patterns/                  # Pattern implementations (36 patterns)
    ├── pipeline/                  # Detection orchestration and scheduling
    │   └── boost/                 # Per-pattern, per-timeframe LightGBM boost layer
    ├── ensemble_model/            # Multi-signal ensemble + meta-learner
    ├── news_analysis/             # News/social ingestion, sentiment, agent scoring
    ├── Layer3_model/              # LLM commentary generation
    ├── portfolio/                 # Backtesting engine and metrics
    ├── vendor/tradingagents/      # Vendored bull/bear research agents
    ├── models/                    # Trained model artifacts (.pkl)
    ├── test/                      # Pattern validation and API system tests
    └── data/                      # CSV data snapshots and generated candlestick PNGs
        └── charts/                # visualization.py output (score ≥ 0.70)
            ├── candlestick/       # Candlestick pattern charts
            ├── chart/             # Chart pattern charts
            └── harmonic/          # Harmonic pattern charts
```

---

## Safeguard/backend/ — Flask API Server

Launch with: `python backend/app.py` (port 5001). On boot the app warms the ensemble model cache and starts an in-process background scheduler.

| File | Responsibility |
|------|------|
| `app.py` | Creates the Flask app, loads `.env`, registers Blueprints, starts the background scheduler |
| `service.py` | Business layer: pattern CRUD operations (`save_pattern`, `save_patterns_batch`); writes delegated to `db/writer.py` |
| `detection_tasks.py` | Async detection task queue: `ThreadPoolExecutor` manages background detection jobs (with optional RQ fallback); provides `enqueue_detection_job()` / `get_job_status()` |
| `routes/auth.py` | `/auth/register`, `/auth/login`, `/auth/me`, `/auth/verify-token`, `/auth/dev-token` — JWT auth |
| `routes/billing.py` | `/billing/status`, `/billing/demo/add-credits`, `/billing/demo/set-plan` — plan tiers and credit balance |
| `routes/patterns.py` | `/patterns`, `/patterns/summary`, `/patterns/recent-boosted`, `/pattern/<id>`, `/detection/cached`, `/run-detection` (202 async), `/run-detection/status/<job_id>` |
| `routes/market.py` | `/kline`, `/watchlist`, `/watchlist/quotes`, `/charts`, `/charts/<family>/<filename>` |
| `routes/social.py` | `/news`, `/reddit`, `/x_posts`, `/refresh/news`, `/refresh/social` |
| `routes/fundamentals.py` | `/metrics`, `/events`, `/financial-events`, `/score`, `/score/update`, `/report-summary`, `/report-summary/generate` |
| `routes/commentary.py` | `/commentary` — LLM-generated technical commentary (Layer 3) |
| `routes/deep_report.py` | `/deep-report/stream` — streaming bull/bear deep report (vendored `tradingagents`) |
| `routes/ensemble.py` | `/ensemble/performance`, `/ensemble/performance/all` |
| `routes/agent.py` | `/agent/score`, `/portfolio/snapshot` |

### `/run-detection` Async Request Flow

```
Frontend POST /run-detection
  → parameter validation (symbol format)
  → enqueue_detection_job(symbol)          # returns job_id, 202 Accepted
  ↓ (background thread)
  → fetch_ohlcv(symbol)                    # fetch OHLCV
  → upsert_market_data(symbol, df)         # write to market_data
  → run_all_patterns(symbol, df)           # detect all 36 patterns
  → score_and_filter(raw_results, df, interval)  # family-aware scoring + threshold filter (scorer.py)
  → boost_all(results, df, interval)       # ML boost gate (boost_runner.py)
  → aggregate_results(results)             # weighted vote aggregation
  → save_patterns_batch(results)           # batch write to detected_patterns
  → build_context_for_ticker(symbol)       # update last-5-pattern context
  → _generate_charts(symbol, results, df)  # generate candlestick PNG (non-fatal)

Frontend GET /run-detection/status/<job_id>
  → returns {status, result} (pending / running / done / failed)
```

---

## Safeguard/db/ — Database Layer

All database access goes through this package. Uses psycopg2 to connect to PostgreSQL (Neon).

| File | Responsibility |
|------|------|
| `connection.py` | Single entry point for database connections (`get_connection()`) |
| `writer.py` | Write operations: `upsert_market_data()`, `insert_detected_pattern()` |
| `db_detected_patterns.py` | Offline CLI tool: batch-sync `detected_patterns.csv` to the database |

### Database Tables

| Table | Purpose |
|------|------|
| `market_data` | OHLCV price data stored by ticker/timestamp/interval |
| `detected_patterns` | All detected patterns with scores, trend, and quality notes |
| `pattern_context_last5` | Aggregated technical context for each stock's most recent 5 patterns |
| `assets` | Watchlist (ticker + company name) |

---

## Safeguard/detect/ — Detection Utility Functions

Low-level calculation modules shared by all pattern detectors.

| File | Responsibility |
|------|------|
| `utils.py` | Centralised `_Config` dataclass containing all tunable thresholds for each pattern family |
| `pivots.py` | Pivot point detection (swing highs/lows) |
| `slope.py` | Linear regression slope calculation |
| `momentum.py` | Momentum indicators |
| `before.py` | Prior trend analysis |
| `after.py` | Subsequent trend analysis |

---

## Safeguard/patterns/ — Pattern Implementations

36 patterns total, divided into 3 families. Each module exposes a `detect(df)` function.

### patterns/candlestick/ (10 candlestick patterns)

Single or multi-bar reversal/continuation patterns.

| Module | Pattern |
|------|------|
| `bullish_engulfing.py` | Bullish Engulfing |
| `bearish_engulfing.py` | Bearish Engulfing |
| `doji.py` | Doji |
| `hammer.py` | Hammer |
| `inv_hammer.py` | Inverted Hammer |
| `shooting_star.py` | Shooting Star |
| `spinning_top.py` | Spinning Top |
| `morning_star.py` | Morning Star |
| `evening_star.py` | Evening Star |
| `harami.py` | Harami |

### patterns/chart/ (20 chart patterns)

Structural chart patterns spanning multiple candlesticks.

| Module | Pattern |
|------|------|
| `head_shoulders.py` | Head & Shoulders |
| `inv_head_shoulders.py` | Inverse Head & Shoulders |
| `double_top.py` | Double Top |
| `double_bottom.py` | Double Bottom |
| `triple_top.py` | Triple Top |
| `triple_bottom.py` | Triple Bottom |
| `ascending_triangle.py` | Ascending Triangle |
| `descending_triangle.py` | Descending Triangle |
| `symmetrical_triangle.py` | Symmetrical Triangle |
| `flag.py` | Flag |
| `pennant.py` | Pennant |
| `rising_wedge.py` | Rising Wedge |
| `falling_wedge.py` | Falling Wedge |
| `cup_and_handle.py` | Cup & Handle |
| `rectangle.py` | Rectangle |
| `megaphone.py` | Megaphone |
| `diamond_top.py` | Diamond Top |
| `diamond_bottom.py` | Diamond Bottom |
| `ascending_channel.py` | Ascending Channel |
| `descending_channel.py` | Descending Channel |

### patterns/harmonic/ (6 harmonic patterns)

Harmonic patterns based on Fibonacci ratios.

| Module | Pattern |
|------|------|
| `gartley.py` | Gartley |
| `bat.py` | Bat |
| `butterfly.py` | Butterfly |
| `crab.py` | Crab |
| `cypher.py` | Cypher |
| `shark.py` | Shark |

---

## Safeguard/pipeline/ — Detection Orchestration Layer

Coordinates the full detection → scoring → persistence pipeline.

| File | Responsibility |
|------|------|
| `runner.py` | Core detection layer: `PATTERN_REGISTRY` registers all 36 patterns; `run_all_patterns()` calls each module's `detect()` and constructs database records |
| `scorer.py` | Family-aware scoring layer used by both API and scheduler paths: receives raw patterns + interval, scores by family and filters low-quality patterns |
| `boost_runner.py` | ML boost gate (`boost_all()`): loads per-pattern, per-timeframe LightGBM models from `pipeline/boost/` and multiplies `base_score` by a confidence-derived gate to produce `final_score` |
| `aggregator.py` | Weighted vote aggregation: candlestick=1, harmonic=2, chart=3 → bullish/bearish/neutral |
| `context_builder.py` | Reads the most recent 5 patterns per ticker, computes a composite Positive/Neutral/Negative context, writes to `pattern_context_last5` |
| `context_predictor.py` | Loads per-interval `context_predictor_{interval}.pkl` models used by `context_builder` |
| `scheduler.py` | Background scheduler: `run_1h()` hourly, `run_1d()` after daily market close, `run_1wk()` after Friday close; also schedules periodic news refresh and chart cleanup |
| `fetcher.py` | Yahoo Finance OHLCV data fetch (interval-aware); outputs a standardised DataFrame |
| `observability.py` | Lightweight observability utility: `new_run_id()`, `log_event()` (structured JSON logging), timing stats; shared by scheduler / API |
| `visualization.py` | Generates Matplotlib candlestick PNG charts, saved to `data/charts/{family}/`; only generates if score ≥ 0.70 |

### Scoring Logic

`scorer.py` applies differentiated scoring by family, then `boost_runner.boost_all()` adjusts the score with the ML boost gate:

```
Candlestick three sub-groups:
  Group A (single-bar directional: Hammer / Inverted Hammer / Shooting Star)
      score = 0.35 + shape_bonus(≤0.30) + pre_trend(0.25) + post_trend(0.10)   threshold 0.60
  Group B (multi-bar directional: Engulfing / Morning Star / Evening Star)
      score = 0.40 + shape_bonus(≤0.25) + pre_trend(0.25) + post_trend(0.10)   threshold 0.55
  Group C (neutral/indecision: Doji / Spinning Top / Harami)
      score = 0.40 + shape_bonus(≤0.20) + trend_clarity(0.20)                   threshold 0.65

Chart:    shape_fit × 0.40 + pre_trend × 0.35 + post_trend × 0.25              threshold 0.55
Harmonic: 0.40 (base) + 0.30 (prior trend) + 0.30 (subsequent trend)           threshold 0.40

ML boost gate (per-pattern, per-timeframe LightGBM):
final_score = base_score × gate_multiplier(model_confidence)
```

---

## Safeguard/test/ — Validation Scripts

| File | Responsibility |
|------|------|
| `test_candlestick.py` | Candlestick family focused tests: three-group scoring unit tests + TA-Lib cross-validation (precision / recall); outputs `test_candlestick_report.txt` |
| `test_chart.py` | Chart family integration tests: synthetic data recall/FPR benchmarks + visualisation validation; outputs `test_chart_results.csv` and PNGs |
| `test_harmonic.py` | Harmonic family integration tests: constructs synthetic sequences with exact Fibonacci ratios to validate all 6 patterns + false positive tests; outputs `test_harmonic_results.csv` |
| `test_scorer.py` | Three-family scoring system integration tests: unit tests + runner→scorer full flow + threshold sensitivity + TA-Lib cross-validation; outputs `scorer_test_report.txt` |
| `test/system/` | Backend API system tests: health, authentication, market, billing, async detection, social and Layer 3 endpoint security behaviour |

---

## frontend/ — React Frontend Dashboard

Vite + React 19 + TypeScript + Tailwind CSS v4. Dev server port 3000; API proxied to backend.

### Source Files

| File | Responsibility |
|------|------|
| `main.tsx` | React entry point |
| `App.tsx` | Route configuration: single `/` route, `Layout` → `Home` |
| `index.css` | Tailwind imports and CSS variables |
| `services/api.ts` | Unified Axios API layer (baseURL: `/api`, forwarded to backend via Vite proxy) |
| `types/index.ts` | TypeScript interface definitions and pattern catalogue |

### Components

| Component | Responsibility |
|------|------|
| `Layout.tsx` | App shell: top navigation bar, dark/light theme toggle, `<Outlet>` |
| `KLineChart.tsx` | Custom SVG candlestick chart with drag-pan and scroll-zoom |
| `WatchlistPanel.tsx` | Scrollable watchlist with real-time quotes; click to select a stock |
| `ResultsPanel.tsx` | Detection results display: composite score, timeframe analysis, AI commentary |
| `NewsPanel.tsx` | News articles from NewsAPI |
| `SocialPanel.tsx` | Reddit posts related to the selected stock |
| `PatternsPanel.tsx` | Summary of recently detected patterns |
| `DashboardCard.tsx` | Reusable bordered card container |
| `TrendBadge.tsx` | Small badge (Positive / Neutral / Negative) |

### Pages

| Page | Responsibility |
|------|------|
| `Home.tsx` | Main dashboard: composes all panels, manages state for the currently selected stock |

### Data Flow

```
Home.tsx
  ├── fetchWatchlist()     → WatchlistPanel (user selects a stock)
  ├── fetchKlineData()     → KLineChart (by ticker + interval)
  ├── runDetection()       → ResultsPanel + PatternsPanel
  ├── fetchNews()          → NewsPanel
  └── fetchReddit()        → SocialPanel

All API calls go through services/api.ts → Vite proxy (/api) → Flask backend (:5001)
```

---

## docs/ — Documentation

| File | Content |
|------|------|
| `architecture.md` | This file |
| `Technical Specifications.md` | Pattern definitions, scoring formulas, validation methods |
| `API_CONTRACT.md` | REST API contract: endpoints, request/response schemas, database reference |
