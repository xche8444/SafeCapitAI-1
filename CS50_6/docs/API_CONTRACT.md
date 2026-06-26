# Safeguard API Contract

> **Base URL:** `http://127.0.0.1:5001`
> **Content-Type:** `application/json`

---

## Table of Contents

### Core (detailed schemas below)

| # | Endpoint | Method | Description |
|---|----------|--------|-------------|
| 1 | `/kline` | GET | Fetch K-line (candlestick) data |
| 2 | `/run-detection` | POST | Submit a pattern detection job (async) |
| 3 | `/run-detection/status/<job_id>` | GET | Poll detection job status |
| 4 | `/patterns` | GET | Fetch saved patterns (with optional filters) |
| 5 | `/pattern/:id` | PUT | Update a pattern record |
| 6 | `/pattern/:id` | DELETE | Delete a pattern record |
| 7 | `/watchlist` | GET | Fetch watchlist (names only) |
| 8 | `/watchlist/quotes` | GET | Fetch watchlist real-time quotes |
| 9 | `/news` | GET | Fetch stock-related news |
| 10 | `/reddit` | GET | Fetch related Reddit posts |
| 11 | `/charts` | GET | List generated pattern chart images |
| 12 | `/charts/<family>/<filename>` | GET | Fetch a single chart PNG |

### Additional endpoints (concise reference, see section 13)

| Group | Endpoints |
|-------|-----------|
| **Auth** (JWT) | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `POST /auth/verify-token`, `POST /auth/dev-token` |
| **Billing** | `GET /billing/status`, `POST /billing/demo/add-credits`, `POST /billing/demo/set-plan` |
| **Detection extras** | `GET /patterns/summary`, `GET /patterns/recent-boosted`, `GET /detection/cached` |
| **Social extras** | `GET /x_posts`, `POST /refresh/news`, `POST /refresh/social` |
| **Fundamentals** | `GET /metrics`, `GET /events`, `GET /financial-events`, `GET /score`, `POST /score/update`, `GET /report-summary`, `POST /report-summary/generate` |
| **Commentary / Reports** | `GET /commentary`, `POST /deep-report/stream` |
| **Ensemble** | `GET /ensemble/performance`, `GET /ensemble/performance/all` |
| **Agent** | `GET /agent/score`, `GET /portfolio/snapshot` |

---

## 1. Fetch K-Line Data

```
GET /kline?symbol={symbol}&interval={interval}
```

**Query Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `symbol` | string | No | `USO` | Stock ticker symbol |
| `interval` | string | No | `1h` | Candlestick interval; options: `1h`, `1d`, `1wk`, `1mo`, `3mo` |

**Response: `200 OK` — `KlineDataPoint[]`**

