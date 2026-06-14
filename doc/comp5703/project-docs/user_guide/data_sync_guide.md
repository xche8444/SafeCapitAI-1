# Data Sync Guide

## 1. Purpose

This guide explains how to run data collection sync, target specific countries/years, and troubleshoot common failures.

## 2. Prerequisites

1. Clone the repository and open the project root.
2. Ensure a Python virtual environment exists (`.venv`) and dependencies are installed.
3. Ensure `backend/.env` contains a valid `DATABASE_URL`.

### 2.1 Absolute Beginner Checklist

- You can open terminal and run commands.
- You know where your project folder is.
- You can connect to the internet (Yahoo + database endpoint).

If any item above is missing, fix that first.

## 3. Environment Setup

```bash
cd <your-project-root>
source .venv/bin/activate
```

Verify CLI loads correctly:

```bash
python run_sync.py --help
```

Expected result:
- Help text appears (not `ModuleNotFoundError`).

If you see `ModuleNotFoundError`, your Python environment is incorrect.

## 4. Main Sync Commands

### 4.1 Sync all countries

```bash
python run_sync.py sync-all --year-list 2020,2021,2022,2023,2024,2025 --max-workers 6 --batch-size 500
```

### 4.2 Sync one country

```bash
python run_sync.py sync-country "United States" --year-list 2020,2026 --max-workers 4 --batch-size 500
```

When to use:
- Fast validation for one market with specific years.

### 4.3 Sync one country year-by-year

Use this when you want one-year-at-a-time execution and explicit missing-status updates per year.

```bash
python dataCollection/scripts/run_country_sync_by_year.py \
  --country "United States" \
  --year-list 2020,2026 \
  --max-workers 4 \
  --batch-size 500
```

Expected behavior:
1. Script discovers symbols once.
2. Runs year 2020 first, commits, then runs 2026.
3. Updates `missing_financial_status` during each yearly pass.
4. If a symbol has no statement data (or partial data), a row is inserted/updated in `missing_financial_status`.
5. If all three statements become complete for a company-year, the previous missing status for that key is cleared.

### 4.4 Optional: create missing tables

```bash
python dataCollection/scripts/run_country_sync_by_year.py \
  --country "United States" \
  --year-list 2020 \
  --max-workers 4 \
  --init-db
```

`--init-db` runs `create_all`; it creates missing tables only and does not truncate existing data.

## 5. Country Naming Rules

Country names must match supported display names, for example:
- `South Korea`
- `United Arab Emirates`
- `United States`

Tip:
- Use space-separated country names, not snake_case in command parameters.

## 6. What Gets Written

Per country:
- `{country_slug}_company_years`
- `{country_slug}_line_items`

Global:
- `missing_financial_status` (record-only status table for missing or partial statements)

### 6.1 Important Behavior

Running `dataCollection/scripts/run_country_sync_by_year.py` writes not only company-year/line-item tables, but also inserts/updates `missing_financial_status` in the same run.

## 7. Verification Queries

```sql
-- Verify target years landed in country table
SELECT fiscal_year, COUNT(*)
FROM united_states_company_years
WHERE fiscal_year IN (2020, 2026)
GROUP BY fiscal_year
ORDER BY fiscal_year;
```

```sql
-- Inspect missing-status distribution
SELECT status, error_category, COUNT(*)
FROM missing_financial_status
WHERE country = 'United States' AND fiscal_year IN (2020, 2026)
GROUP BY status, error_category
ORDER BY status, error_category;
```

### 7.1 Quick pass/fail rule

- Pass:
  target years appear in `{country}_company_years` and query returns non-zero rows.
- Attention needed:
  main table rows are zero but missing table has records (source unavailable or partial).
- Fail:
  command crashed and both table groups have no updates.

## 8. Troubleshooting

### 8.1 `ModuleNotFoundError` (for example `dotenv`, `celery`)

Cause:
- Usually running system Python instead of project venv.

Fix:

```bash
cd <your-project-root>
source .venv/bin/activate
python run_sync.py --help
```

If still failing:
- Verify `.venv/bin/python` exists.
- Verify dependencies were installed into this venv.

