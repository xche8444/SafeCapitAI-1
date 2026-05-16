# Message Intelligence DB-First Daily Refresh Refinement

Date: 2026-03-30

## Goal

Refine the Message Intelligence News page so it behaves like a user-facing product instead of a developer diagnostics surface.

This task specifically addressed:

1. The page looking stalled because `Fetching latest information` could remain visible for too long.
2. The pipeline appearing stuck because background refresh work was not visibly progressing.
3. The page feeling slow when the browser had no cache.
4. The page fetching or attempting to fetch new web news too aggressively.
5. The `Coverage By Source` chart being a poor use of space for an operational page.
6. Too many developer-centric labels being exposed to end users.

One important requirement from the user was preserved exactly:

- The new DB-first behavior is only for the Message Intelligence page.
- Existing Dashboard behavior must not be changed by this optimization.

## User-Facing Behavior After This Change

### 1. Page load is now DB-first for Message Intelligence only

The standalone Message Intelligence page now loads from a dedicated page endpoint:

- `GET /api/messages/news/page`

This endpoint reads already-scored Message Intelligence data from the database first and returns:

- asset summary
- market backdrop summary
- saved feed items
- saved coverage/source breakdown
- latest refresh state
- automatic refresh state

It does not block on web crawling.

This means a user entering `/analysis/messages` now sees saved results first instead of waiting for a fresh crawl.

### 1.1 Asset switching now uses page-local cache first

In addition to the database-first backend path, the frontend now keeps a short-lived page cache per asset for this page.

Cache behavior:

- keyed by user + asset type + asset symbol
- stored in session storage
- reused for fast asset switching
- refreshed silently from the backend after the cached view is shown

Justification:

- the user specifically observed that switching assets still briefly showed a loading banner
- once a page payload has already been loaded for an asset, there is no reason to block the UI again just to re-read the same saved snapshot

This means:

- previously opened assets switch almost instantly
- the backend still refreshes the saved snapshot quietly behind the scenes
- this optimization remains page-local and does not alter Dashboard flow

### 2. Automatic refresh is now limited to once per day after noon

The Message Intelligence page now auto-refreshes only under this rule:

- after local noon
- at most once per day
- only when the page is visited

The local timezone and hour come from:

- `MESSAGE_AUTO_REFRESH_TZ` default `Asia/Shanghai`
- `MESSAGE_AUTO_REFRESH_HOUR` default `12`

At other times:

- the page does not automatically fetch fresh web news
- the page only shows saved results

This directly reduces wasted crawling, noisy queue activity, and “always spinning” behavior.

### 3. Manual refresh remains available and now returns clear status

The `Refresh now` button still queues a refresh, but the UI now resolves into one of:

- `Latest information loaded`
- `No new messages`
- `Refresh failed`

The loading indicator no longer just spins with no resolution.

### 4. Coverage chart removed and replaced with source filter buttons

The previous `Coverage By Source` histogram was removed.

It was replaced with compact source filter buttons:

- `Show all (N)`
- `Reuters (3)`
- `NewsAPI (1)`
- etc.

This is a better fit for a page where users want to focus the feed quickly instead of interpreting another chart.

### 5. Developer-centric labels were reduced

The page still exposes important model outputs, but in a more user-readable form.

Removed from the main feed presentation:

- raw vs calibrated chip spam
- multiple status chips for every article
- backend/model plumbing labels
- relevance/debug-oriented tags everywhere

Kept because the user explicitly requested them:

- `Judgement confidence`
- `Matched to this asset by`

These are now shown in a more natural card-like form inside each article rather than as engineering tags.

### 6. Impact labels now preserve numbers and use more sensitive advice

The earlier user-facing label `Impact still unclear` was too coarse because many real article scores sit in a low-but-meaningful range.

The feed now keeps the score visible and pairs it with a more sensitive recommendation layer.

Examples:

- `Impact +13.20` + `Strong positive signal`
- `Impact +4.80` + `Positive tilt`
- `Impact +1.90` + `Slight positive tilt`
- `Impact -2.10` + `Slight negative tilt`
- `Impact +0.70` + `Watch for follow-through`

Justification:

- users should not lose the raw signal strength
- article-level signals often matter before they cross the much stricter bullish/bearish classification thresholds
- a paired number plus guidance is more actionable than a flat neutral-style label

## Current Message Intelligence Read Flow

The current Message Intelligence page now loads like this:

1. Frontend route `/analysis/messages` renders.
2. Frontend calls `messageIntelligenceService.getNewsPage(...)`.
3. Backend executes `MessageIntelligenceService.get_news_page(...)`.
4. Backend reads existing Message Intelligence article scores from the database.
5. Backend returns the saved summary/feed/coverage immediately.
6. Backend also evaluates whether the automatic refresh window is open and whether today’s auto refresh has already run.
7. If eligible, the backend queues a `news_refresh` task for today.
8. The page shows saved content immediately and only polls refresh status if a refresh task is actually queued or running.

This is deliberately different from the older summary/feed/coverage endpoints.

### Why this is page-only

The older endpoints still exist and still preserve older behavior for compatibility:

- `/api/messages/news/summary`
- `/api/messages/news/feed`
- `/api/messages/news/coverage`

Those were not switched over to the new page-only DB-first behavior because the user explicitly asked not to affect the Dashboard.

So the new optimization is isolated to the Message page via:

- `GET /api/messages/news/page`

## Backend Changes

### New page-only endpoint

Added:

- `backend/application/main.py`
  - `GET /api/messages/news/page`

This endpoint is intentionally not wrapped in the generic cache-first layer used by some other endpoints.

Justification:

- We need the auto-refresh state to be evaluated on each page visit.
- Reusing an old endpoint-level cache snapshot could prevent the noon-window auto refresh from being enqueued when it should.
- The actual page payload is already DB-first and bounded, so it is safe to read directly.

### New page aggregation method

Added:

- `MessageIntelligenceService.get_news_page(...)`
- `MessageIntelligenceService._load_page_bundle(...)`
- `MessageIntelligenceService._queue_daily_auto_refresh_if_needed(...)`
- `MessageIntelligenceService._load_auto_refresh_state(...)`

These are page-specific helpers.

They do not replace the older `get_news_bundle(...)` behavior used by the summary/feed/coverage endpoints.

### Automatic refresh window model

Added local-time helpers:

- `_local_now()`
- `_auto_refresh_day_key()`
- `_next_auto_refresh_window()`

New behavior:

- auto refresh reason is stored as `auto_daily:YYYYMMDD`
- that reason becomes part of the queue task key
- only one automatic refresh task is allowed per asset per local day

This guarantees:

- no repeated auto refresh loops
- no repeated crawling during the same day
- a stable user-facing status for today’s automatic refresh

### Refresh state normalization

The queue row state and user-facing state are now normalized separately:

- queue `done` becomes user-facing `updated` or `no_new_messages`
- user-facing status no longer stays as a vague terminal `done`

This makes frontend behavior simpler and more user-readable.

### Old blocking calibration task neutralized

An old low-value backlog problem was discovered:

- a market-wide `calibration_refresh` task could keep occupying the only message worker
- that blocked interactive `news_refresh` tasks from being picked up promptly

To fix that, `service.py` now skips calibration refresh for:

- `asset_type == "market"`

Justification:

- market-wide calibration is not required for the interactive asset workflow
- it is expensive
- it was creating poor queue latency for user-driven refresh requests

This change improves queue responsiveness without changing the primary scoring formulas.

### Page query volume reduced

The first version of the new page endpoint still read too many stored rows:

- up to 150 asset articles
- up to 150 market articles

This was then reduced only for the page endpoint to:

- up to `max(limit, 60)` matched asset articles
- up to `80` market articles

