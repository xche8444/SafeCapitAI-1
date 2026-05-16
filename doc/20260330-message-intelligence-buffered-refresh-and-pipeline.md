# Message Intelligence Buffered Refresh, Queue Recovery, and Pipeline Visibility

## Goal

This task tightened the production behavior of Message Intelligence News around four recurring user problems:

1. Cold loads felt empty and slow when the browser had no cache.
2. `Calibrated` frequently stayed at `Pending` or `History needed`.
3. Manual refresh looked fake because the page did not clearly fetch new information or explain when no new messages existed.
4. Background work was hard to observe, and stale in-flight tasks could block newer work.

The implementation keeps the existing Message Intelligence news acquisition chain intact and improves the serving, queueing, calibration, and UX layers around it.

## What Changed

### 1. Buffered-first loading on the Message Intelligence page

The page now loads stored summary/feed/coverage first and keeps those results visible while a background refresh runs.

Why:
- A blank center panel made the feature feel broken.
- Stored news and previously computed impact scores are still useful.
- Users should see buffered analysis immediately, then watch a small "fetching latest information" state rather than waiting on a blank shell.

Implementation details:
- `GET /api/messages/news/summary|feed|coverage` now support `cache_bust` so the frontend can force a fresh store read after an async refresh completes.
- The frontend page no longer clears cards/feed while a new request is in flight.
- A lightweight animated banner is shown during refresh and auto-dismisses for success / no-new-messages states.

Files:
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `frontend/src/components/messages/MessageFeed.jsx`
- `frontend/src/services/messageIntelligenceService.js`
- `backend/application/main.py`

### 2. News refresh moved to the durable message task queue

Cold-load refreshes and manual refreshes now use a dedicated `news_refresh` task type in `analytics.message_task_queue`.

Why:
- Refresh work should continue even if the user changes assets or leaves the page.
- Refresh should be deduplicated and serialized through the same durable queue as the rest of Message Impact processing.
- Heavy work should not depend on a single browser request staying open.

Implementation details:
- Added `news_refresh` priority ahead of enrichment/calibration/price tasks.
- Added `request_news_refresh(...)` and `get_news_refresh_status(...)`.
- `GET /api/messages/news/*` now returns buffered data and queues refresh when coverage is stale or weak instead of blocking on a live fetch.
- `POST /api/messages/news/refresh?async_mode=true` queues refresh and returns task status immediately.
- Refresh completion stores result metadata on the queue row so the frontend can detect `updated` vs `no_new_messages`.

Files:
- `backend/application/services/messages/service.py`
- `backend/application/services/messages/cache.py`
- `backend/application/services/messages/tasks.py`
- `backend/application/main.py`

### 3. Manual refresh now has real user feedback

The refresh button now triggers actual work and exposes the outcome clearly.

Behavior now:
- Clicking `Refresh News Coverage` starts background refresh.
- The page keeps old coverage on screen.
- A small animated status banner appears.
- When the task finishes:
  - if new matched content arrived, the page reloads from store with a cache bust and shows success;
  - if no new content exists, the page shows a brief `No new messages` banner and auto-dismisses.

Why:
- The old interaction looked like a fake button because the page did not expose refresh state.
- A no-op refresh should still communicate that coverage was checked and already current.

### 4. `MSFT` alias coverage fixed

`MSFT` now resolves to a Microsoft-aware canonical asset instead of a ticker-only generic stock asset.

Why:
- Microsoft news is usually written as `Microsoft`, not `MSFT`.
- The old generic stock alias set was too weak, so relevant Microsoft articles often failed relevance matching and appeared as "no news".

Implementation details:
- Added a known `MSFT` asset with `Microsoft`, `Microsoft Corporation`, `Azure`, `Windows`, `Office`, `Copilot`, `Xbox`, and `Satya Nadella` context terms.

Files:
- `backend/application/services/messages/assets.py`

### 5. Price-response labeling now prefers existing market data storage/interfaces

Price-response labeling now tries database-backed market data first before falling back to existing external market-data clients.

Why:
- The requirement was to use the existing market data layer / database where possible rather than re-deriving prices from scratch.
- Existing internal market data should be reused when available.

Current source order:
- Stocks: `clean_data.stock_market_data`
- Crypto: `clean_data.clean_prices_historic`
- Fallbacks remain:
  - `PolygonClient` for stocks/crypto/forex
  - `TwelveDataClient` for futures/gold

Important limitation:
- The current database has sparse stock history and incomplete crypto coverage for some symbols, so the fallback clients are still required in practice.

File:
- `backend/application/services/messages/price_response.py`

### 6. Future 24h response now means future one-day return

