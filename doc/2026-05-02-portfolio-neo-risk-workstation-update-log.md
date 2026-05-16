# 2026-05-02 Portfolio Neo Risk Workstation Update Log

## Scope

This document summarizes the current `git diff` for the Portfolio Neo risk workstation workstream. The focus is the `/portfolio-neo` grey-test page, multi-portfolio allocation editing, static portfolio valuation, stress testing, optimization, cache behavior, and adjacent navigation/login/landing-chat changes needed to make the new workstation usable.

The working tree also contains pre-existing file moves and generated build artifacts. Those are listed separately so review can separate intentional Portfolio Neo work from repository housekeeping noise.

## Primary Product Goal

Build `/portfolio-neo` into a professional investment-analysis workstation:

- compact full-width layout;
- portfolio switching and editing from the left analysis rail;
- allocation editor as a left-side drawer;
- rebalanced and static portfolio modes;
- clearer stress-test cards and custom scenario studio;
- optimization module with GMVP, Max Sharpe, and stress-aware Black-Litterman alternatives;
- DB-first/cache-first loading to reduce white screens;
- polished hover/click states, drawer behavior, and loading transitions.

## Major Code Changes

### 1. Portfolio Neo workstation page

Files:

- `frontend/src/pages/PortfolioNeoPage.jsx`
- `frontend/src/index.css`

What changed:

- Added `/portfolio-neo` as the professional workstation layout.
- Reworked the page into a full-width desk:
  - left portfolio structure rail;
  - central tabbed analysis surface;
  - optional right decision drawer;
  - compact hero health deck;
  - position ledger moved into the main desk.
- Added automatic drawer behavior:
  - left and right rails collapse for `Stress & Tail Risk` and `Optimization & Commentary`;
  - rails reopen for the other modules.
- Added local page cache versioning:
  - current local cache key version is `v5`;
  - cache is keyed by username, portfolio id, lookback window, and market date.
- Added portfolio switching state:
  - cached portfolio pages render immediately when available;
  - switching shows transition/loading instead of hard white-screen behavior.
- Removed the old top-right buttons requested by the user:
  - `Stress`;
  - `Optimize`;
  - `Export`.
- Updated the navbar flow so Portfolio routes into `/portfolio-neo`.

Why:

The old page was too sparse and card-heavy for a finance workflow. A real portfolio workstation needs high information density, fast portfolio switching, clear states, and drawers that free space for wide analytical modules like stress and efficient frontier charts.

### 2. Multi-portfolio support

Files:

- `backend/database/scripts/user_preference.py`
- `backend/application/services/portfolio/service.py`
- `backend/presentation/models.py`
- `frontend/src/components/portfolio/PortfolioEditorSheet.jsx`
- `frontend/src/pages/PortfolioNeoPage.jsx`

What changed:

- Added normalized portfolio tables:
  - `auth.user_portfolios`;
  - `auth.user_portfolio_holdings`.
- Added support for up to 5 portfolios per user.
- Added `switch_only` and `delete_only` portfolio operations.
- Added portfolio selector above the left donut.
- Added edit and create buttons next to the selector.
- Removed the old global Allocation button.
- New portfolios open as empty drafts.
- Empty new portfolio drafts are discarded when the user closes the drawer without adding assets.
- Delete now removes stale IDs from the list and restores a valid active portfolio.

Why:

A single default portfolio is not enough for realistic analysis. Users need separate books, test allocations, and static buy-and-hold snapshots without corrupting the default allocation. Empty new drafts should not silently create invalid portfolios.

### 3. Allocation editor drawer

Files:

- `frontend/src/components/portfolio/PortfolioEditorSheet.jsx`
- `frontend/src/index.css`

What changed:

- Allocation editor opens from the left.
- Drawer width was expanded to a professional editing width.
- Save button moved into a sticky, high-visibility header.
- Clicking outside an edited existing portfolio auto-saves.
- Cancel avoids auto-save.
- Search behavior now follows the dashboard watchlist search pattern but uses click-to-open instead of hover-to-open.
- New assets are added at zero until the user assigns weight, dollar amount, or quantity.
- Watchlist sync remains connected when adding assets from the editor.

