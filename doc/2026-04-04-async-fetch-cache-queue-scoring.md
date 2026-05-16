# Async Fetching, Cache, Queue, and Scoring Logic

This document describes the current implementation of asynchronous data fetching, cache layers, queue processing, and scoring in the project. It focuses on the runtime paths that affect market data, news data, social summaries, and the Message Intelligence page.

## 1. Scope

This document covers four related but different layers:

1. Generic cache-first API reads for market, news, social, and catalog data.
2. Background refresh of stale cache entries through the shared refresh queue.
3. The Message Intelligence pipeline for news ingestion, durable task queues, scoring, price labeling, and calibration.
4. Frontend trigger paths for page load, manual refresh, refresh polling, and cache busting.

It does not try to document every legacy ingestion script in `data/`. It focuses on the request/response path that users actually hit through the frontend and FastAPI backend.

## 2. Main Files

The current implementation is split across these files:

- `backend/application/main.py`
  - FastAPI startup and shutdown.
  - Global cache wiring.
  - Shared price refresh queue wiring.
  - Message Intelligence queue wiring.
  - API endpoints that call the cache layer.
- `backend/application/cache/price_cache.py`
  - L1 in-process cache.
  - L2 Redis cache.
  - Refresh lock and stale/fresh checks.
- `backend/application/cache/cache_service.py`
  - Shared `cache_first(...)` read path.
  - L3 snapshot reads and writes through PostgreSQL.
- `backend/application/cache/price_queue.py`
  - Shared asyncio background refresh queue for cache keys.
- `backend/application/services/messages/service.py`
  - Message Intelligence orchestration.
  - DB-first reads.
  - Manual refresh and daily auto-refresh.
  - Task production and task consumption.
- `backend/application/services/messages/sources.py`
  - Publisher selection.
  - RSS and search-based discovery.
  - Lightweight extraction and provider result normalization.
- `backend/application/services/messages/cache.py`
  - Message Intelligence schema creation.
  - Durable queue table.
  - Queue enqueue, claim, retry, stale recovery.
- `backend/application/services/messages/tasks.py`
  - Async worker loop for durable Message Intelligence tasks.
- `backend/application/services/messages/scoring.py`
  - Relevance, sentiment, freshness, source credibility, and raw impact scoring.
- `backend/application/services/messages/price_response.py`
  - 24h price response labeling for articles.
- `backend/application/services/messages/calibration.py`
  - Regression-based calibration from raw impact to expected 24h move.
- `frontend/src/services/messageIntelligenceService.js`
  - Frontend API client for Message Intelligence endpoints.
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
  - Page-level page cache, refresh polling, and manual refresh behavior.

## 3. Startup Wiring

At backend startup in `backend/application/main.py`, the runtime is assembled in this order:

1. `init_pool()`
   - Initializes the PostgreSQL connection pool.
2. `ensure_disclaimer_table_exists()`
   - Legacy schema bootstrap.
3. `ensure_message_impact_schema()`
   - Creates Message Intelligence tables if missing.
4. `await price_cache.initialize()`
   - Initializes the shared cache layer.
   - Redis is L2 when available.
   - The service still runs if Redis is unavailable.
5. `await refresh_queue.start()`
   - Starts the shared asyncio refresh queue used by generic cached endpoints.
6. Start all Message Intelligence task queues.
7. Start a background warmup for social sentiment cache.

At shutdown, the order is reversed:

1. Stop Message Intelligence queues.
2. Stop the shared refresh queue.
3. Close the shared cache layer.

## 4. Two Different Queue Systems

The project currently uses two separate queue styles.

### 4.1 Shared Refresh Queue for Generic Cached APIs

This is the queue in `backend/application/cache/price_queue.py`.

- It is an in-memory asyncio queue.
- It is used by `cache_first(...)` when stale data is served and a background refresh should happen.
- It is not durable across process restarts.
- It is protected by cache-level deduping, so duplicate refresh requests for the same cache key are dropped before they reach the queue.
- It currently runs with `3` workers.

