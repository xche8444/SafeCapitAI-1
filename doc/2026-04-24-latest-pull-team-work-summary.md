# Latest Pull Team Work Summary

Date: 2026-04-24

Branch checked: `main`

Latest HEAD: `a6d0257 feat: navbar responsive layout, move Guide/Pricing to dropdown`

This document summarizes what changed after pulling the latest team code, where the work landed, and what was refreshed in Docker.

## Executive Summary

The latest pulled code contains four major workstreams:

1. Message Intelligence was extended beyond news into government and social modules, including separate task queues, scoring/calibration flow extensions, source integration, and frontend UI updates.
2. A new Portfolio Risk Intelligence page was added, with allocation-based analytics, stress scenarios, GMVP-style optimization, holdings editing, and tests.
3. Navigation and route highlighting were updated so Portfolio, Message Intelligence, Market Shake, Guide, Pricing, and account actions behave more cleanly across desktop/mobile layouts.
4. Login/signup OTP behavior and portfolio preference persistence were adjusted, with backend model/route updates and frontend handling changes.

The working tree was clean before the documentation change. Docker has been refreshed without using `--force-recreate`.

## Recent Commit Map

| Commit | Author | Date | Main purpose |
|---|---|---:|---|
| `a6d0257` | Yifei Xu | 2026-04-23 | Responsive navbar layout, moving Guide/Pricing into dropdown menus |
| `9356317` | Zhang Ning | 2026-04-23 | Portfolio editor category filter buttons changed to click-only toggle behavior |
| `35b9289` | JackDengchengjie | 2026-04-23 | Added Chengjie Deng week 7/8 contribution work log |
| `8c62853` | JackDengchengjie | 2026-04-23 | Added stress/tail-risk improvements on Portfolio analytics and UI |
| `6a02a57`, `87b653e`, `28e119b` | JackDengchengjie | 2026-04-22 | Navbar route-match highlighting improvements, including Portfolio curve route handling |
| `7fe3f0e`, `22285f8` | JackDengchengjie | 2026-04-22 | Portfolio allocation editing flow and tests |
| `d170c59` | JackDengchengjie | 2026-04-22 | Login/signup account creation behavior adjustments |
| `508ce43` | zqiu6882 | 2026-04-21 | Initial Portfolio page, backend portfolio service, analytics, scenarios, optimizer, route integration, and tests |
| `56c60fd` | zqiu6882 | 2026-04-18 | Combined government/social source data into Message Intelligence architecture |
| `4992f2d` | zqiu6882 | 2026-04-06 | Smart copilot routing and development log |
| `f74a8e5` | zqiu6882 | 2026-04-06 | MarketAux multi-key news supplement and message/news source updates |
| `d6a9dfe` | zqiu6882 | 2026-04-05 | Admin observability panel, price queue/cache support, social update merge |
| `72573ae` | Hy | 2026-04-05 | Reddit-backed social feed, fallback JSON, and text cleaning |

## Message Intelligence Changes

The Message Intelligence work now treats `news`, `government`, and `social` as separate modules instead of forcing all signals through the original news path.

Important backend files:

| File | What changed |
|---|---|
| `backend/application/services/messages/module_intelligence.py` | New module-aware logic for `news`, `government`, and `social`; government source selection; social query profiles; social clustering; social word-cloud metadata; government lens/metric relevance; module-specific insight aggregation |
| `backend/application/services/messages/service.py` | Expanded service orchestration for module-specific refresh, enrichment, price response, calibration, backtest/history behavior, and page payloads |
| `backend/application/services/messages/cache.py` | Cache/schema support expanded for message impact data |
| `backend/application/services/messages/calibration.py` | Calibration logic extended so non-news modules can use the same general impact/history pattern |
| `backend/application/main.py` | Added module-specific endpoints and queues for government/social refresh, page, summary, refresh-status, enrichment, price response, and calibration |
| `frontend/src/pages/Analysis/MessageIntelligencePage.jsx` | UI updated to present news/government/social/all module results and richer module insights |
| `frontend/src/components/messages/MessageFeed.jsx` | Feed rendering updated for richer multi-module source payloads |
| `frontend/src/services/messageIntelligenceService.js` | Service calls extended for module-specific Message Intelligence APIs |