```json
[
  {
    "date":   "2026-04-14",
    "time":   1744588800,
    "open":   150.25,
    "high":   152.30,
    "low":    149.80,
    "close":  151.90,
    "volume": 3200000
  }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `date` | string | Date/time string. Format is `YYYY-MM-DD HH:MM` for `1h`, otherwise `YYYY-MM-DD` |
| `time` | number | Unix timestamp (seconds) |
| `open` | number | Opening price |
| `high` | number | Highest price |
| `low` | number | Lowest price |
| `close` | number | Closing price |
| `volume` | number | Trading volume |

**Data source:** Data is read from the `market_data` database table first (which now stores `1h` / `1d` / `1wk` rows populated by the scheduler); falls back to yfinance if a row is unavailable. `1mo` / `3mo` always use yfinance.

---

## 2. Submit Pattern Detection Job

```
POST /run-detection
```

Detection runs asynchronously. A `job_id` is returned immediately; the client must poll via endpoint 3 for results.

**Request Body (JSON):**

```json
{ "symbol": "AAPL", "interval": "1h" }
```

| Field | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| `symbol` | string | No | `USO` | Stock ticker symbol (can also be passed as a query param) |
| `interval` | string | No | `1h` | Detection timeframe: `1h`, `1d`, or `1wk` (also accepted as a query param) |

**Response: `202 Accepted`**

```json
{
  "job_id":  "a1b2c3d4...",
  "status":  "accepted",
  "message": "Detection started for AAPL. Poll /run-detection/status/a1b2c3d4..."
}
```

**Side effects:** On completion, detected patterns are written to the `detected_patterns` table, 1h K-line data is written to the `market_data` table, and pattern chart PNGs are generated in the `data/charts/` directory.

---

## 3. Poll Detection Job Status

```
GET /run-detection/status/<job_id>
```

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `job_id` | string | Job ID returned by endpoint 2 |

**Response: `200 OK`**

Job queued (`status = "pending"`):

```json
{
  "job_id":      "a1b2c3d4...",
  "symbol":      "AAPL",
  "status":      "pending",
  "created_at":  "2026-04-18T10:00:00Z",
  "started_at":  null,
  "finished_at": null,
  "error":       null,
  "result":      null
}
```

Job running (`status = "running"`):

```json
{
  "job_id":      "a1b2c3d4...",
  "symbol":      "AAPL",
  "status":      "running",
  "created_at":  "2026-04-18T10:00:00Z",
  "started_at":  "2026-04-18T10:00:01Z",
  "finished_at": null,
  "error":       null,
  "result":      null
}
```

Job completed (`status = "done"`):

```json
{
  "job_id":      "a1b2c3d4...",
  "symbol":      "AAPL",
  "status":      "done",
  "created_at":  "2026-04-18T10:00:00Z",
  "started_at":  "2026-04-18T10:00:01Z",
  "finished_at": "2026-04-18T10:00:45Z",
  "error":       null,
  "result": {
    "patterns": [
      { "pattern": "Bullish Engulfing", "signal": "bullish", "family": "candlestick" }
    ],
    "final":          "bullish",
    "score":          3,
    "details":        ["+3 (Bullish Engulfing)"],
    "interpretation": "AAPL: Overall bullish trend based on weighted multi-timeframe analysis"
  }
}
```

Job failed (`status = "failed"`):

```json
{
  "job_id":      "a1b2c3d4...",
  "symbol":      "AAPL",
  "status":      "failed",
  "created_at":  "2026-04-18T10:00:00Z",
  "started_at":  "2026-04-18T10:00:01Z",
  "finished_at": "2026-04-18T10:00:05Z",
  "error":       "Traceback (most recent call last):\n...",
  "result":      null
}
```

**Job state transitions:** `pending` → `running` → `done` / `failed`

> The job queue is managed by `ThreadPoolExecutor(max_workers=2)`, allowing at most 2 concurrent detection jobs. Additional jobs are queued (`pending`).

**`result` field reference (when `status = "done"`):**

| Field | Type | Description |
|-------|------|-------------|
| `patterns` | array | List of patterns that passed scoring filters |
| `patterns[].pattern` | string | Pattern name (matches the `pattern_name` field) |
| `patterns[].signal` | string | Signal direction: `bullish` / `bearish` / `neutral` |
| `patterns[].family` | string | Pattern family: `candlestick` / `chart` / `harmonic` |
| `final` | string | Overall signal direction: `bullish` / `bearish` / `neutral` |
| `score` | integer | Sum of weighted scores (`candlestick=±1`, `harmonic=±2`, `chart=±3`; can be negative) |
| `details` | string[] | Per-pattern score breakdown, e.g. `"+3 (Head and Shoulders)"` |
| `interpretation` | string | Fixed format: `"{symbol}: Overall {final} trend based on weighted multi-timeframe analysis"` |

**`404 Not Found`** (when `job_id` does not exist):

```json
{ "error": "job not found" }
```

---

## 4. Fetch Saved Patterns

```
GET /patterns?ticker={ticker}&limit={limit}&interval={interval}
```

**Query Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `ticker` | string | No | — (all tickers) | Filter by stock ticker symbol |
| `limit` | number | No | `200` | Maximum number of results to return (range: 1–1000) |
| `interval` | string | No | — (all intervals) | Filter by timeframe: `1h`, `1d`, or `1wk` |

**Response: `200 OK` — `SavedPattern[]`**

```json
[
  {
    "id":       1,
    "name":     "bullish_engulfing",
    "signal":   "bullish",
    "time":     "2026-04-14T10:00:00",
    "end_time": "2026-04-14T11:00:00",
    "score":    0.85
  }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `id` | number | Database primary key |
| `name` | string | Pattern name (maps to `pattern_name` column) |
| `signal` | string | Signal direction (maps to `direction` column) |
| `time` | string | Pattern start time (maps to `pattern_start_time`) |
| `end_time` | string \| null | Pattern end time (maps to `pattern_end_time`) |
| `score` | number \| null | Quality score |

---

## 5. Update a Pattern Record

```
PUT /pattern/:id
```

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | number | Pattern record ID |

**Request Body:**

```json
{
  "name":   "updated_pattern_name",
  "time":   "2026-04-14T10:00:00",
  "signal": "bearish"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `name` | string | No | New pattern name |
| `time` | string | No | New start time |
| `signal` | string | No | New signal direction |

**Response: `200 OK`**

```json
{ "message": "updated" }
```

---

## 6. Delete a Pattern Record

```
DELETE /pattern/:id
```

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `id` | number | Pattern record ID |

**Response: `200 OK`**

```json
{ "message": "deleted" }
```

---

## 7. Fetch Watchlist

```
GET /watchlist
```

Returns ticker symbols and company names **without real-time prices**. Use endpoint 8 for prices.

**Response: `200 OK` — `WatchlistItem[]`**

```json
[
  { "symbol": "AAPL", "name": "Apple Inc." }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `symbol` | string | Stock ticker symbol |
| `name` | string | Company name |

**Data source:** Reads from the `assets` database table; falls back to 10 default stocks if no data is present.

---

## 8. Fetch Watchlist Real-Time Quotes

```
GET /watchlist/quotes
```

Concurrently fetches the latest price and daily change for all watchlist stocks via yfinance. **Response may be slow** — call separately from endpoint 7.

**Response: `200 OK` — `WatchlistQuote[]`**

```json
[
  { "symbol": "AAPL", "price": 178.52, "change": 1.23 }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `symbol` | string | Stock ticker symbol |
| `price` | number \| null | Latest closing price (2 decimal places); `null` on fetch failure |
| `change` | number \| null | Daily percentage change (2 decimal places); `null` on fetch failure |

---

## 9. Fetch Stock News

```
GET /news?symbol={symbol}
```

**Query Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `symbol` | string | No | `AAPL` | Stock ticker symbol |

**Response: `200 OK` — `NewsArticle[]` (up to 5 articles; titles containing non-ASCII characters are filtered out)**

```json
[
  {
    "title":       "Apple Reports Record Revenue",
    "source":      "Bloomberg",
    "url":         "https://...",
    "time":        "2026-04-14T08:30:00Z",
    "description": "Apple Inc. reported..."
  }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `title` | string | Article title |
| `source` | string | Source name |
| `url` | string | Link to the original article |
| `time` | string | Publication time (ISO 8601) |
| `description` | string | Article summary |

**Error handling:** Returns an empty array `[]` if the third-party API fails.

---

## 10. Fetch Reddit Posts

```
GET /reddit?symbol={symbol}
```

**Query Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `symbol` | string | No | `AAPL` | Stock ticker symbol |

**Response: `200 OK` — `RedditPost[]` (up to 10 posts)**

```json
[
  {
    "title":     "AAPL to the moon?",
    "subreddit": "wallstreetbets",
    "upvotes":   1523,
    "comments":  342,
    "url":       "https://reddit.com/r/..."
  }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `title` | string | Post title |
| `subreddit` | string | Subreddit name |
| `upvotes` | number | Upvote count |
| `comments` | number | Comment count |
| `url` | string | Link to the post |

**Error handling:** Returns an empty array `[]` if the Reddit API fails or returns a non-200 response.

---

## 11. List Pattern Chart Images

```
GET /charts?family={family}&ticker={ticker}&pattern={pattern}
```

**Query Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `family` | string | No | — (all families) | Pattern family: `candlestick` / `chart` / `harmonic` |
| `ticker` | string | No | — (all tickers) | Filter by ticker symbol (case-insensitive) |
| `pattern` | string | No | — (all patterns) | Partial match filter on pattern name (case-insensitive) |

**Response: `200 OK` — `ChartImage[]`**

```json
[
  {
    "pattern":  "Bearish Engulfing",
    "ticker":   "AAPL",
    "date":     "2025-05-07",
    "filename": "Bearish Engulfing_AAPL_2025-05-07_04_00_00.png",
    "family":   "candlestick",
    "url":      "/api/charts/candlestick/Bearish Engulfing_AAPL_2025-05-07_04_00_00.png"
  }
]
```

| Field | Type | Description |
|-------|------|-------------|
| `pattern` | string | Pattern name |
| `ticker` | string | Stock ticker symbol |
| `date` | string | Chart date (`YYYY-MM-DD`) |
| `filename` | string | File name |
| `family` | string | Pattern family |
| `url` | string | Image URL path (relative to `/api`) |

---

## 12. Fetch a Single Chart PNG

```
GET /charts/<family>/<filename>
```

**Path Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `family` | string | Pattern family: `candlestick` / `chart` / `harmonic` |
| `filename` | string | File name (returned by endpoint 11) |

**Response: `200 OK`** — `image/png` binary stream

**`404 Not Found`** (when `family` is invalid):

```json
{ "error": "invalid family" }
```

---

## 13. Additional Endpoints

Concise reference for the remaining routes. Unless noted, all responses are JSON.

### 13.1 Authentication

Endpoints under `/auth/*` issue JWTs; protected routes (e.g. `/billing/*`, `/run-detection`, `/agent/score`) read the token from `Authorization: Bearer <token>`.

| Endpoint | Method | Body / Params | Response |
|----------|--------|---------------|----------|
| `/auth/register` | POST | `{ "email", "password" }` (password ≥ 8 chars) | `{ "token", "user": { "id", "email", ... } }`. 400 invalid email / short password, 409 if account exists |
| `/auth/login` | POST | `{ "email", "password" }` | `{ "token", "user" }`. 401 on bad credentials |
| `/auth/me` | GET | (auth required) | `{ "user": {...} }`. 401 `auth_required` if no/bad token |
| `/auth/verify-token` | POST | `{ "token" }` | `{ "claims": {...} }`. 401 on invalid token |
| `/auth/dev-token` | POST | dev-only; gated by env flag | `{ "token", "user" }`. 404 if disabled |

### 13.2 Billing

All require `Authorization: Bearer <token>`.

| Endpoint | Method | Body / Params | Response |
|----------|--------|---------------|----------|
| `/billing/status` | GET | — | `{ "user": {...}, "plan", "credits", "limits", ... }` |
| `/billing/demo/add-credits` | POST | `{ "amount": 1..500 }` | `{ "ok": true, "amount", "billing": {...} }` |
| `/billing/demo/set-plan` | POST | `{ "plan": "free" \| "pro" \| ... }` | `{ "ok": true, "billing": {...} }`. Errors return `{ "error", "code" }` |

### 13.3 Detection Extras

| Endpoint | Method | Params | Response |
|----------|--------|--------|----------|
| `/patterns/summary` | GET | `ticker`, `interval` (optional, `1h`/`1d`/`1wk`) | Aggregated counts/last-seen for each pattern of the ticker |
| `/patterns/recent-boosted` | GET | `ticker`, `limit` (1–50, default 5), `interval` | Recent patterns ordered by `boosted_score`, each with `base_score`, `model_confidence`, `boost_model` |
| `/detection/cached` | GET | `symbol` (or `ticker`), `lang` (default `en`) | Most recent cached detection result. 404 `{ "error": "no cached data" }` if absent |

### 13.4 Social Extras

| Endpoint | Method | Params | Response |
|----------|--------|--------|----------|
| `/x_posts` | GET | `symbol` (default `AAPL`), `lang` | `{ "posts": [...], "score": 0..1 }` or `[]` on upstream failure |
| `/refresh/news` | POST | `symbol` (query or JSON body) | `{ "ok": true, "symbol", "inserted", "fetched_at" }`; 400 if symbol not in news pipeline config |
| `/refresh/social` | POST | `symbol`, `days_back` (default 3) | Refresh result with per-source counts |

### 13.5 Fundamentals

| Endpoint | Method | Params | Response |
|----------|--------|--------|----------|
| `/metrics` | GET | `symbol` (required), `refresh` (truthy bypasses cache) | Fundamentals metric bundle (P/E, FCF, margins, etc.). 400 if `symbol` missing |
| `/events` | GET | `symbol`, `type` (`all`/`earnings`/`economic`), `from`, `to` (YYYY-MM-DD) | Flat list of earnings + economic events |
| `/financial-events` | GET | Same as `/events` | `{ "earnings": [...], "economic": [...] }` (structured) |
| `/score` | GET | `symbol` | Saved fundamentals score `{ "score", "components", "updated_at" }` |
| `/score/update` | POST | `symbol` | Recomputes and persists; returns latest score |
| `/report-summary` | GET | `symbol`, `report_type` (`10-K` default) | Cached SEC report summary; 400 if no symbol |
| `/report-summary/generate` | POST | `symbol`, `report_type` | Regenerates the summary; returns new payload |

### 13.6 Commentary (Layer 3)

| Endpoint | Method | Params | Response |
|----------|--------|--------|----------|
| `/commentary` | GET | `ticker` (default `AAPL`), `lang` (`zh`/`en`, default `zh`), `force` (`true` bypasses cache) | `{ "ticker", "commentary", "model", "cached", ... }`; error payloads include `code` and HTTP 4xx/5xx for upstream LLM failures |

### 13.7 Deep Report (SSE)

| Endpoint | Method | Body | Response |
|----------|--------|------|----------|
| `/deep-report/stream` | POST | `{ "symbol", ... }` | `text/event-stream` (Server-Sent Events). Each event has a name (`status`, `chunk`, `done`, `error`) and a JSON payload. Streamed via vendored `tradingagents` bull/bear adapter |

### 13.8 Ensemble

| Endpoint | Method | Params | Response |
|----------|--------|--------|----------|
| `/ensemble/performance` | GET | `interval` (`1h`/`1d`/`1wk`, default `1d`) | Per-interval ensemble performance metrics (precision, recall, calibration, …). 400 on invalid interval |
| `/ensemble/performance/all` | GET | — | Map of all three intervals' performance |

### 13.9 Agent / Portfolio

Both require auth.

| Endpoint | Method | Params | Response |
|----------|--------|--------|----------|
| `/agent/score` | GET | `symbol` (default `AAPL`) | Latest LLM-agent composite score for the ticker. 500 on upstream errors |
| `/portfolio/snapshot` | GET | `max_positions` (default 5), `refresh` (truthy bypasses cache) | Top-N agent-scored portfolio snapshot. 503 `no agent scores in DB` if the news pipeline has not been run |

---

## Frontend Quick Reference

The frontend calls all endpoints through the axios instance in [frontend/src/services/api.ts](../frontend/src/services/api.ts) (baseURL: `/api`, proxied to the backend via Vite), with a 30-second timeout.

| Frontend Function | Backend Endpoint | Used In |
|-------------------|-----------------|---------|
| `fetchKlineData(symbol, interval)` | `GET /kline` | Home (K-line chart) |
| `runDetection(symbol)` | `POST /run-detection` + polling `GET /run-detection/status/:id` | Home (pattern detection) |
| `fetchWatchlist()` | `GET /watchlist` | Home (watchlist) |
| `fetchWatchlistQuotes()` | `GET /watchlist/quotes` | Home (watchlist quotes) |
| `fetchNews(symbol)` | `GET /news` | Home (news panel) |
| `fetchReddit(symbol)` | `GET /reddit` | Home (social panel) |
| `getAllPatterns(ticker?, limit?)` | `GET /patterns` | (reserved) |
| `deletePattern(id)` | `DELETE /pattern/:id` | (reserved) |
| `updatePattern(id, data)` | `PUT /pattern/:id` | (reserved) |
| `fetchChartList(params?)` | `GET /charts` | (reserved) |

---

## Database Table Reference

### `detected_patterns`

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL PK | Primary key |
| `ticker` | TEXT | Stock ticker symbol |
| `pattern_name` | TEXT | Pattern name |
| `pattern_family` | TEXT | Pattern family |
| `direction` | TEXT | Signal direction |
| `pattern_start_time` | TIMESTAMP | Pattern start time |
| `pattern_end_time` | TIMESTAMP | Pattern end time |
| `duration_bars` | INT | Number of candles spanned |
| `duration_hours` | FLOAT | Duration in hours |
| `reference_time` | TIMESTAMP | Reference timestamp |
| `context_label` | TEXT | Context label |
| `score` | FLOAT | Quality score |
| `quality_note` | TEXT | Quality note |
| `trend_before` | TEXT | Trend before the pattern |
| `trend_after` | TEXT | Trend after the pattern |
| `time_interval` | TEXT | Timeframe: `1h` / `1d` / `1wk` |
| `base_score` | FLOAT | Raw score before ML boost (added by `migrate.py`) |
| `model_confidence` | FLOAT | Per-pattern LightGBM confidence used by the boost gate |
| `boost_model` | VARCHAR(50) | Identifier of the boost model that scored this pattern |

**Unique constraint:** `(ticker, pattern_name, pattern_start_time, pattern_end_time, reference_time)`

### `assets`

| Column | Type | Description |
|--------|------|-------------|
| `ticker` | TEXT PK | Stock ticker symbol |
| `company_name` | TEXT | Company name |

### `market_data`

| Column | Type | Description |
|--------|------|-------------|
| `id` | SERIAL PK | Primary key |
| `ticker` | TEXT | Stock ticker symbol (foreign key → `assets.ticker`) |
| `timestamp` | TIMESTAMP | Candlestick timestamp |
| `open_price` | FLOAT | Opening price |
| `high_price` | FLOAT | Highest price |
| `low_price` | FLOAT | Lowest price |
| `close_price` | FLOAT | Closing price |
| `volume` | BIGINT | Trading volume (nullable) |
| `time_interval` | TEXT | Interval: `1h` / `1d` / `1wk` |

**Unique constraint:** `(ticker, timestamp, time_interval)`