This queue is used for cache keys such as:

- market history
- market summary
- top list
- news sentiment
- news sentiment summary
- message page bundles
- social summary
- social sentiment summary
- asset catalog search

### 4.2 Durable Message Intelligence Task Queues

These are backed by `analytics.message_task_queue` and driven by `backend/application/services/messages/tasks.py`.

- They are durable because tasks live in PostgreSQL.
- They survive container restarts.
- Running tasks can be recovered if workers die or a container restarts mid-flight.
- They support retries, delayed execution through `available_at`, and status inspection from the UI.

Current queue split:

| Task Type | Worker Count | Purpose |
| --- | ---: | --- |
| `news_refresh` | 16 | Fetch latest publisher articles for one asset and persist them |
| `impact_enrichment` | 3 | Batch FinBERT sentiment and raw impact enrichment |
| `price_response` | 2 | Compute 24h market response labels after enough time has passed |
| `calibration_refresh` | 1 | Refit or refresh calibration models and backfill calibrated values |

The key operational detail is that `news_refresh` and `impact_enrichment` are now separate queues. A large enrichment backlog no longer blocks manual article refreshes from the page.

## 5. Shared Cache Architecture

The shared cache code still uses historical names like `price_cache`, but it now holds more than price data.

### 5.1 Cache Layers

There are three layers:

- L1
  - in-process Python memory
- L2
  - Redis
- L3
  - PostgreSQL snapshot table `cache.price_snapshot`

The L3 table name is historical. It stores snapshots for price, news, social, and Message Intelligence page bundles, not only price data.

### 5.2 Freshness Windows

The cache staleness windows are defined in `backend/application/cache/price_cache.py`.

| Cache Bucket | Stale TTL |
| --- | ---: |
| `crypto` | 60 seconds |
| `stock` | 300 seconds |
| `stock_snapshot` | 3600 seconds |
| `forex` | 300 seconds |
| `futures` | 300 seconds |
| `news` | 900 seconds |
| `message_news` | 180 seconds |
| `social` | 900 seconds |
| `social_sentiment` | 600 seconds |
| `asset_catalog` | 3600 seconds |
| `default` | 120 seconds |

Redis retention is longer than the stale window. The Redis TTL is currently `stale_ttl * 3`.

### 5.3 Refresh Deduping

`PriceCache.claim_refresh(cache_key)` is the dedupe gate.

It uses two protections:

- a local in-process `_refreshing` set
- a Redis `SET key NX EX 30` lock

If a request sees stale data and another worker has already claimed refresh for the same key, the stale data is returned immediately and no duplicate queue work is added.

## 6. Shared `cache_first(...)` Flow

The generic cache read algorithm is implemented in `backend/application/cache/cache_service.py`.

```mermaid
flowchart TD
    A["API endpoint"] --> B["Build cache_key + register fetch_fn"]
    B --> C["cache_first(cache_key, asset_type, fetch_fn)"]
    C --> D{"Fresh L1/L2?"}
    D -- Yes --> E["Return cached payload"]
    D -- No --> F{"Stale L1/L2?"}
    F -- Yes --> G["Claim refresh lock"]
    G --> H["Enqueue shared refresh queue"]
    H --> I["Return stale payload immediately"]
    F -- No --> J{"L3 snapshot exists?"}
    J -- Yes --> K["Load DB snapshot into L1/L2"]
    K --> L{"Snapshot stale?"}
    L -- Yes --> M["Enqueue background refresh"]
    L -- No --> N["Return snapshot payload"]
    M --> N
    J -- No --> O["Run fetch_fn synchronously"]
    O --> P["Write L1/L2 and L3"]
    P --> Q["Return payload"]
```

The behavior is intentionally asymmetric:

- Fresh cache hit
  - return immediately
