# Working Tree vs Git Baseline Log

Date: 2026-04-06

## Baseline

- Current branch: `main`
- Git baseline commit: `d6a9dfe`
- Baseline ref status at log time: local `HEAD` and `origin/main` point to the same commit
- This document therefore records the **current working tree changes relative to the latest tracked git baseline**, not a divergence between local `HEAD` and remote `main`

## Change Scope Summary

- Modified tracked files: `10`
- Untracked additions: `2` logical additions
  - `backend/application/services/news/`
  - `doc/2026-04-05-marketaux-multi-key-news-supplement.md`
- Main themes:
  - Added `MarketAux` as a supplemental multi-key news provider
  - Expanded Message Intelligence news window from `4` days to `10` days
  - Added Message Intelligence feed pagination and better source consistency
  - Preserved DB-first / manual-or-noon-refresh behavior while improving displayed review-only items
  - Filtered quote-snapshot pseudo-news from crypto/FX style feeds
  - Fixed frontend API error handling for login and other failed requests
  - Extended forex asset term construction for pair-aware queries such as `AUD/USD`

## File-by-File Log

### 1. `.env`

- Added `MARKETAUX_API_KEY_1` through `MARKETAUX_API_KEY_8`
- Purpose: provide multiple MarketAux keys for live fallback / rotation
- No other behavior change in this file beyond the new env keys

### 2. `backend/application/services/news/marketaux.py` (new)

- Added a new shared MarketAux client module
- Responsibilities:
  - collect keys from `MARKETAUX_API_KEYS`, `MARKETAUX_API_KEY`, and indexed `MARKETAUX_API_KEY_n`
  - dedupe configured keys
  - rotate keys in round-robin order
  - place failing/rate-limited keys on cooldown
  - call the MarketAux `/v1/news/all` API
  - build asset-aware search expressions
  - normalize MarketAux timestamps
- Key runtime behavior:
  - retries by moving to the next key instead of repeatedly hammering one exhausted key
  - distinguishes short cooldown and long cooldown conditions
  - supports asset types `stock`, `crypto`, `forex`, `market`; `futures` still uses search-term style enrichment rather than a dedicated entity type

### 3. `backend/application/services/news/__init__.py` (new)

- Added package export for:
  - `MarketAuxClient`
  - `MarketAuxFetchResult`
  - `parse_marketaux_datetime`

### 4. `backend/application/clients/news_sentiment.py`

- Integrated MarketAux into the dashboard / news-sentiment path
- Added stronger item dedupe by:
  - normalized title
  - canonicalized URL without query / fragment
- Added MarketAux response normalization:
  - converts MarketAux articles into the existing news sentiment item format
  - maps entity sentiment scores into local labels
  - averages matched entity sentiment into `overall_sentiment_score`
- New fallback logic:
  - if Alpha Vantage is missing, MarketAux can become the live source before DB fallback
  - if Alpha Vantage is present but sparse, MarketAux supplements it
  - if both live providers are sparse, local DB fallback still applies
- Net effect:
  - existing endpoints remain the same
  - dashboard/news sentiment can now pull more asset-specific articles without changing the public API surface

### 5. `backend/application/services/messages/__init__.py`

- Reworked to lazy-import `MessageIntelligenceService`
- Purpose:
  - avoid pulling the entire Message Intelligence dependency graph too early
  - make the new shared MarketAux module easier to import without circular import side effects

### 6. `backend/application/services/messages/assets.py`

- Extended forex metadata with central-bank hints:
  - `fed`, `ecb`, `boe`, `boj`, `rba`, `rbnz`, etc.
- Updated forex term builder to include:
  - `"{base} {quote} pair"`
  - `"{base_name} forecast"`
  - `"{pair_display} forecast"`
  - both base and quote central-bank terms in query/context terms
- Intent:
  - improve pair-aware news retrieval for forex assets
  - especially help assets such as `AUDUSD` where relevant coverage often mentions `RBA` or `Australian Dollar` rather than the exact pair symbol

### 7. `backend/application/services/messages/sources.py`

- Added `MarketAux API` as an extra provider inside Message Intelligence refresh discovery
- Added `parse_marketaux_datetime` integration and a shared `MarketAuxClient`
- Added `_fetch_marketaux_asset_news(...)`
  - fetches MarketAux items for a canonical asset
  - removes duplicates by canonical URL
  - applies initial relevance filtering before building provider items
- Extended forex Google News targeting:
  - now adds a second query built from top context terms for better pair discovery
- Important architectural note:
  - this change **does not create a new refresh trigger**
  - MarketAux only participates when the existing Message Intelligence refresh flow runs

### 8. `backend/application/services/messages/service.py`

- Increased Message Intelligence lookback defaults:
  - `DEFAULT_LOOKBACK_HOURS: 96 -> 240`
  - `BUFFER_LOOKBACK_HOURS: 168 -> 240`