Why:

Allocation editing is a frequent workflow. The drawer needs enough room for long asset names and controls, while still feeling like a fast desk tool. Click-to-open search prevents accidental hover popups inside a dense finance UI.

### 4. Static portfolio valuation

Files:

- `backend/application/services/portfolio/service.py`
- `backend/database/scripts/user_preference.py`
- `backend/presentation/models.py`
- `frontend/src/components/portfolio/PortfolioEditorSheet.jsx`
- `frontend/src/pages/PortfolioNeoPage.jsx`

What changed:

- Static mode now stores explicit user input:
  - `amount_usd` for dollar notional mode;
  - `units` for quantity mode;
  - `static_input_mode` for the editor/display basis.
- Database holdings now persist:
  - `amount_usd`;
  - `units`;
  - `static_input_mode`.
- Backend preserves amount/units across normalization.
- Fixed bug where the second normalization pass dropped `amount_usd`, causing static portfolios to fall back to `$100k`.
- Static dollar mode:
  - uses user-entered dollars;
  - calculates fixed units from anchor price;
  - values historical and current portfolio with those units.
- Static quantity mode:
  - stores user-entered units directly;
  - derives base invested from units times anchor price.
- Snapshot now shows:
  - current market value;
  - base invested;
  - base date;
  - P/L.
- Performance chart uses `portfolio_value` for static mode, while still keeping an indexed NAV internally for return, drawdown, and risk metrics.

Why:

Static mode is not a renamed NAV. It represents a fixed-unit book. If a user enters `$170k`, the system must keep `$170k` as base invested. If a user enters 10 shares or 2 coins, the system must preserve those units. Market value then drifts with prices.

### 5. Stress & Tail Risk redesign

Files:

- `backend/application/services/portfolio/analytics.py`
- `backend/application/services/portfolio/service.py`
- `frontend/src/pages/PortfolioNeoPage.jsx`
- `frontend/src/index.css`

What changed:

- Expanded system stress scenarios into grouped event templates:
  - War & Geopolitics;
  - Financial Crisis;
  - Liquidity Crisis.
- Added historical/proxy scenario cards:
  - Russia-Ukraine Invasion;
  - Gulf War Oil Shock;
  - Middle East Escalation;
  - 2008 Global Financial Crisis;
  - COVID Liquidity Crash;
  - Crypto Credit Unwind.
- Added per-scenario market context:
  - broad stocks;
  - technology stocks;
  - commodities;
  - crypto.
- Each market-context row now includes expected return and volatility shift.
- Custom Scenario Studio moved into a modal.
- Custom scenarios can copy params from system scenarios.
- Removed low-value panels:
  - Saved Scenario Library;
  - Live Preview.
- Stress snapshot was compacted.

Why:

The earlier stress cards described events but did not make the portfolio impact immediately legible. Grouped historical/proxy scenarios make the mental model clearer: event background, cross-asset channels, portfolio hit, top damage, top protection.

### 6. Optimization & Commentary redesign

Files:

- `backend/application/services/portfolio/analytics.py`
- `backend/application/services/portfolio/service.py`
- `frontend/src/pages/PortfolioNeoPage.jsx`
- `frontend/src/index.css`

What changed:

- Added optimization modes:
  - GMVP;
  - Max Sharpe;
  - Black-Litterman.
- Added Black-Litterman objective choice:
  - Min Risk;
  - Max Sharpe.
- Added stress scenario connection:
  - stress scenario asset shocks become Black-Litterman absolute views.
- Efficient frontier now shows:
  - historical frontier;
  - selected/posterior frontier;
  - current allocation point;
  - optimized allocation point.
- Added holding delta list:
  - current weight;
  - optimized weight;
  - weight delta;
  - dollar trade delta for static/current-market-value portfolios.
- Static optimization basis is explicit:
  - current drifted market-value weights are the starting allocation;
  - optimized output is a target rebalance allocation.

Why:

Optimization must be transparent. Users should see the target function, constraints, before/after risk-return points, and exactly what holdings change. Stress-aware optimization is not a separate black box; it is a posterior expected-return adjustment from stress views.

### 7. Caching and loading

Files:

- `backend/application/services/portfolio/service.py`
- `frontend/src/pages/PortfolioNeoPage.jsx`

What changed:

- Backend DB cache key now includes:
  - schema version `5`;
  - token hash;
  - lookback days;
  - market cache date;
  - portfolio id;
  - reference method;
  - static date;
  - holdings weights;
  - holdings amounts;
  - holdings units;
  - static input mode;
  - custom stress scenarios.
- Frontend cache version now `v5`.
- Portfolio switching can render cached data immediately.
- Refresh still forces recompute.

Why:

Portfolio analytics are expensive because they fetch/align market histories and compute risk/optimization payloads. But stale static/rebalanced cache mixing is dangerous. Versioned, portfolio-aware cache keys keep loading fast while preventing incorrect data reuse.

### 8. Landing chat and navigation

Files:

- `frontend/src/pages/LandingChatSmart.js`
- `frontend/src/components/landing/landingChatRouting.js`
- `frontend/src/components/Navbar.js`
- `frontend/src/App.js`
- `frontend/src/components/ProtectedRoute.js`
- `frontend/src/pages/Login.js`

What changed:

- Reworked `landing-chat-smart` visual style and copy density.
- Added portfolio-aware conversation routing so the assistant can guide users toward Portfolio Lab when the conversation naturally moves into allocation/risk analysis.
- Navbar portfolio entry now points to `/portfolio-neo`.
- Login/protected route polish was adjusted to support the updated flow.

Why:

The chat landing page should not feel disconnected from the portfolio workstation. It now acts as an entry point into risk analysis when user intent becomes portfolio-related.

## Database Changes

Tables added or extended:

- `auth.user_portfolios`
  - stores one row per portfolio;
  - includes active flag, reference method, static anchor date.
- `auth.user_portfolio_holdings`
  - stores holding rows;
  - includes `amount_usd`;
  - now includes `units`;
  - now includes `static_input_mode`.

Migration behavior:

- Legacy dashboard JSON portfolio data is still read.
- When normalized portfolio tables are empty, legacy data can be migrated into normalized rows.
- Dashboard preference snapshot is kept in sync for compatibility.

## Verification Completed

Commands and checks performed during the implementation:

- Python compile checks:
  - `python -m compileall backend\application\services\portfolio backend\database\scripts backend\presentation`
- Frontend production build:
  - `docker compose build frontend`
- Docker refresh without force recreate:
  - `docker compose up -d --no-deps frontend`
  - `docker cp ... service.py ...`
  - `docker cp ... models.py ...`
  - `docker cp ... user_preference.py ...`
  - `docker compose restart backend`
- Static amount-mode API test:
  - created temporary static portfolio with `$170,000` total input;
  - verified `Base Invested = 170000`;
  - verified NVDA units were derived from anchor price.
- Static quantity-mode API test:
  - created temporary static portfolio with `NVDA = 10 units`;
  - verified NVDA units remained exactly `10`;
  - verified base invested was priced from units times anchor close.
- Browser test:
  - opened `/portfolio-neo`;
  - opened create portfolio drawer;
  - verified new draft starts empty;
  - switched to Static Dollar;
  - verified no automatic `$100k` notional;
  - switched to Quantity;
  - verified quantity controls render;
  - verified no horizontal overflow and no console errors.

Temporary test portfolios were deleted and the active portfolio was restored to `Default Portfolio`.

## Known Review Notes

The working tree currently also shows:

- generated `frontend/dist` updates and deleted old build assets;
- moved docs from `doc/task` into `doc`;
- deleted old `source/government`, `source/social media`, `test`, and `tmp` files;
- untracked `output/`.

Those changes are visible in `git diff --stat`, but they are not the core Portfolio Neo logic described above. Reviewers should decide separately whether to stage generated artifacts and repository cleanup.