- Stale cache hit
  - return stale result immediately
  - refresh in background
- Cold start with L3 snapshot
  - restore from DB first
  - optionally refresh in background
- True cold miss
  - fetch synchronously
  - then write all cache layers

## 7. Generic Endpoints Using the Shared Cache

The shared `cache_first(...)` path is used by several API surfaces in `backend/application/main.py`.

Important examples:

- `/stocks/{symbol}`
- `/api/historical/ticker`
- `/api/market-summary/technical-indicators`
- `/api/comprehensive/top_list`
- `/api/news/sentiment`
- `/api/news/sentiment/summary`
- `/api/messages/news/summary`
- `/api/messages/news/feed`
- `/api/messages/news/coverage`
- `/api/messages/news/page`
- `/api/messages/social/summary`
- asset catalog and search-related endpoints

For each of these endpoints:

1. A parameterized cache key is built.
2. `_register_refresh(cache_key, asset_type, fetch_fn)` stores the refresher in a process-local registry.
3. `cache_first(...)` reads from cache.
4. If the returned entry is stale, the shared refresh queue later calls the stored refresher through `_refresh_price_fn(cache_key)`.

## 8. Message Intelligence Is DB-First

Message Intelligence adds an extra layer on top of the shared cache.

The important distinction is:

- Shared cache for `message_news`
  - caches the page bundle response object for a short time
- Message Intelligence content itself
  - is read from PostgreSQL first
  - not directly from upstream providers on every page load

That means the user sees saved analysis first, not a blank screen waiting for live crawling.

Current user-facing logic:

- default lookback window is `96` hours
- page load reads saved results from DB
- automatic refresh runs at most once per day after the configured noon window
- manual refresh is exposed on the page through `Refresh now`
- after refresh completes, the frontend reloads with `cache_bust` so it does not stay stuck on a short-lived stale page bundle

### 8.1 Auto Refresh Window

The auto refresh window is controlled by:

- `MESSAGE_AUTO_REFRESH_TZ`
  - default `Asia/Shanghai`
- `MESSAGE_AUTO_REFRESH_HOUR`
  - default `12`

The page reports auto-refresh state like:

- `waiting_for_window`
- `idle`
- `queued`
- `running`
- `complete`

## 9. Message Intelligence Endpoints

The main runtime entry points are:

- `GET /api/messages/news/page`
  - full page bundle for the Message Intelligence page
- `GET /api/messages/news/summary`
  - aggregate summary only
- `GET /api/messages/news/feed`
  - article feed
- `GET /api/messages/news/coverage`
  - coverage stats
- `POST /api/messages/news/refresh`
  - synchronous or asynchronous refresh
- `GET /api/messages/news/refresh-status`
  - current task state for one asset
- `GET /api/messages/news/pipeline-status`
  - queue and pipeline diagnostics

The frontend calls them through `frontend/src/services/messageIntelligenceService.js`.

## 10. End-to-End Message Flow

The Message Intelligence pipeline is best understood as two connected phases:

1. read path
2. background enrichment path

```mermaid
flowchart TD
    A["User opens Message Intelligence page"] --> B["Frontend getNewsPage(...)"]
    B --> C["GET /api/messages/news/page"]
    C --> D["Shared cache_first on message_news bundle"]
    D --> E["MessageIntelligenceService.get_news_page(...)"]
    E --> F["Load saved scored articles from PostgreSQL"]
    F --> G["Return page bundle"]
    G --> H{"Auto refresh window open and not yet attempted today?"}
    H -- No --> I["Show saved results only"]
    H -- Yes --> J["Enqueue durable news_refresh task"]
    J --> K["MessageTaskQueue worker"]
    K --> L["Fetch publisher articles"]
    L --> M["Relevance pre-filter and dedupe"]
    M --> N["Persist new articles and score rows"]
    N --> O["Enqueue impact_enrichment now"]
    N --> P["Enqueue price_response at published_at + 24h"]
    O --> Q["Batch FinBERT + event/freshness/source scoring"]
    Q --> R["Update message_asset_scores"]
    R --> S["Re-enqueue price_response for 24h label"]
    P --> T["Compute 24h market response"]
    T --> U["Update message_price_responses and score status"]
    U --> V["Enqueue calibration_refresh"]
    V --> W["Fit calibration snapshot and backfill calibrated fields"]
```