- Added database deadlock retry helper for refresh/readback paths
- Added quote-snapshot pseudo-news filter:
  - removes titles shaped like `BTC-USD Bitcoin USD 66,959.83 -442.88 (-0.66%)`
  - filter currently targets sources/patterns that behave like price snapshot pages
- Changed display model:
  - `ScoredArticle` now carries `display_status` and `filter_reason`
- Added review-only display path:
  - saved articles that only pass basic alias matching can still appear in the feed
  - they are shown as review-only / unscored instead of being forced through full scoring
- Added `_load_display_articles(...)`
  - merges visible scored items and review-only suppressed items
  - keeps visible items first
  - sorts both groups newest to oldest
- Changed bundle construction:
  - source breakdown now derives from displayed items, with visible/suppressed counts
  - feed preview now reflects the actual display set
- Page-level result loading now returns `display_articles[:limit]` instead of only the scored subset
- Net effect on Message Intelligence:
  - 10-day window
  - more transparent source counts
  - suppressed items can still be inspected
  - quote-snapshot noise is removed from the message feed

### 9. `backend/application/main.py`

- Updated Message Intelligence endpoint defaults from `96h` to `240h` for:
  - `/api/messages/news/summary`
  - `/api/messages/news/feed`
  - `/api/messages/news/coverage`
  - `/api/messages/news/page`
  - `/api/messages/news/refresh`
  - `/api/messages/news/refresh-status`
- Increased feed/page limit upper bound from `100` to `250` for the feed/page endpoints
- This is an API default change only; endpoint names and general contract remain the same

### 10. `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`

- Bumped local page cache version from `v6` to `v7`
- Introduced client-side constants:
  - `MESSAGE_LOOKBACK_HOURS = 240`
  - `MESSAGE_FETCH_LIMIT = 200`
  - `FEED_PAGE_SIZE = 10`
- Request behavior changes:
  - page and refresh requests now explicitly ask for a 10-day window
  - page requests pull up to `200` saved articles to support source filtering + pagination
- UI changes:
  - source options now derive from the actual loaded feed items
  - source counts include suppressed-count tracking
  - feed ordering is newest to oldest, with suppressed items always pushed below visible items
  - added pagination controls
  - added feed window label and visible/suppressed summary
  - updated explanatory copy to mention the 10-day DB-first model

### 11. `frontend/src/components/messages/MessageFeed.jsx`

- Added explicit display treatment for:
  - `review_only_unscored`
  - `suppressed` items
- New UI behavior:
  - review-only items display `Basic alias match only`
  - suppressed items display `Review only`
  - filter reasons are rendered in a dedicated explanation block
- Result:
  - users can now see why some items were pushed below the main scored feed

### 12. `frontend/src/services/api.js`

- Fixed double-read bug on failed `fetch` responses
- Old behavior:
  - attempted `response.json()`
  - then attempted `response.text()` on the same body if JSON parsing failed
  - this caused `Failed to execute 'text' on 'Response': body stream already read`
- New behavior:
  - read body once with `response.text()`
  - parse JSON from that string when possible
  - otherwise keep plain text
- Practical impact:
  - login failures and similar API failures now show the real backend error instead of a frontend body-stream exception

## Untracked Additions

### `doc/2026-04-05-marketaux-multi-key-news-supplement.md`

- Added implementation note for the MarketAux supplement work
- Covers:
  - scope
  - key rotation behavior
  - where MarketAux was integrated
  - validation notes

### Local `__pycache__` under `backend/application/services/news/`

- Present in the working tree because Python compiled the new module locally
- This is not a source change and should normally stay uncommitted

## Functional Delta Summary

Compared with the git baseline, the current working tree now behaves differently in these ways:

- Message Intelligence reads a `10-day` window by default instead of `4 days`
- Message Intelligence feed can surface review-only saved articles below the primary scored feed
- Message Intelligence hides quote-snapshot pseudo-news
- Dashboard/news sentiment can use MarketAux as a supplemental or fallback live source
- Forex assets have broader pair-aware query context
- Frontend login and other failed API requests now surface the actual backend error

## Compatibility / Risk Notes

- `.env` now contains additional live API credentials; this increases local capability but should be handled carefully in commits and sharing
- The current frontend still uses client-side pagination over a fetched batch (`200`) rather than true backend pagination
- Review-only items are displayable but intentionally remain outside the main scoring path
- The local `__pycache__` files are development artifacts, not part of the intended source delta

## Recommended Next Commit Grouping

If these changes are committed, the cleanest grouping would be:

1. `MarketAux supplemental provider`
2. `Message Intelligence feed window / display / filtering improvements`
3. `Frontend API error handling fix`
4. `Documentation additions`

