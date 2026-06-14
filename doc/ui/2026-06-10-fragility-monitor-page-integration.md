# Fragility Monitor Page Integration

## Scope

Integrated the whole-page frontend experience from `COMP5703-26S1-CS49-1-main/frontend` into SafeCapitAI as an analysis page.

This migration intentionally includes only the page-level frontend surface and its direct UI dependencies. Backend modules, tests, standalone COMP docs, and unrelated mock/demo folders were not copied.

## SafeCapitAI Classification

### Page

- `frontend/src/pages/Analysis/FragilityMonitorPage.tsx`
  - Full-page AI Fragility Monitor experience.
  - Registered at `/analysis/fragility-monitor`.
  - Treated as an analysis page, consistent with `TickerAnalyze`, `FuturesAnalyze`, and `MarketShakePage`.

### Components

- `frontend/src/components/fragility-monitor/`
  - `ConfidenceDial.tsx`
  - `FinancialScoringRadar.tsx`
  - `FragilityPulseScore.tsx`
  - `MiniSparkline.tsx`
  - `PeerRiskConstellation.tsx`

### Page-Local UI Primitives

- `frontend/src/components/fragility-monitor/ui/`
  - `badge.tsx`
  - `button.tsx`
  - `card.tsx`
  - `input.tsx`
  - `select.tsx`
  - `slider.tsx`

These were kept under the fragility-monitor component group because SafeCapitAI's shared `components/ui/` set does not currently expose all matching primitives with the same variants.

### Service And Types

- `frontend/src/services/fragilityMonitorApi.ts`
  - COMP-derived API client for `/api/dashboard`, `/api/markets`, `/api/companies`, and `/api/m5/reports/company`.
  - These routes are mounted in SafeCapitAI through the copied `backend/comp5703_app/` package.

- `frontend/src/types/fragilityMonitor.ts`
  - TypeScript contracts used by the migrated page and components.

### Shared Utility

- `frontend/src/lib/fragilityMonitorPeerRiskConstellation.ts`
  - Peer-risk constellation validation helpers.

### Styling

- `frontend/src/index.css`
  - Added only the component animation/style classes required by the migrated fragility-monitor components.
  - Did not copy COMP's global body background to avoid changing unrelated SafeCapitAI pages.

### Static Assets

- `frontend/public/land-110m.json`
  - World land TopoJSON used by the fragility monitor globe.

## Route And Shell Behavior

- Added `/analysis/fragility-monitor` in `frontend/src/App.js`.
- Treated it as a full-bleed page.
- Hidden the floating chatbot and footer on this route to preserve the migrated page's whole-screen layout.
- Added a `Fragility Monitor` item to the existing Intelligence navigation group in `frontend/src/components/Navbar.js`.

## Backend Integration

- `backend/comp5703_app/`
  - Copied from `COMP5703-26S1-CS49-1-main/backend/app`.
  - Mounted into `backend/application/main.py` under `/api`.

- `backend/comp5703_dataCollection/`
  - Copied from `COMP5703-26S1-CS49-1-main/dataCollection`.
  - Kept as the COMP data collection package used by copied backend code.

- `backend/comp5703_tests/`
  - Copied backend tests for reference; not wired into SafeCapitAI startup.

- `frontend/src/comp5703-original/`
  - Original COMP frontend source snapshot for reference.

- `frontend/public/comp5703/`
  - Original COMP static mock and future-improvement pages/assets.

## Dependency Notes

The page requires:

- `d3-geo`
- `topojson-client`
- `world-atlas`

These are listed in `frontend/package.json`.
