# M6 Delivery Design

## Owner

- Module: M6
- Owner: Chang Lu

## Scope

This document describes the design of the M6 Delivery module.

It focuses on:

- frontend architecture assumptions
- API routing design
- caching strategy
- delivery data flow

It does not redefine the internal logic of upstream modules such as data collection, risk scoring, or report generation.

## Design Goal

M6 Delivery is responsible for serving frontend-ready dashboard data through stable REST endpoints.

The module is intended to:

- isolate the frontend from raw database structures
- expose a stable contract for dashboard rendering
- keep read paths lightweight and cacheable
- support iterative frontend refinement without changing database ownership

## High-Level Architecture

The current delivery path is:

```txt
frontend -> FastAPI routes -> dashboard_service -> cache -> db_repository -> live database
```

This means:

- the frontend reads through API routes only
- service functions define delivery-level read behaviour
- cache reduces repeated list/detail reads
- repository logic translates backend storage structures into frontend-facing payloads

## Frontend Architecture Assumptions

The frontend is structured as a single-page dashboard with several data-dependent sections:

- global market view
- KPI summary
- company list stream
- company detail panel
- AI insight section
- historical trend section
- balance-sheet analysis section

The delivery module therefore groups routes around dashboard consumption rather than around raw tables.

This is why the current API provides:

- overview-style aggregate routes
- filtered company list routes
- detail and insight routes
- chart-oriented history and scoring routes

## API Routing Design

The routing design follows a frontend-oriented structure:

- `/api/markets*` for market navigation
- `/api/dashboard*` for first-load and KPI aggregation
- `/api/companies*` for company list, detail, insight, history, and chart data
- `/api/filters` and `/api/languages` for UI support metadata

This routing choice keeps frontend integration simple:

- first-load routes provide broad dashboard hydration
- detail routes provide focused secondary reads
- list routes support filtering, sorting, and pagination

The routing design also keeps the route contract more stable than the underlying database layout.

## Caching Strategy

M6 currently uses an in-memory TTL cache in:

```txt
backend/app/cache.py
```

The cache design is intentionally simple:

- `SHORT_TTL = 300`
- `MEDIUM_TTL = 900`

Typical use:

- fast-changing list and dashboard routes use short TTL
- detail, market summary, and history routes use medium TTL

This design gives three practical benefits:

- lower repeat read cost
- simpler service logic through `get_or_set`
- minimal coupling to external cache infrastructure during MVP delivery

Current limitation:

- the cache is process-local
- it is not yet a distributed cache layer

The current M6 validation scope also includes dedicated unit tests for the in-memory TTL cache layer, covering hit, miss, expiry, reload-after-expiry, and clear behaviour.

The current validation scope also includes manual frontend rendering checks against the live delivery flow, covering company stream rendering, market switching, detail-panel updates, chart visibility, balance-sheet binding, and empty-state behaviour.

## Data Flow Design

The data flow is repository-driven.

The frontend does not need to know where records are stored or how different backend tables are joined. Instead, the repository layer assembles:

- market summaries
- company rows
- detail payloads
- explanation payloads
- history series
- balance-sheet breakdowns

This keeps the M6 boundary clear:

- upstream modules own source data creation
- M6 owns delivery formatting and routing

## Design Decisions

### 1. Stable Contract Over Raw Table Exposure

The module exposes frontend-ready payloads rather than raw backend table structures. This prevents the frontend from becoming tightly coupled to data storage details.

### 2. Aggregated First-Load Support

`/api/dashboard/overview` and `/api/dashboard/initial` exist to reduce frontend bootstrap complexity and avoid too many small initial requests.

### 3. Repository as Delivery Adapter

`db_repository.py` acts as the translation layer between backend data sources and delivery-ready payloads. This keeps route handlers and service functions relatively clean.

### 4. Lightweight Cache First

The current cache strategy is intentionally lightweight to support MVP delivery. It is sufficient for repeated dashboard reads without introducing external cache infrastructure ownership into M6.

## Current Risks and Boundaries

The main current design boundaries are:

- source data quality is still dependent on upstream modules
- sector completeness and company naming quality are not fully owned by M6
- cache behaviour is simple and not yet covered by dedicated cache-specific tests

These are acceptable within the current module scope because M6 focuses on delivery routing, payload stability, and frontend integration.

## Current Implementation References

Primary implementation files:

- `backend/app/api/routes.py`
- `backend/app/services/dashboard_service.py`
- `backend/app/cache.py`
- `backend/app/repositories/db_repository.py`
- `backend/app/schemas.py`

Supporting verification:

- `backend/tests/test_api.py`