Per the updated requirement, the realized response is explicitly the future one-day return from the first tradable point after publication.

Behavior change:
- If the event is already older than 24 hours and the service still cannot find a valid end point, the label now becomes `unavailable` instead of staying `pending` forever.

Why:
- This prevents stale `Pending` states from lingering when the market window has already passed.

### 7. Calibration now falls back to pooled history when per-asset-class history is sparse

Calibration fitting still prefers per-asset-class data, but now falls back to a pooled global monotonic calibrator when the class-specific sample is too small.

Why:
- `History needed` was too sticky for sparse asset classes.
- A conservative pooled monotonic calibrator is better than never exposing calibrated output at all.
- This keeps the model explainable and deterministic while improving availability.

Implementation details:
- Class-specific minimum sample size is now env-configurable and defaults to a lower production threshold.
- If class-level samples are insufficient but pooled global labeled history is strong enough, calibration completes using pooled data.
- The frontend still distinguishes true missing calibration from completed calibration.

File:
- `backend/application/services/messages/calibration.py`

### 8. Stale running task recovery

The queue now automatically recovers stale `running` tasks on startup and during claims.

Why:
- Old workers or crashes can leave tasks stuck in `running`.
- Those zombie tasks block fresh refresh/calibration work and make the pipeline look permanently busy.

Implementation details:
- Added stale-task recovery for message queue rows claimed too long ago.
- The queue start-up path requeues stale work before workers begin polling.
- Batch claiming for `impact_enrichment` is now suppressed when a `news_refresh` task is queued, so UI refreshes are more responsive.

Files:
- `backend/application/services/messages/cache.py`
- `backend/application/services/messages/tasks.py`

### 9. Pipeline status page

A new protected page shows:
- queued/running/failed tasks,
- task age,
- task error state,
- assets still waiting on scoring, price labels, or calibration.

Why:
- This makes it possible to see whether the system is actually working or blocked.
- It also gives a direct operational view into long-lived `pending` states.

Files:
- `frontend/src/pages/Analysis/MessagePipelinePage.jsx`
- `frontend/src/App.js`
- `backend/application/services/messages/service.py`
- `backend/application/main.py`

## Validation

### Automated

- `python -m pytest backend/test_message_intelligence.py backend/test_message_impact_scoring.py -q`
  - result: `13 passed`
- Frontend production build succeeded in Docker.

### API validation

- `MSFT` now returns buffered Microsoft-aware coverage instead of a generic unusable ticker-only asset.
- `POST /api/messages/news/refresh?async_mode=true`
  - returns durable queued task metadata
- `GET /api/messages/news/refresh-status`
  - transitions through `queued -> running -> done`
  - returns `no_new_messages` when nothing newer exists
- `BTC` summary now shows calibrated impact using the refreshed calibrator instead of staying locked at `History needed`.

### Browser validation

Headless Chrome was used against the running Docker frontend:
- authenticated into the protected app by seeding local storage for a test user
- opened `/analysis/messages`
- confirmed the page rendered `Message Intelligence`
- clicked `Refresh News Coverage`
- confirmed the animated refresh banner appeared while the old page contents stayed visible
- opened `/analysis/messages/pipeline`
- confirmed the pipeline page rendered queue and pending-assets sections

Screenshots saved to:
- `doc/task/message-intelligence-browser-check.png`
- `doc/task/message-pipeline-browser-check.png`

## Design Justification

### Why buffered-first instead of blocking refresh?

Because the system already stores usable historical news and impact metrics. Throwing those away at render time only hurts UX. Buffered-first is the right product tradeoff when freshness and latency both matter.

### Why queue `news_refresh` instead of leaving it synchronous?

Because refresh is no longer tied to the life of a single browser request. This makes the system safer under navigation churn and multi-user load, and it aligns refresh with the existing durable async design for enrichment/calibration.

### Why pooled calibration fallback?

Because `History needed` is correct when there is truly no usable history, but it becomes too conservative when the repository already has enough labeled history in aggregate. A pooled monotonic fallback preserves explainability and improves availability.

### Why recover stale running tasks?

Because operationally, stale `running` rows are worse than ordinary queue backlog. They hide work from the scheduler and can make the UI appear permanently stuck even though the service is healthy.

## Remaining Limitations

- Stock/fx/futures historical coverage in the database is still uneven, so price-response labeling still needs the existing market-data clients as fallback.
- Some assets may still show `low_coverage` when publisher-side coverage is genuinely sparse.
- The queue is intentionally conservative to protect memory/GPU; a very large backlog can still delay refresh completion, but the page now makes that state visible instead of looking broken.