The queue architecture was split by module and phase. This is important because it avoids one noisy or slow module blocking the others.

Current backend queue families from `backend/application/main.py`:

| Queue family | Purpose |
|---|---|
| `message_news_refresh_queue` | News refresh |
| `message_government_refresh_queue` | Government refresh |
| `message_social_refresh_queue` | Social refresh |
| `message_impact_queue` | News FinBERT/impact enrichment |
| `message_government_impact_queue` | Government impact enrichment |
| `message_social_impact_queue` | Social impact enrichment |
| `message_price_response_queue` | News price response processing |
| `message_government_price_response_queue` | Government price response processing |
| `message_social_price_response_queue` | Social price response processing |
| `message_calibration_queue` | News calibration refresh |
| `message_government_calibration_queue` | Government calibration refresh |
| `message_social_calibration_queue` | Social calibration refresh |

New or expanded Message Intelligence endpoints include:

| Endpoint | Purpose |
|---|---|
| `GET /api/messages/government/summary` | Government module summary for an asset/topic |
| `GET /api/messages/government/page` | Government module page payload |
| `POST /api/messages/government/refresh` | Government refresh, with async mode support |
| `GET /api/messages/government/refresh-status` | Government refresh status |
| `GET /api/messages/social/summary` | Social module summary for an asset/topic |
| `GET /api/messages/social/feed` | Social feed payload |
| `GET /api/messages/social/page` | Social module page payload |
| `POST /api/messages/social/refresh` | Social refresh, with async mode support |
| `GET /api/messages/social/refresh-status` | Social refresh status |

The `source/` folder now contains the team-provided source implementations:

| Source path | Purpose |
|---|---|
| `source/government/government_news_pipeline.py` | Government news pipeline prototype |
| `source/government/government_sources.py` | Government source definitions |
| `source/government/clean.py` | Government cleaning utilities |
| `source/social media/reddit_ingest.py` | Reddit ingestion prototype |
| `source/social media/youTubeScrapper.py` | YouTube scraping prototype |
| `source/social media/googleTrendsIngest.py` | Google Trends ingestion prototype |

The active application does not directly import these `source/` files. Instead, the latest integrated logic appears in the normal backend service layer, especially `module_intelligence.py`, which is the safer project-aligned location.

## Portfolio Risk Intelligence Changes

The Portfolio work is now a real Safeguard-style risk/scenario intelligence page rather than a generic portfolio tracker.

Important backend files:

| File | What changed |
|---|---|
| `backend/application/services/portfolio/analytics.py` | Core allocation-based analytics: price/return frames, reference portfolio NAV, drawdown, volatility, Sharpe, VaR/ES, covariance risk contribution, health score, risk badges, scenario impacts, custom scenario factor handling, GMVP, efficient frontier |
| `backend/application/services/portfolio/service.py` | User portfolio orchestration, default portfolio construction, market data loading, page payload building, custom stress scenario CRUD/preview integration |
| `backend/application/services/portfolio/optimizer.py` | Portfolio optimization helper logic and constraints |
| `backend/application/services/portfolio/scenarios.py` | Scenario support layer |
| `backend/presentation/routes.py` | User portfolio endpoints and custom stress scenario endpoints |
| `backend/presentation/models.py` | Portfolio request/response models and custom stress scenario models |
| `backend/database/scripts/user_preference.py` | User preference storage expanded to include portfolio definitions/scenarios |

New or expanded Portfolio endpoints include:

| Endpoint | Purpose |
|---|---|
| `GET /users/{username}/portfolio` | Load saved portfolio definition |
| `PUT /users/{username}/portfolio` | Save/update portfolio definition |
| `GET /users/{username}/portfolio/page` | Build the full Portfolio page payload |
| `GET /users/{username}/portfolio/stress/custom-scenarios` | Load custom stress scenarios |
| `POST /users/{username}/portfolio/stress/custom-scenarios/preview` | Preview custom scenario impact |
| `PUT /users/{username}/portfolio/stress/custom-scenarios` | Save/update custom scenario |
| `DELETE /users/{username}/portfolio/stress/custom-scenarios` | Delete custom scenario |

Important frontend files:

| File | What changed |
|---|---|
| `frontend/src/pages/PortfolioPage.jsx` | Main Portfolio Risk Intelligence UI |
| `frontend/src/components/portfolio/PortfolioEditorSheet.jsx` | Portfolio allocation editor |
| `frontend/src/components/portfolio/PortfolioHoldingsTable.jsx` | Holdings/risk table |
| `frontend/src/components/portfolio/PortfolioCorrelationMatrix.jsx` | Correlation matrix display |
| `frontend/src/components/portfolio/PortfolioPageSkeleton.jsx` | Loading state |
| `frontend/src/services/portfolioService.js` | Frontend API wrapper for portfolio page, definition, and custom scenarios |
| `frontend/src/App.js` | `/portfolio` route added |
| `frontend/src/components/Navbar.js` | Portfolio navigation added/highlighted |

The Portfolio analytics are allocation-based and daily-data-based. The implementation is aligned with the limitation that there is no transaction ledger, no trade history, and no realized cashflow history.

Valid analytics implemented or prepared:

| Analytics area | Current basis |
|---|---|
| Reference portfolio curve | Current allocation applied to daily price history |
| Drawdown | Reference NAV series |
| Volatility and Sharpe | Daily return series |
| VaR and Expected Shortfall | Historical simulation over daily reference returns |
| Risk contribution | Current weights and covariance matrix |
| Correlation matrix | Aligned daily asset returns |
| Risk badges | Allocation, volatility, risk contribution, and correlation proxies |
| Scenario impacts | Deterministic shock maps by asset class and specific symbol/category rules |
| GMVP and efficient frontier | Long-only covariance-based optimization |

The implementation intentionally avoids claiming true realized P&L or trade-based attribution because those are not supported by the available data.

## Stress/Tail Risk Improvements

The stress/tail-risk commit expanded `portfolio/analytics.py`, `portfolio/service.py`, route models, frontend Portfolio page, and tests.

Notable additions include:

| Area | Details |
|---|---|
| Required scenarios | Market Shake, Rate Surprise, Crypto Liquidity Shock |
| Killer outputs | Worst scenario, best protection scenario, most sensitive factor |
| Custom scenarios | User-defined scenario factors and preview/save/delete endpoints |
| Factor attribution | Scenario output includes factor-level impact attribution |
| Tail risk | Historical VaR and Expected Shortfall support |
| Caveats | Scenario caveats are attached to outputs so deterministic shock assumptions are visible |

## Navigation And UI Changes

The navbar has been heavily revised.

Important changes:

| Area | Details |
|---|---|
| Responsive layout | Desktop and mobile paths now share cleaner active route logic |
| Dropdown cleanup | Guide and Pricing were moved into dropdown menus to reduce top-nav crowding |
| Route active state | Portfolio, Market Shake, Message Intelligence, Admin, Login/Signup, Guide, and Pricing have improved route matching |
| Portfolio access | Portfolio is now exposed from the main navigation |
| Account menu | Account actions are grouped more clearly |

The frontend route table now includes `/portfolio` and keeps Message Intelligence routes under `/analysis/messages`.

## Account And Preferences Changes

Login/signup and preference-related work touched:

| File | Details |
|---|---|
| `frontend/src/pages/Login.js` | Login flow adjusted |
| `frontend/src/pages/Signup.js` | Signup/account creation flow adjusted |
| `backend/database/scripts/user_preference.py` | Preference payload expanded for portfolio storage |
| `backend/presentation/models.py` | Models expanded for portfolio/custom stress scenario payloads |
| `backend/presentation/routes.py` | User portfolio endpoints added |

## Admin And Observability Changes

Earlier pulled commits added observability tooling:

| File | Details |
|---|---|
| `frontend/src/components/admin/AdminObservabilityPanel.jsx` | Admin panel for backend/log/queue visibility |
| `frontend/src/pages/AdminPanel.jsx` | Admin page integration |
| `backend/presentation/routes.py` | Admin/status/log endpoints expanded |
| `backend/application/helper/logging.py` | Logging helper adjustments |
| `backend/application/cache/price_cache.py` | Price cache support |
| `backend/application/cache/price_queue.py` | Price refresh queue support |

The admin endpoint also reports message queue stats and recent pipeline snapshots.

## Tests Added Or Updated

Backend tests added/updated:

| Test file | Coverage focus |
|---|---|
| `backend/test_portfolio_analytics.py` | Portfolio analytics math and edge handling |
| `backend/test_portfolio_service.py` | Portfolio service assembly and persistence behavior |
| `backend/test_message_intelligence.py` | Message Intelligence module behavior |
| `backend/test_market_data_provider.py` | Market data provider behavior |

Frontend tests added/updated:

| Test file | Coverage focus |
|---|---|
| `frontend/src/pages/__tests__/PortfolioPage.test.jsx` | Portfolio page render and UI behavior |
| `frontend/src/components/portfolio/PortfolioEditorSheet.test.jsx` | Portfolio editor behavior, including category filter click toggle |

## Documentation Added By Team

New or important existing docs:

| Doc | Purpose |
|---|---|
| `doc/2026-04-21-portfolio-risk-intelligence-v1.md` | Portfolio page implementation notes, assumptions, and future path |
| `doc/2026-04-18-message-intelligence-government-social-integration.md` | Government/social Message Intelligence integration notes |
| `doc/Chengjie Deng work log/contribution_week7+8.md` | Chengjie Deng week 7/8 contribution log |
| `doc/2026-04-06-smart-copilot-dev-log.md` | Smart copilot routing notes |
| `doc/2026-04-05-marketaux-multi-key-news-supplement.md` | MarketAux news supplementation notes |
| `doc/2026-04-04-async-fetch-cache-queue-scoring.md` | Async fetch/cache/queue/scoring notes |

## Docker Refresh

The project was already running in Docker before this review.

Commands used:

```powershell
docker compose up -d --build
docker compose build backend
docker compose up -d backend
docker compose up -d frontend
docker compose ps
```

Notes:

| Item | Result |
|---|---|
| `--force-recreate` | Not used |
| First full build | Timed out after about 10 minutes in the tool window, but the frontend image was rebuilt |
| Backend build | Re-run as `docker compose build backend`; completed successfully |
| Backend restart | `docker compose up -d backend`; backend recreated on the new image |
| Frontend restart | `docker compose up -d frontend`; frontend recreated on the new image |
| Database/Redis | Healthy after compose dependency restart |
| Data image | Also shows as recently rebuilt due the first broad build attempt |

Final Docker state:

| Service | Status |
|---|---|
| `protfolio2-frontend-1` | Healthy, exposed on `127.0.0.1:3000` |
| `protfolio2-backend-1` | Healthy, exposed on `127.0.0.1:8000` |
| `protfolio2-db-1` | Healthy, exposed on host port `5433` |
| `protfolio2-redis-1` | Healthy, exposed on host port `6379` |
| `protfolio2-data-1` | Running |

HTTP smoke checks:

| URL | Result |
|---|---|
| `http://127.0.0.1:3000/` | `200` |
| `http://127.0.0.1:8000/` | `200`, response includes `Stock Correlation API` |

## Important Caveats

1. The backend Docker image is very large, around `10.9GB`, and rebuilds are slow because it installs large ML/scientific dependencies including Torch, Transformers, XGBoost, Prophet, and CUDA-related packages.
2. The PowerShell profile on this machine still emits an execution-policy warning if shell commands are run with login profile loading. Commands were therefore run with profile loading disabled where possible.
3. `rg.exe` was blocked by Windows with `Access is denied`, so repository scanning used PowerShell-native file search instead.
4. Full automated test suites were not run in this pass because the user request was to inspect the pulled work, refresh Docker, and write the summary document. Docker health and HTTP smoke checks did pass.

## Suggested Next Checks

1. Run backend targeted tests for the new high-risk areas:

```powershell
docker compose exec backend pytest test_portfolio_analytics.py test_portfolio_service.py test_message_intelligence.py
```

2. Run frontend targeted tests:

```powershell
docker compose exec frontend npm test -- PortfolioPage PortfolioEditorSheet
```

3. Browser-check these user-facing pages after login:

| Page | What to verify |
|---|---|
| `/portfolio` | Portfolio health, holdings editor, stress scenarios, custom scenario behavior |
| `/analysis/messages` | News/government/social/all tabs, refresh behavior, calibration/backtest display |
| `/analysis/messages/pipeline` | Queue and pipeline status |
| `/admin` | Observability panel if the account has admin access |

