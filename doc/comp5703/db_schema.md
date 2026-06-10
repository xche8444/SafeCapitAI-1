# Database And Cache Notes

## Suggested database tables

- `markets`
- `companies`
- `company_raw_financials`
- `company_feature_snapshots`
- `company_yearly_metrics`
- `company_insights`
- `company_balance_sheets`

## Table purpose

- `markets`
  - one row per market or country
  - fields: `id`, `name`, `lat`, `lon`

- `companies`
  - one row per company
  - fields: `id`, `market_id`, `name`, `sector`

- `company_raw_financials`
  - one row per company per year per source
  - stores raw Yahoo or source-system payloads plus extracted facts and missing-field metadata

- `company_feature_snapshots`
  - one row per company per year
  - stores normalized m2 features, derived fields, and coverage score for m4 scoring

- `company_yearly_metrics`
  - one row per company per year
  - stores financial metrics and scores used by the page
  - also stores comparative metrics, analysis payload, and coverage metadata for the rule engine

- `company_insights`
  - one row per company per year
  - stores generated explanation artifacts and risk drivers

- `company_balance_sheets`
  - one row per company per year
  - stores breakdown data for assets, liabilities, and equity

## Current layering

- `app/api/routes.py`
  - API layer
- `app/services/dashboard_service.py`
  - service layer
- `app/repositories/mock_repository.py`
  - repository layer
- `app/db/models.py`
  - database schema draft
- `app/cache.py`
  - cache layer

## What the cache layer is

The cache layer sits between the service layer and the repository/database layer.

Flow:

1. frontend calls API
2. route calls service
3. service checks cache
4. cache hit returns cached data
5. cache miss loads from repository/database
6. result is cached and returned

## Current cache status

The current project uses a minimal in-memory TTL cache.

- good for local development
- cleared when the process restarts
- easy to replace later with Redis

## Recommended production direction

For production, keep the same service interface and replace the in-memory cache with Redis or another shared cache backend.
