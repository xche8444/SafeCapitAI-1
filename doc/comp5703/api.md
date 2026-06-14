# Backend API Specification

This document describes the current frontend-facing API contract for the backend delivery layer.

The focus of this document is the API surface itself:

- endpoint paths
- query parameters
- response shapes
- frontend-facing field names
- API-layer integration expectations

It does not define database ownership, migration strategy, or deployment infrastructure.

## Scope

This API is intended to support the single-page fragility dashboard MVP.

Frontend data needs currently include:

- market navigation
- KPI summary
- company list filtering
- company detail
- AI explanation
- historical trend chart
- balance-sheet breakdown
- first-load page aggregation

## API Ownership Boundary

The API owner is primarily responsible for:

- route shape
- request parameter contract
- response schema contract
- keeping frontend field names stable
- wiring the API read layer to a repository
- documenting how frontend and backend should use the API

The API owner is not necessarily responsible for:

- core database connection setup
- migration tooling
- seed scripts
- deployment configuration
- CI infrastructure for the whole repository

## Base Path

```txt
/api
```

## Response Conventions

### Success

Single item:

```json
{
  "data": {}
}
```

List response:

```json
{
  "data": [],
  "meta": {
    "count": 0
  }
}
```

### Error

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Requested resource was not found."
  }
}
```

Validation errors:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Input should be ..."
  }
}
```

## Current API Read Path

The delivery API now reads through:

```txt
routes -> dashboard_service -> db_repository
```

This means the API layer has already been moved away from the previous mock repository path.

The repository implementation itself may later be connected to a fuller production data source by the backend/data owner.

## Key Response Shapes

### Market

```json
{
  "id": "germany",
  "name": "Germany",
  "lat": 51.1657,
  "lon": 10.4515,
  "companyCount": 3
}
```

### Snapshot

```json
{
  "year": 2026,
  "assets": 128.0,
  "liabilities": 87.5,
  "equity": 40.6,
  "fragility": 79,
  "fragilityScore": 79,
  "confidence": 73,
  "confidenceScore": 73,
  "leverage": 0.684,
  "currentRatio": 0.78,
  "intangibleRatio": 0.18,
  "shortTermDebt": 29.0,
  "longTermDebt": 36.4,
  "totalDebt": 65.4,
  "payables": 13.0,
  "deferredItems": 3.9,
  "otherLiabilities": 5.2
}
```

### Company Insight

```json
{
  "companyId": "germany-rheinwerk-industrial",
  "year": 2026,
  "summary": "Short-term debt increased year over year, and the current ratio compressed.",
  "aiExplanation": "Short-term debt increased year over year, and the current ratio compressed.",
  "riskLevel": "elevated",
  "riskState": "Under Pressure",
  "confidenceLevel": "Solid",
  "reasonTags": [
    {
      "label": "Debt pressure",
      "value": "+78%"
    }
  ],
  "topRiskDrivers": [
    {
      "label": "Debt pressure",
      "value": "+78%"
    }
  ]
}
```

## Implemented Endpoints

### 1. Health Check

```txt
GET /
```

### 2. Markets

```txt
GET /api/markets
```

### 3. Market Detail

```txt
GET /api/markets/{market_id}?year=2026
```

### 4. Market Companies

```txt
GET /api/markets/{market_id}/companies?year=2026&search=&sector=All%20Industries&asset=All%20Sizes
```

### 5. Dashboard KPIs

```txt
GET /api/dashboard/kpis?year=2026&search=&sector=All%20Industries&asset=All%20Sizes&fragilityMin=0&countryId=
```

### 6. Dashboard Overview

```txt
GET /api/dashboard/overview?year=2026
```

This endpoint is intended for first page load and returns:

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

### 7. Company List

```txt
GET /api/companies?year=2026&search=&sector=All%20Industries&asset=All%20Sizes&fragilityMin=0&countryId=&sort=fragility_desc&limit=50&offset=0
```

Allowed `sort` values:

- `fragility_desc`
- `fragility_asc`
- `assets_desc`
- `assets_asc`
- `confidence_desc`
- `confidence_asc`

### 8. Company Detail

```txt
GET /api/companies/{company_id}?year=2026
```

### 9. Company Insight

```txt
GET /api/companies/{company_id}/insight?year=2026
```

### 10. Company History

```txt
GET /api/companies/{company_id}/history?fromYear=2017&toYear=2026
```

### 11. Company Balance Sheet

```txt
GET /api/companies/{company_id}/balance-sheet?year=2026
```

### 12. Filters

```txt
GET /api/filters
```

## API Tests

The API layer includes read-contract tests in:

- [test_api.py](/Users/luc/Capstone/COMP5703-26S1-CS49-1/backend/tests/test_api.py)

These tests are intentionally API-layer focused and patch route dependencies rather than taking ownership of database setup.

Run them with:

```bash
python3 -m unittest backend.tests.test_api
```

## Recommended Next API Step

For the API owner, the next step is:

1. keep route and schema contracts stable
2. keep `dashboard_service.py` on `db_repository`
3. coordinate with the database/data owner on the underlying data source
4. avoid changing frontend-facing field names unless required
