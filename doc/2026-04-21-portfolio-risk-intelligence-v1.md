# Portfolio Risk & Scenario Intelligence v1

## Summary

This implementation adds a new top-level `Portfolio` page to Safeguard.

The page is intentionally **not** a generic portfolio tracker. It is a **Portfolio Risk & Scenario Intelligence** screen built around:

- portfolio health
- fragility and concentration
- daily-data reference performance
- stress scenarios
- downside drivers and protection drivers
- practical optimization paths

The design is mathematically honest about current platform limits:

- market data is daily only
- there is no transaction ledger
- there is no holdings history
- there is no realized cashflow history

Because of that, the page uses an **allocation-based reference portfolio** built from the user’s current allocation snapshot and daily price history.

## Product Shape

The final page follows the requested product direction:

- sticky top header with actions and caveat chips
- left rail for structure and holdings
- right workspace for analytics
- sections for:
  - Overview
  - Performance & Drivers
  - Risk Structure
  - Stress & Tail Risk
  - Optimization & Commentary

Core outputs included:

- `Asset Risk Badge`: `LOW / MEDIUM / HIGH`
- `Portfolio Health`: `HEALTHY / STRESSED / FRAGILE`
- required scenarios:
  - `Market Shake`
  - `Rate Surprise`
  - `Crypto Liquidity Shock`
- killer outputs:
  - `Worst Scenario`
  - `Best Protection Scenario`
  - `Most Sensitive Factor`
- short AI commentary
- bottom summary:
  - `What reduces your losses?`

## What Was Reused

### Frontend

The new page reuses existing Safeguard frontend patterns rather than inventing a parallel stack:

- route shell in `frontend/src/App.js`
- protected navigation pattern from `Dashboard` and `Message Intelligence`
- existing UI primitives:
  - `tabs`
  - `table`
  - `sheet`
