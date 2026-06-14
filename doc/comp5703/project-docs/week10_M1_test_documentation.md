# Week10 M1 Test Documentation

## Scope

This document records the M1 QA tests for source intake and preprocessing in `dataCollection`.

Modules covered:

- `dataCollection/services/dataSourceConnector.py`
- `dataCollection/services/statementFetcher.py`
- `dataCollection/services/itemNormalizer.py`
- `dataCollection/services/mappingEngine.py`
- `dataCollection/services/financialTransformer.py`
- `dataCollection/repositories/financialRepository.py`

Test files:

- `tests/test_M1_dataSourceConnector_partitioning.py`
- `tests/test_M1_statementFetcher.py`
- `tests/test_M1_itemNormalizer.py`
- `tests/test_M1_mappingEngine_p1.py`
- `tests/test_M1_financialTransformer_p1.py`
- `tests/test_M1_financialRepository_p1.py`
- `tests/test_M1_dataCollectionService_p2.py`

## What Was Tested

### 1. DataSourceConnector (existing + renamed)

Target file: `tests/test_M1_dataSourceConnector_partitioning.py`

Covered behaviors:

- Market-cap query generation
  - `region + BTWN` query format
  - open upper-bound (`GTE`) query format
- Helper math and splitting logic
  - geometric midpoint for closed/open ranges
  - split eligibility checks
- Dedup and finalize behavior
  - symbol-level dedup merge
  - final DataFrame structure and uniqueness
- End-to-end partition workflow
  - small-country path skips partitioning
  - large-country path triggers partition + reverse pass
  - saturated bucket triggers bisection
  - legacy fallback path when partitioning is disabled

### 2. StatementFetcher (new P0 tests)

Target file: `tests/test_M1_statementFetcher.py`

Covered behaviors:

- Retry mechanism
  - first attempt fails, subsequent attempt succeeds
- Error classification and surfacing
  - `rate_limited` classification for 429-style errors
  - `empty_response` when all statements are empty after retries
  - `network_error` classification in batch mode for timeout-like exceptions
- Batch robustness
  - one ticker failing does not block successful results from other tickers

Test strategy:

- `yfinance` calls are mocked/stubbed
- sleep and random delays are patched to keep tests deterministic and fast

### 3. ItemNormalizer (new P0 tests)

Target file: `tests/test_M1_itemNormalizer.py`

Covered behaviors:

- Exact override mapping correctness
- Token-fix + camelCase to snake_case normalization
- Null/NaN input handling
- Duplicate canonical-name collision handling
  - keeps first value for same canonical key
- Batch normalization across all three statement types
  - `balance_sheet`, `income_statement`, `cashflow`

### 4. MappingEngine (new P1 tests)

Target file: `tests/test_M1_mappingEngine_p1.py`

Covered behaviors:

- `cashflow` to `cash_flow` key mapping compatibility
- Formula calculation for missing target fields
- Skip behavior when target already exists
- Invalid/non-numeric formula result handling
- Batch-level formula/stage statistics aggregation

### 5. FinancialTransformer (new P1 tests)

Target file: `tests/test_M1_financialTransformer_p1.py`

Covered behaviors:

- Statement-level required-field validation
- Null-value filtering behavior (`None` removal)
- Financial-record validity filtering in service layer
- Serialization structure for mapping stage payload

### 6. FinancialRepository (new P1 tests)

Target file: `tests/test_M1_financialRepository_p1.py`

Covered behaviors:

- Insert path: one head row + detail rows
- Upsert path: replace detail rows without duplicating head row
- Full-coverage stock detection for target years
- Missing-status upsert and clear behavior

### 7. DataCollectionService (new P2 tests)

Target file: `tests/test_M1_dataCollectionService_p2.py`

Covered behaviors:

- End-to-end orchestration path in `sync_country`
  - symbol fetch -> statement fetch -> normalize -> transform -> mapping -> save
- Pipeline stage execution order validation
- Mixed-result metrics validation
  - `companies_targeted`, `companies_with_data`, `companies_no_data`
- Single-target-year missing-status handling
  - no-data ticker writes `upsert_missing_status`
  - error category extraction (e.g. `network_error`)

## Execution

Run all current M1 tests:

```bash
python -m unittest tests.test_M1_statementFetcher tests.test_M1_itemNormalizer tests.test_M1_dataSourceConnector_partitioning -v
```

Current result:

- 21 tests executed
- all passed

Run P1 tests:

```bash
python -m unittest tests.test_M1_mappingEngine_p1 tests.test_M1_financialTransformer_p1 tests.test_M1_financialRepository_p1 -v
```

Current result:

- 13 tests executed
- all passed

Run P2 tests:

```bash
python -m unittest tests.test_M1_dataCollectionService_p2 -v
```

Current result:

- 2 tests executed
- all passed

Recommended full run (P0 + P1 + P2):

```bash
python -m unittest tests.test_M1_statementFetcher tests.test_M1_itemNormalizer tests.test_M1_dataSourceConnector_partitioning tests.test_M1_mappingEngine_p1 tests.test_M1_financialTransformer_p1 tests.test_M1_financialRepository_p1 tests.test_M1_dataCollectionService_p2 -v
```

## Known Gaps / Next Focus

- `statementFetcher` currently focuses on retry and classification logic, not full real-network integration behavior.
- `itemNormalizer` tests do not yet validate very large override tables exhaustively.
- P2 currently covers `sync_country`; `sync_all_data` async path can be expanded with dedicated mocks and event assertions.
