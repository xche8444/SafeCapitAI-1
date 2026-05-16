# Message Impact Scoring

## Overview

Message Intelligence News now keeps the existing publisher-whitelist acquisition path and layers a production-oriented scoring pipeline on top of it.

Primary online flow remains:

- `backend/application/services/messages/sources.py`
- `backend/application/services/messages/assets.py`
- `backend/application/services/messages/service.py`
- `backend/application/main.py`

The main change is that plain sentiment has been extended into an asset-aware, event-aware, asynchronously enriched Message Impact Scoring pipeline.

## End-to-End Architecture

### 1. Acquisition

The system still uses the existing Message Intelligence news fetch path:

- publisher whitelist
- RSS / Atom parsing
- feed discovery
- limited crawl fallback
- article extraction through the existing source adapters

No primary scoring logic was moved back into the legacy CSV batch pipeline.

### 2. Lightweight synchronous path

When Message Intelligence loads recent news from `clean_data.clean_news`, it now bootstraps two persistent analytics layers:

- `analytics.message_news_articles`
- `analytics.message_asset_scores`

This synchronous path computes:

- canonical article key
- asset relevance subcomponents
- heuristic fallback sentiment
- deterministic event detection
- freshness score
- source credibility
- raw impact placeholder

That lets the API return fast `pending` / `partial` results without blocking on heavy NLP or 24h price labeling.

### 3. Asynchronous enrichment path

Heavy work is pushed into `analytics.message_task_queue` and processed by background workers started from the FastAPI app.

Current task types:

- `impact_enrichment`
- `price_response`
- `calibration_refresh`

Worker implementation:

- `backend/application/services/messages/tasks.py`

Task handler implementation:

- `backend/application/services/messages/service.py`

Queue behavior:

- heavy enrichment is durably queued in the database
- impact tasks are claimed in batches so page navigation does not cancel pending work
- the backend API process owns heavy processing by default

## Scoring Layers

### Relevance

Implemented in:

- `backend/application/services/messages/scoring.py`

Formula:

`relevance = 0.40 * title_component + 0.25 * lead_component + 0.20 * body_component + 0.15 * mention_density_component`

Behavior:

- uses canonical asset aliases from `assets.py`
- supports alias expansion
- applies context checks for ambiguous aliases such as `apple`
- penalizes weak incidental mentions

### Sentiment

Primary model:

- Hugging Face FinBERT
- default model: `ProsusAI/finbert`
- implementation in `backend/application/services/messages/scoring.py`

Runtime behavior:

- uses PyTorch
- selects `cuda` automatically when `torch.cuda.is_available()`
- otherwise falls back to `cpu`
- loads model/tokenizer as a singleton
- batches inference
- truncates long inputs
- retries on CPU if CUDA OOM occurs
- supports queue-level batching so many article enrichments can be scored in grouped FinBERT calls

Outputs:

- `positive`
- `negative`
- `neutral`
- `signed_sentiment = positive - negative`
- `confidence = max(probabilities)`

Fallback behavior:

- if FinBERT cannot load, the system falls back to a deterministic heuristic sentiment scorer
- response keeps status fields so callers can see `partial` rather than assuming full NLP completed

### Event strength

Implemented in:

- `backend/application/services/messages/scoring.py`

Current phase uses a deterministic finance event lexicon for:

- earnings beat / miss
- guidance raise / cut
- upgrade / downgrade
- lawsuit / fraud / investigation
- ETF approval
- bankruptcy / default
- recall / hack / exploit
- contract win / partnership

Title matches receive an extra multiplier.

Outputs:

- `positive_event_score`
- `negative_event_score`
- `event_strength`
- `event_direction`

### Freshness

Implemented as smooth exponential decay from publish time.

If publish time is missing:

- score does not collapse to zero
- a conservative fallback freshness score is used

### Source credibility

Implemented as a whitelist-compatible publisher credibility score with subdomain matching.

Unknown domains:

- do not break scoring
- use a conservative default