- existing design language from:
  - `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
  - `frontend/src/pages/Analysis/MarketShakePage.jsx`

### Backend

The new backend uses existing infrastructure where sensible:

- authenticated user route patterns in `backend/presentation/routes.py`
- existing market data adapter:
  - `backend/application/services/market_data_provider.py`
- existing watchlist asset source:
  - `database.scripts.user_preference.get_user_preference_assets`
- existing message intelligence tables for nearby context and event indicators:
  - `analytics.message_news_articles`
  - `analytics.message_asset_scores`

## New Files

### Backend

- `backend/application/services/portfolio/analytics.py`
- `backend/application/services/portfolio/service.py`
- `backend/application/services/portfolio/__init__.py`
- `backend/test_portfolio_analytics.py`

### Frontend

- `frontend/src/pages/PortfolioPage.jsx`
- `frontend/src/services/portfolioService.js`
- `frontend/src/components/portfolio/PortfolioPageSkeleton.jsx`
- `frontend/src/components/portfolio/PortfolioEditorSheet.jsx`
- `frontend/src/components/portfolio/PortfolioHoldingsTable.jsx`
- `frontend/src/components/portfolio/PortfolioCorrelationMatrix.jsx`
- `frontend/src/pages/__tests__/PortfolioPage.test.jsx`

### Documentation

- `doc/2026-04-21-portfolio-risk-intelligence-v1.md`

## Modified Files

### Backend

- `backend/database/scripts/user_preference.py`
- `backend/presentation/models.py`
- `backend/presentation/routes.py`

### Frontend

- `frontend/src/App.js`
- `frontend/src/components/Navbar.js`
- `frontend/src/setupTests.js`
- `frontend/vite.config.js`
- `frontend/package.json`
- `frontend/package-lock.json`

## Data Contract

Three new authenticated endpoints were added:

- `GET /v1/users/{username}/portfolio`
- `PUT /v1/users/{username}/portfolio`
- `GET /v1/users/{username}/portfolio/page`

### `GET /portfolio`

Returns:

- saved portfolio definition if it exists
- otherwise an equal-weight fallback built from the user’s watchlist
- available editable assets
- warnings and fallback metadata

### `PUT /portfolio`

Saves:

- portfolio name
- base currency
- reference method
- holdings list with weights

### `GET /portfolio/page`

Returns the full page payload:

- portfolio definition
- metadata and caveats
- overview and KPI cards
- left rail asset-class breakdown
- holdings table data
- performance curve
- move-day driver context
- correlation matrix
- risk contribution
- concentration data
- stress scenarios
- VaR / expected shortfall
- GMVP / efficient frontier data
- AI commentary
- loss-reducer summary

## Storage Strategy

There was no dedicated portfolio table in the current schema, and the existing repo also did not reliably guarantee `auth.user_dashboard_preferences` existed in the live database.

To keep v1 thin and production-usable:

- portfolio definition is stored inside `auth.user_dashboard_preferences.preferences`
- the code now self-heals by creating `auth.user_dashboard_preferences` if missing

This keeps the implementation small while avoiding a broken “Edit Allocation” flow.

Stored fields:

- `portfolio_name`
- `portfolio_base_currency`
- `portfolio_reference_method`
- `portfolio_holdings`
- `portfolio_updated_at`

## Reference Portfolio Method

The implemented performance method is:

- **fixed-weight daily-rebalanced reference portfolio**

This was chosen because it is:

- simple
- stable
- explainable
- honest without holdings history

The UI labels this clearly as:

- allocation-based
- reference portfolio
- no trade history

## Price Alignment Convention

Implemented conventions:

- valuation uses the latest valid daily close up to the portfolio as-of date
- daily series across mixed calendars are aligned using forward-filled closes
- stale or insufficient assets are flagged
- assets with too little history are excluded from analytics and surfaced through warnings

This is explicitly described in backend metadata and UI caveat copy.

## Portfolio Analytics Implemented

### Valid Now

Implemented as real portfolio-risk outputs:

- current allocation normalization
- asset-class breakdown
- daily-return reference portfolio
- annualized volatility
- Sharpe
- drawdown and max drawdown
- covariance-based risk decomposition
- correlation matrix
- concentration index
- diversification score
- historical simulation VaR
- historical simulation expected shortfall
- deterministic scenario impact on current allocation
- long-only GMVP
- efficient frontier approximation from daily covariance and realized mean returns

### Valid as Approximation

Implemented and clearly labeled as approximate:

- reference performance curve
- move-day contributors
- driver analysis for big days
- nearby news/message context on major move dates

### Intentionally Not Implemented as “Realized”

The page explicitly does **not** claim:

- realized P&L
- tax lots
- average cost
- trade-based attribution
- time-weighted return from actual flows
- flow-aware portfolio history
- intraday causality claims

## Health Score Design

Portfolio health is based on transparent proxies, not opaque model magic.

Inputs include:

- concentration risk
- correlation clustering
- realized daily volatility regime
- expected shortfall
- defensive share credit

Output:

- score from `0-100`
- label:
  - `HEALTHY`
  - `STRESSED`
  - `FRAGILE`
- top reasons

## Holdings Table Design

The table is intentionally closer to a risk position table than a watchlist.

Columns included:

- asset
- class
- allocation
- risk badge
- 1M return
- volatility
- risk group
- message/event indicator
- notes

Expandable row content includes:

- why the asset has its risk badge
- top correlation peers
- nearby message context

## Stress Scenarios

Implemented scenarios:

- `Market Shake`
- `Rate Surprise`
- `Crypto Liquidity Shock`

Design principles:

- deterministic
- explainable
- class-mapped first
- small transparent overrides for special cases

Included outputs per scenario:

- estimated portfolio impact
- top damage driver
- top protection driver
- confidence label
- caveat text

Also included:

- `Worst Scenario`
- `Best Protection Scenario`
- `Most Sensitive Factor`

## Optimization

Implemented phase-1 optimization:

- long-only GMVP
- efficient frontier points
- before/after comparison

Constraint design:

- no shorting
- preserved cash sleeve
- max single risky asset weight cap

This keeps optimization practical and interpretable.

Black-Litterman was intentionally **not** added because the repo does not yet provide a robust enough prior/view pipeline for a defensible production result.

## Commentary

The commentary is generated only from computed outputs already in the payload.

It is intentionally:

- restrained
- analytical
- non-promotional
- not buy/sell advice

## Tests Added

### Backend

`backend/test_portfolio_analytics.py` covers:

- allocation normalization
- reference portfolio construction
- drawdown
- covariance and risk contributions
- VaR / ES
- scenario outputs
- GMVP constraint behavior
- efficient frontier generation
- all-cash behavior
- single-asset correlation stability

### Frontend

`frontend/src/pages/__tests__/PortfolioPage.test.jsx` covers:

- page renders with realistic fixture data
- loading skeleton appears
- partial-data warning banner appears
- honesty labels are present:
  - allocation-based analytics
  - daily data
  - reference portfolio
  - no trade history
- stress section renders
- optimization section renders

## Validation Performed

### Static / Unit

- backend Python compile check passed
- backend portfolio analytics tests passed:
  - `9 passed`
- frontend Vitest page tests passed:
  - `3 passed`

### Frontend Test Runtime Note

Vitest required `jsdom`, so `jsdom` was added to frontend dev dependencies and lockfile was updated.

### Docker Build / Runtime

Performed:

- `docker compose up -d --build backend frontend`

Validated:

- `http://127.0.0.1:3000/` returns `200`
- `http://127.0.0.1:3000/portfolio` returns `200`
- `http://127.0.0.1:8000/` returns `200`
- `http://127.0.0.1:8000/v1/health` returns `200`
- `docker compose ps` shows `backend`, `frontend`, `db`, `redis` healthy/up

### Real Authenticated API Validation

Validated the full chain against a real user session:

- login
- `GET /portfolio`
- `PUT /portfolio`
- `GET /portfolio/page`

Confirmed payloads included:

- health output
- required scenarios
- killer outputs
- holdings
- optimization
- commentary
- loss reducers

## Important Assumptions

- current allocation can be represented as a point-in-time portfolio definition
- if no saved definition exists, watchlist can act as an equal-weight fallback reference basket
- mixed-market daily alignment uses forward-filled closes between trading dates
- cash is treated as zero-return / zero-volatility in the reference model
- futures handling is currently centered on the repo’s supported data sources, especially gold

## Known Limitations

- performance is still reference-only because trade history does not exist
- attribution is approximate, not realized
- efficient frontier uses realized daily means/covariance and should be read as a structural guide, not a forecast
- correlation heatmap and chart tests in jsdom emit harmless width warnings from chart containers
- the page currently supports one saved portfolio definition per user, not multi-portfolio management

## Future Upgrade Path

Once transaction history or richer holdings snapshots exist, this page can be upgraded cleanly:

1. replace reference NAV with realized portfolio history
2. replace approximate contributors with true attribution
3. add flow-aware time-weighted return
4. add benchmark-relative attribution
5. add multi-portfolio support
6. add richer optimization inputs
7. optionally add Black-Litterman once view/prior construction is genuinely robust

## Final Positioning

This v1 intentionally optimizes for:

- product honesty
- explainability
- serious risk UX
- reuse of existing Safeguard architecture
- extensibility once richer data arrives

It should feel like a real Safeguard feature, not a fake tracker layered on top of incomplete data.