## 11. News Acquisition Path

News acquisition for Message Intelligence starts in `backend/application/services/messages/sources.py`.

### 11.1 Provider Selection

`fetch_news_from_publishers(...)` chooses providers based on asset type.

Examples of configured publishers include:

- Yahoo Finance
- CNBC Finance
- Nasdaq Markets
- Federal Reserve press and monetary policy feeds
- FXStreet
- CoinDesk
- Cointelegraph
- CryptoSlate
- Decrypt
- The Block
- Kitco News

### 11.2 Discovery Methods

The source layer supports more than one discovery style:

- direct RSS feed parsing
- Google News RSS search queries built from symbol and display name
- homepage scraping fallback for providers without reliable feeds
- best-effort article text extraction

The runtime uses `requests`, `feedparser`, `BeautifulSoup`, and optionally `trafilatura` when available.

### 11.3 Provider Filtering Before Persistence

Provider articles are not blindly inserted.

Before persistence:

1. The asset resolver normalizes the asset.
2. Relevance is computed against title, summary, and body text.
3. Very weak matches are discarded before they reach the database.
4. After scoring, provider result lists are pruned again to only keep surviving relevant items.
5. URL and normalized title dedupe runs before insert.

This is why raw provider counts can be larger than final matched article counts.

## 12. Persistence Layer for Message Intelligence

The main tables are created by `ensure_message_impact_schema()` in `backend/application/services/messages/cache.py`.

### 12.1 `analytics.message_news_articles`

Stores normalized article records.

Important fields:

- `article_id`
- `article_key`
- `canonical_url`
- `canonical_url_hash`
- `title_hash`
- `domain`
- `title`
- `source`
- `published_at`
- `fetched_at`
- `extracted_text`
- `extraction_status`
- FinBERT output fields
- event feature fields
- `source_credibility`
- `scoring_version`

### 12.2 `analytics.message_asset_scores`

Stores asset-specific scoring for one article.

Important fields:

- `canonical_asset`
- `asset_type`
- relevance components
- `relevance_score`
- `matched_aliases`
- sentiment fields
- event feature fields
- `freshness_score`
- `source_credibility`
- `impact_magnitude_raw`
- `signed_impact_raw`
- `classification_raw`
- calibrated impact fields
- `expected_next_day_move_24h`
- regression quality fields
- `scoring_status`
- `pipeline_status`
- `price_response_status`
- `calibration_status`
- cache-hit flags

### 12.3 `analytics.message_price_responses`

Stores the realized 24h market reaction label for each article-asset pair.

Important fields:

- `market_timestamp`
- `timing_confidence`
- `market_session`
- `start_price`
- `end_price_24h`
- `ret_24h`
- `abs_ret_24h`
- `dir_24h`
- `direction_hit`
- `label_status`
- `sample_source`
- `computed_at`

### 12.4 `analytics.message_calibration_models`

Stores calibration model snapshots.

Important fields:

- `scope_type`
- `asset_type`
- `canonical_asset`
- `model_version`
- `sample_count`
- `status`
- `metadata`
- `updated_at`

### 12.5 `analytics.message_task_queue`

Stores durable queue tasks.

Important fields:

- `task_id`
- `task_type`
- `task_key`
- `payload`
- `status`
- `attempts`
- `available_at`
- `claimed_by`
- `claimed_at`
- `last_error`
- `created_at`
- `updated_at`

## 13. Durable Queue Semantics

The queue semantics are important because this system is intentionally DB-backed.