## Raw Impact Formula

Implemented in:

- `backend/application/services/messages/scoring.py`

Formula:

`impact_magnitude_raw = 100 * relevance * (0.50 * abs(signed_sentiment) + 0.25 * event_strength + 0.15 * freshness + 0.10 * source_credibility)`

`signed_direction_raw = 0.70 * signed_sentiment + 0.30 * (event_direction * event_strength)`

`signed_impact_raw = impact_magnitude_raw * clip(signed_direction_raw, -1, 1)`

Base class:

- `>= 12` => bullish
- `<= -12` => bearish
- otherwise neutral

## Realized 24h Price Response

Implemented in:

- `backend/application/services/messages/price_response.py`

Behavior:

- uses article publish time when available
- falls back to fetch/ingest time with low timing confidence
- uses first tradable point after publication
- computes `ret_24h`, `abs_ret_24h`, `dir_24h`

Market routing:

- stocks / crypto / forex -> Polygon client
- gold / futures -> TwelveData client

For US stocks, market session labeling is tracked as:

- `in_market`
- `pre_market`
- `after_hours`
- `non_trading`

## Calibration Flow

Implemented in:

- `backend/application/services/messages/calibration.py`

Strategy:

- fits per-asset-class isotonic calibration from historical realized outcomes
- stores calibration thresholds in `analytics.message_calibration_models`
- applies calibration back onto `analytics.message_asset_scores`

Current outputs:

- `impact_magnitude_calibrated`
- `signed_impact_calibrated`
- `classification_calibrated`
- `calibrated_confidence`

Graceful degradation:

- if history is sparse, `calibration_status = insufficient_history`
- raw score remains available as the effective fallback, but calibrated fields stay `null` until a fitted calibration model exists

## Cache and Persistence Strategy

### Long-lived persistent caches

Article-level cache:

- `analytics.message_news_articles`

Asset-article cache:

- `analytics.message_asset_scores`

Realized label cache:

- `analytics.message_price_responses`

Calibration cache:

- `analytics.message_calibration_models`

Task queue:

- `analytics.message_task_queue`

### API response cache

Message Intelligence endpoints still reuse the shared cache stack:

- in-process L1
- Redis L2
- `cache.price_snapshot` L3

Message-news endpoint cache keys were version-bumped and now use a shorter TTL bucket:

- `message_news`

### Versioning

Current scoring version:

- `message_impact_v1`

Current calibration model version:

- `message_impact_calibration_v1`

This keeps invalidation explicit when formulas or model behavior change.

## API Surface

Existing endpoints were preserved:

- `GET /api/messages/news/summary`
- `GET /api/messages/news/feed`
- `GET /api/messages/news/coverage`
- `POST /api/messages/news/refresh`

Compatibility was preserved by keeping legacy fields such as:

- `average_sentiment`
- `sentiment_label`
- `relevance_score`
- `sentiment_score`

New article-level fields now include:

- relevance components
- FinBERT probabilities and backend
- event scores
- freshness
- source credibility
- raw impact
- calibrated impact
- realized 24h response
- pipeline statuses

## Frontend

Updated files:

- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `frontend/src/components/messages/MessageFeed.jsx`

Current UI behavior:

- shows raw vs calibrated impact separately
- shows pending calibration / price-label status
- shows `History needed` when calibration history is insufficient
- avoids presenting missing values as fake zeroes
- adds inline help text for relevance, raw impact, and realized 24h response

## Docker GPU

GPU execution is enabled through:

- `docker-compose.gpu.yml`

Recommended command:

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build backend
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --force-recreate backend
```

## Limitations

- FinBERT may need first-run model download from Hugging Face before full enrichment completes
- price-response labeling depends on upstream market data availability
- calibration is asset-class level in this phase, not symbol-specific
- historical backfill throughput depends on background worker capacity and queue depth
- legacy `/api/news/*` compatibility endpoints still exist, but primary Message Intelligence scoring now lives in the new analytics pipeline