### 8.2 DB timeout or SSL SYSCALL timeout

Cause:
- Unstable network to remote DB, or overly high concurrency.

Fix:
1. Lower workers (`--max-workers 2` or `4`).
2. Sync in smaller year scope.
3. Keep your laptop awake and network stable during long runs.

Practical command:

```bash
python dataCollection/scripts/run_country_sync_by_year.py \
  --country "South Korea" \
  --year-list 2020 \
  --max-workers 2 \
  --batch-size 300
```

### 8.3 Yahoo rate limit / empty response

Cause:
- External source throttling or temporary availability issues.

Fix:
1. Re-run the same country/year later.
2. Reduce `--max-workers`.
3. Check `missing_financial_status` to identify persistent symbols.

### 8.4 Country command runs but no saved rows

Cause:
- Target symbols may not have annual statements for requested years.

Fix:
1. Confirm year list is correct.
2. Check missing table records.
3. Retry with year-by-year script for better diagnostics.

### 8.5 Git pull fails before sync

- If `git pull` fails with `401/403`, this is a repository auth issue, not a sync-script issue.
- For `github.sydney.edu.au`, use a Personal Access Token for Git HTTPS authentication.

## 9. Recommended Execution Pattern

1. Start with one country and one/two years.
2. Validate DB rows and missing status.
3. Expand to full year list or multiple countries.

## 10. Step-by-Step Example for Beginners

Goal:
- Sync `United States` for year `2020` and `2026`.

Commands:

```bash
cd <your-project-root>
source .venv/bin/activate
python dataCollection/scripts/run_country_sync_by_year.py \
  --country "United States" \
  --year-list 2020,2026 \
  --max-workers 4 \
  --batch-size 500
```

What you should see:
1. Logs showing symbol discovery.
2. A yearly run for `2020`, then `2026`.
3. Summary logs with saved head rows.

How to confirm success:
- Run the SQL checks in Section 7.

## 11. Ownership Note

This guide focuses on M1/M2 data sync operations. M3 orchestration and M4 analytics behavior are documented separately.

## 12. M1 vs M2 Responsibility Split

M1 (Source Intake responsibilities):
- Discover symbols from source markets.
- Fetch raw annual statement payloads from Yahoo/source connector.
- Handle source-side retrieval failures (rate-limit/network/empty response).

M2 (Canonical Data responsibilities):
- Normalize source field naming and statement content.
- Apply mapping rules/formula derivations to canonical features.
- Persist canonical rows into country-partitioned tables.
- Record missing/partial availability in `missing_financial_status`.

Practical boundary:
- "Did we retrieve raw data?" is mainly an M1-side concern.
- "Did we convert and persist canonical data correctly?" is an M2-side concern.

## 13. Additional Troubleshooting Cases

### 13.1 Financial field cannot be mapped

Symptoms:
- Rows are fetched, but expected canonical features are absent or sparse.

Actions:
1. Check mapping rules configuration used by `MappingEngine`.
2. Confirm source field naming after normalization (`ItemNormalizer`) is as expected.
3. Re-run one country-year with lower concurrency for easier log inspection.

### 13.2 Duplicate ticker or company-name confusion across markets

Symptoms:
- Similar ticker symbols appear across different exchanges/markets.

Actions:
1. Always evaluate records with business key context (`country`, `stock_code`, `fiscal_year`), not ticker alone.
2. Use country-partitioned tables to avoid cross-market ambiguity.
3. Validate that the command used the intended country name format.

### 13.3 Database insertion failure

Symptoms:
- Fetch/mapping appears successful, but save phase fails or rolls back.

Actions:
1. Confirm `DATABASE_URL` is correct and reachable.
2. Re-run with smaller batch (`--batch-size 200` or `300`) to reduce transaction pressure.
3. Use `--init-db` only when table creation is needed.

### 13.4 Redis/Celery concern during sync interpretation

Note:
- Core M1/M2 sync commands can complete data persistence without requiring operators to debug Celery first.
- Celery/Redis primarily affects orchestration flow and asynchronous downstream recomputation behavior.