### 13.1 Enqueue

`enqueue_message_task(...)` upserts by `task_key`.

That means:

- duplicate requests collapse into one logical task
- a still-fresh `running` task is preserved
- a stale `running` task can be converted back to `queued`
- `available_at` can delay execution

This is used heavily for:

- one daily auto-refresh per asset
- one manual refresh bucket per asset
- one 24h delayed price-response label per article

### 13.2 Claim

`claim_message_tasks(...)`:

- first recovers stale running tasks
- picks only `queued` rows where `available_at <= NOW()`
- uses `FOR UPDATE SKIP LOCKED`
- marks claimed rows as `running`
- increments `attempts`

The underlying SQL still defines a priority order:

1. `news_refresh`
2. `impact_enrichment`
3. `calibration_refresh`
4. `price_response`

In current runtime, each worker group is already separated by `task_type`, so the most important isolation now comes from dedicated worker pools rather than only SQL priority.

### 13.3 Done, Retry, Failed

`mark_message_task_done(...)` sets:

- `status = 'done'`
- clears `claimed_by`
- clears `claimed_at`

`mark_message_task_failed(...)`:

- keeps retrying until `DEFAULT_TASK_RETRY_LIMIT = 5`
- uses backoff `30 * attempts` seconds
- caps retry delay at `600` seconds
- once attempts hit the limit, status becomes `failed`

### 13.4 Stale Recovery

`DEFAULT_TASK_STALE_MINUTES = 20`

Recovery happens in two ways:

- on worker claims
- on queue start when `recover_on_start=True`

Recovered tasks are reset to `queued` with an error note appended to `last_error`.

## 14. What Each Message Task Type Actually Does

### 14.1 `news_refresh`

Producer:

- page auto-refresh after the daily noon window
- manual `Refresh now`

Consumer:

- `_process_news_refresh_task(...)`

Work:

1. resolve canonical asset
2. fetch latest provider articles
3. relevance-filter and dedupe
4. persist provider articles
5. update refresh result payload for the UI

### 14.2 `impact_enrichment`

Producer:

- article persistence stage

Consumer:

- `_process_impact_enrichment_batch(...)`

Work:

1. load article text and asset context
2. batch FinBERT inference when text exists
3. fallback to heuristic sentiment when model or text is missing
4. compute event features
5. compute freshness and source credibility
6. compute raw impact
7. apply existing calibration snapshot if one is already available
8. update `analytics.message_asset_scores`
9. enqueue or re-enqueue `price_response`

Important detail:

- this stage is batched
- default batch size follows `MESSAGE_IMPACT_BATCH_SIZE` or `MESSAGE_FINBERT_BATCH_SIZE`
- that reduces model overhead compared with one-article-per-call processing

### 14.3 `price_response`

Producer:

- initially when the article is first persisted
- again after enrichment if needed

Consumer:

- `_process_price_response(...)`

Work:

1. load article timestamp and raw impact sign
2. compute realized 24h market response
3. update `analytics.message_price_responses`
4. update `price_response_status` and `pipeline_status`
5. compute `direction_hit` when both raw score and realized return direction exist
6. enqueue `calibration_refresh`

Scheduling detail:

- `price_response` is intentionally delayed until `published_at + 24h`
- this lets the label represent a true 24-hour outcome instead of a partial move

### 14.4 `calibration_refresh`

Producer:

- page reads that notice pending or insufficient calibration
- completed price response labels

Consumer:

- `_process_calibration_refresh(...)`

Work:

1. fit or reload a calibration snapshot
2. backfill calibrated fields into existing `message_asset_scores`

Important detail:

- market-wide calibration is skipped for `asset_type = market`
- this is a deliberate backlog protection measure

## 15. Scoring Logic

Scoring is implemented in `backend/application/services/messages/scoring.py`.

### 15.1 Relevance

`compute_relevance(...)` scores how much an article is actually about the asset.

Inputs:

- title
- lead text
- body text
- asset aliases
- asset context terms
- ambiguous alias rules

Current component weights:

- title component: `0.40`
- lead component: `0.25`
- body component: `0.20`
- mention density component: `0.15`
- context bonus: up to `0.15`

Current minimum threshold:

- `MIN_RELEVANCE_THRESHOLD = 0.18`

If an alias is ambiguous, the article must also contain context terms to count as a valid match.

### 15.2 Sentiment

Primary path:

- FinBERT model
- default model `ProsusAI/finbert`

Fallback path:

- heuristic sentiment from token matches in `fallback_sentiment(...)`

FinBERT outputs:

- positive probability
- negative probability
- neutral probability
- signed sentiment
- confidence

### 15.3 Event Features

The scoring layer also detects structured event language.

Examples of signal families:

- earnings beats and misses
- guidance changes
- analyst upgrades and downgrades
- approvals and rejections
- lawsuits, probes, bans, defaults
- ETF and regulatory events

This produces:

- `positive_event_score`
- `negative_event_score`
- `event_strength`
- `event_direction`

### 15.4 Freshness

`compute_freshness_score(...)` applies exponential decay to article age.

Current settings:

- `FRESHNESS_HALF_LIFE_HOURS = 18`
- if publish time is missing, fallback freshness = `0.35`

Newer articles therefore naturally score higher than older ones, even when sentiment and relevance are similar.

### 15.5 Source Credibility

`score_source_credibility(...)` maps known domains to a prior trust score.

Known sources include domains like:

- Reuters
- Federal Reserve
- MarketWatch
- Yahoo Finance
- CNBC
- Nasdaq
- FXStreet
- CoinDesk
- Cointelegraph
- CryptoSlate
- Decrypt
- The Block
- Kitco

If the source is unknown:

- default credibility = `0.45`

### 15.6 Raw Impact Formula

`compute_raw_impact(...)` combines relevance, sentiment, event signal, freshness, and source credibility.

Current formula:

```text
magnitude = 100 * relevance * (
  0.50 * abs(signed_sentiment)
  + 0.25 * event_strength
  + 0.15 * freshness
  + 0.10 * source_credibility
)

signed_direction_raw = 0.70 * signed_sentiment + 0.30 * (event_direction * event_strength)
signed_impact_raw = magnitude * clamp(signed_direction_raw, -1, 1)
```

Current raw classification bands:

- `>= 12` -> `bullish`
- `<= -12` -> `bearish`
- otherwise -> `neutral`

## 16. Price Response Labeling

The 24h realized move label is handled by `backend/application/services/messages/price_response.py`.

### 16.1 Primary Goal

This stage answers:

- after the article was published, what did the asset actually do over the next 24 hours?

### 16.2 Data Sources

The service tries database-first labeling when possible.

Examples:

- stocks
  - `clean_data.stock_market_data`
- crypto
  - `clean_data.clean_prices_historic`

If DB data is unavailable or insufficient, it falls back to the market data service.

For provider-based labeling:

- stocks, crypto, and forex use `get_price_response_series(...)`
- futures use a dedicated futures path and also rely on `get_price_response_series(...)`

### 16.3 Output Fields

The label includes:

- market timestamp
- timing confidence
- market session
- start price
- end price at 24h
- 24h return
- absolute return
- direction
- label status
- sample source

It also computes:

- `direction_hit`

This compares the sign of `signed_impact_raw` against the sign of realized 24h return.

## 17. Calibration Logic

Calibration is implemented in `backend/application/services/messages/calibration.py`.

The purpose is to convert a raw impact score into something closer to expected next-day move.

### 17.1 Sample Thresholds

Current thresholds:

- symbol-level minimum sample size: `12`
- asset-type minimum sample size: `12`
- pooled global minimum sample size: `18`

### 17.2 Fallback Order

When fitting or loading a calibration snapshot:

1. symbol-level model if enough rows exist
2. asset-type model if symbol sample is too small
3. pooled-global model if asset type sample is also too small
4. otherwise `insufficient_history`

### 17.3 Output

`CalibrationSnapshot.apply(...)` produces:

- `impact_magnitude_calibrated`
- `signed_impact_calibrated`
- `classification_calibrated`
- `calibrated_confidence`
- `expected_next_day_move_24h`
- prediction interval bounds
- regression coefficients
- `regression_r2`
- `regression_direction_accuracy`
- sample count

Current settings:

- neutral band for calibrated classification: `0.30`
- expected move clip: `12.0`
- prediction interval confidence: `0.80`

## 18. Frontend Behavior on the Message Intelligence Page

The main frontend behavior lives in `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`.

### 18.1 Frontend Page Cache

The page keeps its own short-term cache on top of backend caching.

Current values:

- `PAGE_CACHE_TTL_MS = 30 minutes`
- `PAGE_CACHE_VERSION = v6`

This is only a page-response cache. It does not replace the backend DB-first data model.

### 18.2 Page Load

On page load:

1. build asset query
2. try frontend page cache
3. call `getNewsPage(...)`
4. render saved results
5. if `auto_refresh.status` is active, start refresh polling

### 18.3 Manual Refresh

The `Refresh now` button:

1. calls `POST /api/messages/news/refresh` with `async_mode=true`
2. stores returned refresh state
3. polls `/api/messages/news/refresh-status`
4. once task status is no longer `queued` or `running`, reloads the page with `cache_bust=<timestamp>`

Current polling settings:

- poll interval: `1500 ms`
- max polls: `50`

That is why a completed refresh becomes visible without waiting for old short-lived page bundles to expire naturally.

## 19. Practical Trace for One Asset

If you want to trace one asset like `MSFT`, `NVDA`, `BTC`, `EURUSD`, or `GOLD`, this is the shortest debugging path:

1. Open the page.
2. Confirm `GET /api/messages/news/page?...` returns saved bundle data.
3. Check `refresh` and `auto_refresh` status fields.
4. Trigger `Refresh now`.
5. Confirm a `news_refresh` row appears in `analytics.message_task_queue`.
6. Confirm the row moves `queued -> running -> done` or `failed`.
7. Check new rows in `analytics.message_news_articles`.
8. Check new or updated rows in `analytics.message_asset_scores`.
9. Confirm `impact_enrichment` tasks are being drained.
10. Confirm the frontend reloads with `cache_bust` after refresh completion.

If the page still looks stale after a successful refresh, the most common reasons are:

- the refresh found no newer relevant articles
- new articles were inserted but failed the relevance threshold
- the frontend is still showing a cached page bundle and has not yet reloaded with a new `cache_bust`

## 20. Important Current Design Choices

These behaviors are intentional in the current implementation:

- Message Intelligence is DB-first, not live-crawl-first.
- The page prefers showing saved results over showing loading spinners forever.
- Automatic refresh only runs once per day after the configured noon window.
- Manual refresh is available at any time.
- Realized market response is delayed until a true 24h window exists.
- Calibration is asynchronous because it depends on enough labeled historical rows.
- Generic cache refresh and Message Intelligence enrichment use different queue systems because they solve different problems.

## 21. Summary

In current production logic, the system is not a single pipeline. It is two stacked systems:

1. a generic short-latency cache-first API layer
2. a deeper DB-first Message Intelligence pipeline with durable tasks and post-ingestion enrichment

The generic layer keeps market, news, social, and page bundles responsive through L1, L2, L3 caching plus background refresh.

The Message Intelligence layer keeps article analysis stable and explainable through:

- durable DB storage
- controlled async refresh
- separate queue types
- batch sentiment enrichment
- delayed 24h price labeling
- regression-based calibration

That separation is the key reason the page can show stable saved analysis first while still supporting manual refresh and deeper background scoring.