Justification:

- the page only displays a feed subset
- the page does not need very deep history to render a useful summary
- this noticeably improved first-load latency

Measured improvement during validation:

- page endpoint roughly dropped to about `1.8s` for `MSFT` after this reduction

## Frontend Changes

### Message Intelligence page

Updated:

- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`

Key changes:

1. Switched from 3 parallel message API calls to 1 page-level API call.
2. Removed automatic refresh on every page load.
3. Added page-only polling only when a real refresh task is queued/running.
4. Added page-local asset cache so previously opened assets render immediately.
5. Replaced coverage chart with source filter buttons.
6. Simplified card copy and removed most developer-only framing.
7. Kept pipeline access via a secondary button.

### Message feed

Updated:

- `frontend/src/components/messages/MessageFeed.jsx`

Key changes:

1. Feed is now styled as a user-readable article list.
2. Keeps:
   - source
   - impact direction
   - impact score
   - summary
   - relative time
   - next-day reaction text
   - judgement confidence
   - matched aliases
3. Removes:
   - per-article debugging chips
   - backend plumbing text
   - multiple pipeline status pills

## Queue and Refresh Status Semantics

The page now distinguishes between:

### Refresh status

Represents the latest actual refresh task state for the selected asset.

Typical values:

- `idle`
- `queued`
- `running`
- `updated`
- `no_new_messages`
- `failed`

### Auto refresh status

Represents whether the once-per-day automatic refresh window has already been used.

Typical values:

- `waiting_for_window`
- `idle`
- `queued`
- `running`
- `updated`
- `no_new_messages`
- `failed`

Extra fields include:

- `today_attempted`
- `window_open`
- `next_window_at`
- `timezone`
- `hour`

This is what lets the page say things like:

- automatic refresh begins after noon
- automatic refresh checked today and found no new articles
- automatic refresh failed today

## Files Changed In This Task

### Backend

- `backend/application/services/messages/service.py`
- `backend/application/main.py`
- `backend/test_message_intelligence.py`

### Frontend

- `frontend/src/services/messageIntelligenceService.js`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `frontend/src/components/messages/MessageFeed.jsx`

### Documentation

- `doc/task/20260330-message-intelligence-db-first-daily-refresh.md`

## Validation Performed

### Automated tests

Passed:

- `python -m pytest backend/test_message_intelligence.py backend/test_message_impact_scoring.py -q`
- result: `15 passed`

### Frontend build

Passed in Docker build:

- `docker compose -f docker-compose.yml -f docker-compose.gpu.yml build backend frontend`

Known unrelated warning still present:

- `frontend/src/pages/Signup.js`
- duplicate key `influencerCode`

### API validation

Validated:

- `GET /api/messages/news/page?asset=MSFT&asset_type=stock`
- `GET /api/messages/news/refresh-status?asset=MSFT&asset_type=stock`

Observed:

- page endpoint returns saved data first
- automatic refresh status is recorded
- automatic refresh does not stay stuck in a meaningless pending state
- when no newer articles exist, status resolves to `no_new_messages`

### Browser validation

Validated in headless Chrome:

- Message page opens successfully
- page shows saved analysis without default fetching banner
- source buttons render
- `Coverage By Source` chart is gone
- manual refresh shows a loading state and resolves to `No new messages`
- `Judgement confidence` and `Matched to this asset by` are visible in the feed

Screenshot saved:

- `doc/task/message-intelligence-db-first-page-check.png`

## Limitations / Follow-Ups

1. The page is now much faster, but authentication/session verification and the watchlist sidebar still add some overhead on first browser entry.
2. The page endpoint is optimized for user-facing speed, not for deep archival analysis.
3. Pipeline backlog can still exist for price-response labeling, but it no longer causes the page to auto-refresh endlessly.
4. The new DB-first behavior is intentionally isolated to the Message Intelligence page and does not change Dashboard data flow.
