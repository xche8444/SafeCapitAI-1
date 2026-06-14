# M2 Design Specification

## 1. Objective

M2 converts source statements into normalized, queryable, country-partitioned financial data for downstream M3/M4 workflows.

## 2. Responsibilities

In scope:
- Symbol discovery
- Statement fetch
- Item normalization
- Mapping/formula transformation
- Persistence
- Missing-status recording

Out of scope:
- Event orchestration policy (M3)
- Risk scoring (M4)
- Report generation (M5)
- UI delivery (M6)

## 3. Pipeline Architecture

1. Source intake:
   `DataSourceConnector` discovers symbols by country/region from Yahoo screener.
2. Statement fetch:
   `StatementFetcher` fetches yearly balance sheet, income statement, and cash flow with retry/backoff.
3. Normalization:
   `ItemNormalizer` canonicalizes line-item names.
4. Transformation and mapping:
   `FinancialTransformer` shapes payloads; `MappingEngine` applies mapping rules and formulas.
5. Persistence:
   `FinancialRepository` upserts country header/detail rows in batches.
6. Missing-status recording:
   `missing_financial_status` records unavailable or partial statement availability per company-year.

## 4. Dynamic ORM Generation

- M2 defines a fixed supported country list.
- For each country, a model factory generates:
  - `{country_slug}_company_years`
  - `{country_slug}_line_items`
- This keeps physical partitioning explicit while avoiding hand-written model duplication.

## 5. Data Normalization Strategy

### 5.1 Naming normalization
- Line items from heterogeneous sources are normalized into canonical feature names.
- Practical chain in this codebase:
  source statement fields -> normalized feature names (`ItemNormalizer`) -> mapped/derived canonical values (`MappingEngine`) -> persisted line-item rows.
- Current implementation persists canonical values as key-value facts (`feature`, `value`) instead of separate `prefixed_column_name` columns.
- Conceptual statement prefixes are:
  - `bs_` for balance sheet concepts
  - `is_` for income statement concepts
  - `cf_` for cash flow concepts
  These are useful as a naming convention reference even when persisted storage is key-value based.

### 5.2 Year filtering
- Two modes:
  - `target_years` (explicit year-list, higher priority)
  - `years` (most recent N years fallback)

### 5.3 Formula derivation
- Mapping rules include direct mapping plus formula-based derivation for missing computed fields.
- Mapping rules are configured via the M2 mapping rules file and applied in `MappingEngine`.

### 5.4 Missing-data policy
- Current policy is full-attempt sync; missing table is record-only and not used to skip fetch scope.

## 6. Incremental Behavior

- For `sync-country --year-list`, repository may skip symbols already complete for target years via company-year existence checks.
- In the per-year runner, each year is processed sequentially, enabling immediate incremental effect between years.

## 7. Data Lineage Tracking

Lineage keys:
- `country`
- `stock_code`
- `fiscal_year`
- `financial_table`

Lineage layers:
- Source lineage: symbol + fetched statement year
- Canonical lineage: header row unique key + linked line items
- Missing lineage: `missing_financial_status` rows for failed/partial availability
- Note: this implementation captures lineage primarily through business keys, timestamps, and pipeline behavior rather than a dedicated standalone lineage SQL table.

## 8. Failure Handling

- Fetch layer classifies rate-limit/network/empty-response style failures.
- Missing-status upsert is persisted even when no head row is saved.
- Re-runs may clear missing status when all three statements become available.

## 9. Performance and Scalability

- Bounded concurrency (`max_workers`) balances throughput and Yahoo limits.
- Batch commit (`batch_size`) reduces memory pressure.
- Country partitioning improves operational isolation and query targeting.

## 10. Interfaces

- CLI runner: `run_sync.py` (`sync-all`, `sync-country`)
- Year-serial runner: `dataCollection/scripts/run_country_sync_by_year.py`
- DB bootstrap: `init_db()` (`create_all`)

## 11. Design Risks and Mitigations

- Dynamic table growth increases schema surface.  
  Mitigation: strict naming convention + country whitelist.

- External API instability can cause partial yearly coverage.  
  Mitigation: retries, backoff, rerun + missing-status audit.

- `create_all` is not migration tooling.  
  Mitigation: field-changing releases require explicit migration scripts.

## 12. Acceptance Criteria

1. Country-partitioned tables and missing-status table can be created in a clean DB using `init_db`.
2. Running sync for a country-year produces canonical rows or missing-status records with no silent drop.
3. Re-run can update/clear missing status based on latest availability.

## 13. Beginner Architecture Walkthrough

One-sentence summary:
- M2 is a pipeline that finds symbols, fetches annual statements, standardizes fields, and stores clean data into country-specific tables.

Why split by country:
- Easier to isolate sync runs by market.
- Safer operations when one country has unstable source data.
- Faster targeted queries during investigation.

Why keep a separate missing table:
- Data availability is part of system truth, not just an error log.
- Missing status supports quality auditing by country/year/symbol.
- It supports retries and reporting without losing context.

## 14. End-to-End Example

Scenario: sync `United States` for year `2026`.

1. Discover symbols from Yahoo screener.
2. Fetch three annual statements per symbol.
3. Normalize field names and apply mapping/formula rules.
4. Upsert canonical rows into `united_states_*` tables.
5. Insert/update `missing_financial_status` for no-data or partial-data symbols.

## 15. Failure Interpretation Guide

- `rate_limited` / `429`:
  source throttling; reduce concurrency and retry later.
- `network_error` or timeout:
  unstable network/DB link; use smaller year scopes and retry.
- no rows saved but run finished:
  requested years may be unavailable for those symbols; inspect `missing_financial_status`.

## 16. Team Handover Notes

- M2 ownership should maintain:
  - schema contract updates
  - sync command updates
  - missing-data behavior updates
- M3/M4 owners should consume M2 outputs without redefining M2 persistence rules.

## 17. Module Integration Map (M1-M7)

- M1 -> M2:
  M1-oriented source intake/fetch flow supplies raw statement content that M2 normalizes and persists canonically.

- M2 -> M3:
  M2 completion events and persisted canonical data enable orchestration and recomputation scheduling.

- M2 -> M4:
  M4 risk analytics reads M2 canonical company-year and line-item data as core input.

- M2 -> M5:
  M5 artifact/report generation depends on M4 analytics, which are grounded in M2 data quality and completeness.

- M2 -> M6:
  M6 API/dashboard delivery relies on backend analytics/services whose data lineage begins in M2 persistence.

- M2 -> M7:
  M7 governance/audit discussions depend on M2 traceability, missing-status records, and schema contract clarity.
