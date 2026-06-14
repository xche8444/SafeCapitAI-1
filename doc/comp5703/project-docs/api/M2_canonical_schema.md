# M2 Canonical Schema API

## 1. Scope

This document defines the canonical database schema used by M2 (data collection and normalized persistence), including country-partitioned statement tables and missing-data status tracking.

## 2. Data Model Overview

M2 persists annual statements into country-specific table pairs:
- `{country_slug}_company_years`
- `{country_slug}_line_items`

It also uses a global status table:
- `missing_financial_status`

## 3. Country-Partitioned Tables

### 3.1 Table: `{country_slug}_company_years`

Purpose:
- Header table for one company + one fiscal year + one statement type.

Columns:
- `id` (Integer, PK, auto increment)
- `country` (String(64), indexed)
- `stock_code` (String(32), indexed)
- `stock_name` (String(255))
- `fiscal_year` (Integer, indexed)
- `financial_table` (String(32), indexed)  
  values seen in code include `Balance Sheet`, `income_statement`, `Cash Flow`
- `created_at` (DateTime with timezone)

Unique constraint:
- `(stock_code, fiscal_year, financial_table)`

### 3.2 Table: `{country_slug}_line_items`

Purpose:
- Detail table for normalized financial features and numeric values under one header row.

Columns:
- `id` (Integer, PK, auto increment)
- `company_year_id` (FK -> `{country_slug}_company_years.id`, indexed)
- `feature` (String(255), indexed)
- `value` (Float, nullable)

## 4. Missing Data Status Table

### Table: `missing_financial_status`

Purpose:
- Record-only table for missing statement availability by `(country, fiscal_year, stock_code)`.
- Current strategy records status and does not use this table for skip filtering.

Columns:
- `id` (Integer, PK, auto increment)
- `country` (String(64), indexed)
- `fiscal_year` (Integer, indexed)
- `stock_code` (String(32), indexed)
- `balance_sheet_missing` (Boolean)
- `income_statement_missing` (Boolean)
- `cash_flow_missing` (Boolean)
- `status` (String(32), indexed)  
  recommended value: `missing`
- `error_category` (String(64), nullable)
- `retry_after` (DateTime with timezone, nullable, indexed)
- `created_at` (DateTime with timezone)
- `updated_at` (DateTime with timezone)

Unique constraint:
- `(country, fiscal_year, stock_code)`

## 5. Supported Market Partitions

Supported country partitions are generated from the configured country list:
`australia`, `brazil`, `canada`, `china`, `france`, `germany`, `hong_kong`, `india`, `italy`, `japan`, `mexico`, `netherlands`, `saudi_arabia`, `singapore`, `south_africa`, `south_korea`, `spain`, `switzerland`, `turkey`, `united_arab_emirates`, `united_kingdom`, `united_states`.

## 6. Schema Initialization

M2 tables are created by SQLAlchemy `create_all` through `init_db()`. This creates missing tables and does not drop existing data.

## 7. Data Consistency Rules

- One company-year-statement header row maps to many line items via `company_year_id`.
- Re-sync updates statement rows by unique key and replaces associated line items.
- Missing status is updated per run and may transition from missing to cleared when all three statements are available.

## 8. Query Examples

```sql
-- Count records by statement type for one country table
SELECT financial_table, COUNT(*)
FROM united_states_company_years
GROUP BY financial_table;
```

```sql
-- Check latest missing status distribution for one country-year
SELECT status, error_category, COUNT(*)
FROM missing_financial_status
WHERE country = 'United States' AND fiscal_year IN (2020, 2026)
GROUP BY status, error_category
ORDER BY status, error_category;
```

## 9. Out of Scope

This document describes schema contracts only. Runtime orchestration, Celery scheduling, and M4 scoring logic are documented in M3/M4 docs.

## 10. ERD (Entity Relationship Diagram)

```mermaid
erDiagram
    COUNTRY_COMPANY_YEARS {
        int id PK
        string country
        string stock_code
        string stock_name
        int fiscal_year
        string financial_table
        datetime created_at
    }

    COUNTRY_LINE_ITEMS {
        int id PK
        int company_year_id FK
        string feature
        float value
    }

    MISSING_FINANCIAL_STATUS {
        int id PK
        string country
        int fiscal_year
        string stock_code
        boolean balance_sheet_missing
        boolean income_statement_missing
        boolean cash_flow_missing
        string status
        string error_category
        datetime retry_after
        datetime created_at
        datetime updated_at
    }

    COUNTRY_COMPANY_YEARS ||--o{ COUNTRY_LINE_ITEMS : "contains"
    MISSING_FINANCIAL_STATUS }o..o{ COUNTRY_COMPANY_YEARS : "same business key (country, year, stock)"
```

`COUNTRY_COMPANY_YEARS` and `COUNTRY_LINE_ITEMS` represent per-country physical tables (for example, `united_states_company_years` and `united_states_line_items`).

## 11. Beginner Glossary

- `schema`: the blueprint of database tables (columns, types, constraints).
- `PK (Primary Key)`: unique row identifier in one table.
- `FK (Foreign Key)`: link from one table row to another table row.
- `Unique Constraint`: rule preventing duplicate key combinations.
- `country-partitioned table`: one table set per country, such as `united_states_company_years`.
- `line item`: a normalized financial feature (for example, `TotalAssets`) and its value.

## 12. How One Company-Year Is Stored

1. `AAPL`, `2026`, `Balance Sheet` is stored as one row in `united_states_company_years`.
2. The row gets `id = X`.
3. Every normalized feature for this statement is inserted into `united_states_line_items` with `company_year_id = X`.
4. If income statement and cash flow are also available, two more header rows are inserted for the same company-year.

## 13. Why the Missing Table Exists

- External data may be incomplete for some symbols and years.
- Without missing-status records, we cannot distinguish between:
  - not attempted
  - attempted but empty
  - partially available
- `missing_financial_status` is used as an audit trail for sync quality.

## 14. Submission Checklist

1. Include all three table families: header, line-item, and missing-status.
2. Provide SQL checks for both country tables and missing-status table.
3. Explicitly document unique constraints and table relationships.

## 15. Implementation Boundary (Checklist Alignment Note)

This repository's current M2 implementation intentionally uses:
- country-partitioned statement header tables (`{country}_company_years`)
- country-partitioned statement fact tables (`{country}_line_items`)
- one global missing-status table (`missing_financial_status`)

It does **not** currently define separate physical tables for:
- company master (`company_name_master` style model)
- concept dictionary as a DB table
- source metadata as a DB table
- standalone lineage records table

Related concepts are handled in pipeline logic and configuration artifacts (for example, mapping rules), not as additional normalized SQL entities in the current schema.

## 16. Downstream Contract Summary

M2 to M3:
- M2 provides persisted canonical statement rows and emits M2 completion events used by orchestration flows.

M2 to M4:
- M4 consumes M2 canonical financial rows (country-partitioned company-year + line-item data) as analytical input.

M2 to M5/M6 (indirect):
- M5 report generation depends on M4 outputs, which depend on M2 canonical persistence quality.
- M6 dashboard delivery depends on downstream analytics/services that are rooted in M2 canonical data availability.
