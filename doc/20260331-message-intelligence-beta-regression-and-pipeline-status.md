# Message Intelligence: Beta Regression and Smarter Pipeline Status

## Why this change was made

The previous `Next-day reaction` experience mixed two different ideas:

1. The news article's own expected impact score.
2. The realized or pending 24h market response label.

That made the UI harder to read. It also caused `Pipeline Status` to look frozen because the summary was derived from only the first 40 queue rows, while old `price_response` backlog dominated the panel.

## What changed

### 1. `Next-day reaction` now uses expected impact -> expected next-day move beta

The system now fits a per-asset-type regression:

- feature: `signed_impact_raw`
- target: realized `ret_24h * 100`
- model: `sklearn.linear_model.LinearRegression`
- imputation: `sklearn.impute.SimpleImputer(strategy="mean")`

This produces:

- `regression_beta`
- `regression_intercept`
- `expected_next_day_move`

So the UI can say:

- `Expected next-day move +0.48%`

instead of only saying that the reaction is pending or unclear.

### 1.1 Beta scope is now symbol-first

Calibration now resolves in this order:

1. symbol-level snapshot, for example `MSFT` or `AAPL`
2. asset-type snapshot, for example `stock`
3. pooled global snapshot

This keeps the system production-safe when a symbol has too little realized 24h history, while still preferring per-symbol beta as soon as enough labeled samples exist.

### 2. Raw impact and expected next-day move are now shown as different concepts

- `Expected Impact` remains the raw article impact signal.
- `Expected next-day move` is the beta-derived expected 24h move.

This avoids pretending that a price-response forecast and a news-impact score are the same thing.

### 3. Pipeline Status now separates live work from stale backlog

The backend summary now reports:

- `running_tasks`
- `ready_queue_tasks`
- `scheduled_tasks`
- `stale_backlog_tasks`
- `ready_price_response_tasks`
- `ready_refresh_tasks`

This makes it obvious when the queue is mostly old price-label backlog rather than active refresh work.

## Practical implications

- Existing Message Intelligence acquisition and scoring still work.
- Feed items now expose regression fields without removing existing fields.
- Old rows can still get expected-move values on read via snapshot hydration.
- Cached `summary/feed/coverage` endpoints were version-bumped so the frontend stops reading stale payload shapes.

## Main files changed

- `backend/application/services/messages/calibration.py`
- `backend/application/services/messages/service.py`
- `backend/application/services/messages/cache.py`
- `backend/application/main.py`
- `frontend/src/components/messages/MessageFeed.jsx`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `frontend/src/pages/Analysis/MessagePipelinePage.jsx`
- `backend/test_message_impact_scoring.py`
