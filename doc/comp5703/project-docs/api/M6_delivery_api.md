# M6 Delivery API

## Owner

- Module: M6
- Owner: Chang Lu

## Scope

This document defines the frontend-facing REST API contract for M6 Delivery.

It covers:

- route paths
- query parameters
- request and response structures
- error behaviour
- frontend integration expectations

It does not define:

- database migration ownership
- seed/bootstrap ownership
- deployment infrastructure

## Base Path

```txt
/api
```

## Response Convention

Successful responses follow:

```json
{
  "data": {},
  "meta": {}
}
```

List responses follow:

```json
{
  "data": [],
  "meta": {
    "count": 0
  }
}
```

Errors follow:

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Requested resource was not found."
  }
}
```

## Supported Language Parameter

Most delivery endpoints accept:

```txt
language=en
```

Current language handling is normalised by the backend language layer, and the selected language is returned in `meta.language`.

## Core Endpoints

### Health

```txt
GET /
```

Used for service health checks.

### Markets

```txt
GET /api/markets
GET /api/markets/{market_id}
GET /api/markets/{market_id}/companies
```

Purpose:

- list markets for the global dashboard
- return per-market summary information
- return company rows for the selected market

Example:

```txt
GET /api/markets/germany?year=2026&language=en
```

### Dashboard

```txt
GET /api/dashboard/kpis
GET /api/dashboard/overview
GET /api/dashboard/initial
```

Purpose:

- `kpis`: top summary metrics for the current filters
- `overview`: full first-load dashboard payload
- `initial`: lighter first-load payload for initial render

Example:

```txt
GET /api/dashboard/overview?year=2026&language=en
```

### Companies

```txt
GET /api/companies
GET /api/companies/{company_id}
GET /api/companies/{company_id}/insight
GET /api/companies/{company_id}/history
GET /api/companies/{company_id}/balance-sheet
GET /api/companies/{company_id}/scoring-trends
GET /api/companies/{company_id}/peer-risk-constellation
```

Purpose:

- list filtered company rows
- show company detail
- show AI/risk explanation
- show historical series
- show balance-sheet breakdown
- show scoring trends
- show peer risk constellation data

Example:

```txt
GET /api/companies/germany:12DA.DE?year=2026&language=en
```

### Filters and Languages

```txt
GET /api/filters
GET /api/languages
```

Purpose:

- return available filter values for the dashboard
- return supported language choices

## Key Query Parameters

### Common Filters

Used on list and KPI routes:

- `year`
- `search`
- `sector`
- `asset`
- `fragilityMin`
- `countryId`

### Pagination and Sorting

Used on `GET /api/companies`:

- `sort`
- `limit`
- `offset`

Allowed sort values:

- `fragility_desc`
- `fragility_asc`
- `assets_desc`
- `assets_asc`
- `confidence_desc`
- `confidence_asc`

### History Window

Used on `GET /api/companies/{company_id}/history`:

- `fromYear`
- `toYear`

## Key Response Shapes

### Market

```json
{
  "id": "germany",
  "name": "Germany",
  "lat": 51.1657,
  "lon": 10.4515,
  "companyCount": 18
}
```

### Company List Item

```json
{
  "id": "germany:12DA.DE",
  "name": "12DA.DE",
  "countryId": "germany",
  "country": "Germany",
  "sector": "Unclassified",
  "riskLevel": "watch",
  "riskState": "Under Pressure",
  "snapshot": {
    "year": 2026,
    "assets": 5.2,
    "fragility": 47,
    "fragilityScore": 47,
    "confidence": 79,
    "confidenceScore": 79
  },
  "sparklineYears": [2022, 2023, 2024, 2025, 2026],
  "sparklineFragility": [34, 36, 39, 43, 47]
}
```

### Dashboard Overview

The overview endpoint returns:

- `defaultMarketId`
- `defaultCompanyId`
- `kpis`
- `filters`
- `marketSummary`
- `companies`
- `companyDetail`
- `companyInsight`
- `companyHistory`
- `companyBalanceSheet`

## Error Behaviour

- `404` for missing market/company resources
- `422` for invalid parameter values
- `502` for peer-constellation upstream similarity service failures

## Frontend Integration Notes

The current frontend integration should assume:

- route paths are stable
- field names in `schemas.py` are the source of truth
- list and detail modules should not directly read database tables
- first-load dashboard hydration should prefer `/api/dashboard/overview` or `/api/dashboard/initial`

Recommended mapping:

- dashboard bootstrap -> `/api/dashboard/overview` or `/api/dashboard/initial`
- market navigation -> `/api/markets`, `/api/markets/{market_id}`
- company table -> `/api/companies`
- detail view -> `/api/companies/{company_id}`
- AI insight -> `/api/companies/{company_id}/insight`
- history chart -> `/api/companies/{company_id}/history`
- balance-sheet panel -> `/api/companies/{company_id}/balance-sheet`

## Current Test Coverage

Current API coverage is centered in:

```txt
backend/tests/test_api.py
```

Existing tests cover:

- health route
- market list
- dashboard overview and initial payloads
- company list and detail
- insight, history, and balance-sheet endpoints
- filters
- error payload behaviour
- environment-based documentation and runtime exposure controls
- delivery-route access control

