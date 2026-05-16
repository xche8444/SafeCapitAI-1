# Portfolio Neo Grey Test Worklog

Date: 2026-04-25

This worklog records the `/portfolio-neo` grey-test rebuild and follow-up refinements, ordered from largest to smallest implementation surface.

## 1. New `/portfolio-neo` Risk Workstation Page

Files:

- `frontend/src/pages/PortfolioNeoPage.jsx`
- `frontend/src/App.js`

Change size:

- Added a new 2,000+ line professional portfolio-risk workstation page.
- Registered `/portfolio-neo` as a protected route.
- Hid the global chatbot and footer on the full-screen workstation route.

What changed:

- Built a full-width, dense investment-analysis workspace with:
  - portfolio health deck
  - MTD, Sharpe, volatility, max drawdown, VaR, and expected shortfall metrics
  - allocation structure visualization with direct asset-class labels
  - performance and drawdown charting
  - risk contribution, correlation, concentration, and explainability views
  - stress scenario cards
  - custom Scenario Studio
  - saved stress scenario library
  - optimizer and commentary workspace
- Added automatic drawer behavior:
  - `Stress & Tail Risk` and `Optimization & Commentary` collapse both side drawers.
  - Other tabs reopen both side drawers.
- Removed the old top action chips requested for cleanup:
  - `Stress`
  - `Optimize`
  - `Export`
- Kept only:
  - `Refresh`
  - `Allocation`
- Reordered Stress & Tail Risk so scenario result cards appear before Scenario Studio and saved scenarios.
- Added frontend cache hydration so cached page data appears immediately while the server response resolves.

## 2. Portfolio Neo Visual System

File:

- `frontend/src/index.css`

Change size:

- Added the largest CSS block in the change set.

What changed:

- Added a purpose-built dark professional finance UI layer for `/portfolio-neo`.
- Added compact grids, drawer states, action buttons, health deck states, optimizer styling, efficient frontier styling, allocation label styling, and responsive behavior.
- Added an allocation drawer width rule:
  - desktop width is about one-third to two-fifths of the viewport
  - smaller screens fall back to a wide mobile drawer
- Kept the page full-width and dense rather than card-heavy or marketing-like.

## 3. Allocation Editor Drawer Rebuild

File:

- `frontend/src/components/portfolio/PortfolioEditorSheet.jsx`

Change size:

- Major rewrite of the allocation editor search and weight behavior.

What changed:

- Replaced the allocation drawer search with the same data model and visual behavior as Dashboard `Your Assets Watch List`:
  - same category list: Crypto, Stocks, Forex, Futures
  - same category icons and color tags
  - same hot asset seeds
  - same preference catalog source
  - same remote watchlist asset search endpoint
  - same user watchlist linkage
- Kept the requested behavior difference:
  - Dashboard picker opens by hover/focus behavior.
  - Allocation picker opens by click/focus only and closes on outside click or Escape.
- Added watchlist integration:
  - Adding from allocation search also syncs the asset into the user's watchlist.
  - Local watchlist cache updates after successful add.
- Changed new asset allocation behavior:
  - newly added assets enter the allocation draft at `0.00%`
  - they do not silently take risk budget
  - the user explicitly raises weight with slider or +/- controls
- Added cash funding behavior:
  - when the draft is already 100% and Cash has weight, increasing a non-cash asset automatically reduces Cash first
  - example verified: BTC added at 0%, then +5% makes Cash move from 100% to 95%
  - if the draft is below 100%, new risk weight uses the free allocation gap before touching Cash

## 4. Backend Portfolio Page Cache and Optimization Payload

File:

- `backend/application/services/portfolio/service.py`

Change size:

- Large backend service change.

What changed:

- Added `force_refresh` support to portfolio page generation.
- Added DB-first cache for portfolio page payloads using the existing `cache.price_snapshot` storage path.
- Cache key includes:
  - hashed user token
  - lookback days
  - latest market cache date
  - base currency
  - holdings and weights
  - custom stress scenarios
- Added cache metadata to responses:
  - computed response: `meta.cache.hit = false`
  - DB-first response: `meta.cache.hit = true`
- Kept cache fallback safe when local tests do not have psycopg2 or DB cache dependencies installed.
- Expanded optimizer output to support:
  - GMVP
  - max Sharpe
  - Black-Litterman variants
  - current allocation marker
  - optimized allocation marker
  - allocation change list
  - stress-scenario-linked Black-Litterman views

## 5. Portfolio Analytics Enhancements

File:

- `backend/application/services/portfolio/analytics.py`

Change size:

- Medium backend analytics change.

What changed:

- Added and refined optimization helpers used by the new optimizer workspace.
- Added max-Sharpe support next to GMVP.
- Improved efficient-frontier data output so the frontend can render a more professional frontier with current and optimized points.
- Extended Black-Litterman output inputs and downstream payload support.

## 6. Portfolio Service Client API

File:

- `frontend/src/services/portfolioService.js`

Change size:

- Small service wrapper change.

What changed:

- Added allocation-editor access to:
  - `getWatchlistAssets`
  - `addWatchlistAsset`
- Added `forceRefresh` support for portfolio page requests.
- Refresh now sends `refresh=true` to bypass the backend cache.

## 7. Route Query Parameter

File:

- `backend/presentation/routes.py`

Change size:

- Small route change.

What changed:

- Added `refresh` query parameter to:
  - `GET /v1/users/{username}/portfolio/page`
- Passed it through to `PortfolioAnalyticsService.build_portfolio_page(..., force_refresh=refresh)`.

## 8. Navbar Portfolio Default

File:

- `frontend/src/components/Navbar.js`

Change size:

- Small navigation change.

What changed:

- Main navbar Portfolio now routes to `/portfolio-neo` by default.
- Portfolio active state recognizes both:
  - `/portfolio`
  - `/portfolio-neo`
- Desktop and mobile navbar handlers were updated.

## Verification

Commands and checks run:

- `python -m pytest backend/test_portfolio_analytics.py backend/test_portfolio_service.py`
  - result: `15 passed`
- `python -m py_compile backend/application/services/portfolio/service.py backend/presentation/routes.py`
  - result: passed
- `docker compose build frontend`
  - result: Vite production build passed
- `docker compose up -d --no-deps frontend`
  - result: frontend container recreated from the new image without `--force-recreate`
- `docker compose restart backend`
  - used after copying backend code directly into the running backend container to avoid a slow backend rebuild
- Browser checks with Playwright and installed Chrome:
  - `/portfolio-neo` opens while authenticated
  - top toolbar only shows `Refresh` and `Allocation`
  - allocation drawer opens at about 40% viewport width
  - allocation search opens on click, not before click
  - stress scenario cards render before Scenario Studio
  - Stress and Optimization tabs collapse both side drawers
  - Overview reopens both side drawers
  - adding BTC from allocation search adds it to watchlist
  - added BTC starts at `0.00%`
  - increasing BTC to `5.00%` reduces Cash to `95.00%`
- Cache check:
  - first request with `refresh=true`: `meta.cache.hit = false`, layer `computed`
  - second request without refresh: `meta.cache.hit = true`, layer `db`

## Notes

- Temporary browser screenshots were generated under `tmp/` for visual QA and are not intended to be committed.
- Existing `/portfolio` remains available; navbar now defaults users to the grey-test `/portfolio-neo` page.
