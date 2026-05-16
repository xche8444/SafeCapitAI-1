# Message Intelligence: stock snapshot fill + next-day reaction fallback

## What was broken

### 1. Stock snapshots looked incomplete even after data ingestion

- `clean_data.stock_market_data` had already been backfilled to the latest completed market day for the active stock universe.
- But `/api/comprehensive/top_list?market=stocks` was still serving old results because:
  - the query was pulling the latest row for every historical ticker in `clean_data.stock_market_data`, including stale legacy symbols such as `FB` and `NFLX`
  - the endpoint cache was still reusing an older snapshot payload

### 2. `Expected next-day move: History needed` was misleading for stocks like `NVDA`

- The backend price-response feature itself was working.
- `analytics.message_price_responses` already had `complete` labels for a subset of `NVDA` articles.
- `analytics.message_calibration_models` also already had a complete `stock` asset-type calibration model.
- The failure happened in `load_calibration_snapshot()`:
  - the query always preferred `symbol` scope first
  - if the symbol row existed but had `status = insufficient_history`, it was still returned
  - the code never fell through to the already-complete `asset_type = stock` model

That made the feed and summary incorrectly surface `History needed` even when a usable fallback model already existed.

### 3. `Next-day reaction` was artificially limited to stocks in the UI

- The backend already had expected next-day move outputs for crypto, forex, and futures.
- The frontend copy in `MessageFeed.jsx` still hardcoded the reaction line to stock-only.

## What changed

### Backend

- `backend/application/services/messages/calibration.py`
  - `load_calibration_snapshot()` now orders models by:
    1. `status = complete`
    2. `status = pending`
    3. `status = insufficient_history`
    4. `status = unavailable`
  - and only then by scope:
    1. `symbol`
    2. `asset_type`
    3. `pooled_global`

This preserves symbol-first behavior when the symbol model is actually ready, but correctly falls back to an already-complete broader model when symbol history is still sparse.

- `backend/application/services/stock_snapshots.py`
  - `load_latest_stock_snapshots()` now restricts the top-list query to the current `reference.cryptocurrencies` stock universe instead of all historical rows in `clean_data.stock_market_data`.

- `backend/application/main.py`
  - bumped Message Intelligence cache keys to `messages_news_*_v8`
  - bumped stock top-list cache key to `market_list:stocks:v4`

## Frontend

- `frontend/src/components/messages/MessageFeed.jsx`
  - removed the stock-only restriction for `Next-day reaction`
  - reaction copy now works for all asset classes
  - if `expected_next_day_move` exists, it is shown regardless of asset type
  - if only `ret_24h` exists, the observed move is shown
  - if calibration is still sparse, the UI says history is needed instead of implying the feature is unsupported

- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
  - bumped the page session cache version to `v3` so the browser stops reusing stale pre-fix payloads

## Validation

### Stock snapshots

- Re-ran `refresh_stock_snapshots(force=True)` inside the backend container
- Confirmed `clean_data.stock_market_data` had all 16 active stock symbols at `2026-03-30`
- Confirmed live API now returns:
  - `count = 16`
  - `snapshot_count = 16`
  - `is_fresh = true`

### Next-day reaction

- Live backend verification after redeploy:
  - `NVDA / stock` now returns non-null `expected_next_day_move` and `calibration_status = complete`
  - `BTC / crypto` returns non-null `expected_next_day_move`
  - `GOLD / futures` returns non-null `expected_next_day_move`
  - `EURUSD / forex` returns non-null `expected_next_day_move`

### Tests

- `python -m pytest backend/test_message_impact_scoring.py -q`
- `python -m pytest backend/test_stock_snapshots.py -q`

Both passed after the fixes.

## Practical outcome

- The stock snapshot path is now fully caught up for the active stock universe.
- `Expected next-day move` no longer gets stuck at `History needed` just because symbol-level history is sparse.
- Message Intelligence can now surface next-day reaction predictions across stock, crypto, forex, and futures.
