# Batch 21: Snapshot Smoke Test and Full Run

## Objective

Validate the candidate snapshot pipeline on a deliberately small workload before
committing local resources to the complete frozen-data universe.

## Runner update

`run_candidate_snapshots.py` now accepts an optional `--tickers` whitelist. This
supports cheap smoke tests and targeted cache rebuilds without creating a separate
execution path. The selected ticker scope is written into the run manifest.

The runner fails immediately when a requested ticker is absent from any selected
horizon. A silent partial-universe test would make the smoke result ambiguous and
is therefore not allowed.

## Smoke scope

- Tickers: AAPL, MSFT, NVDA
- Horizons: 4h, 1_session, 5_sessions
- Decision points: latest two per horizon
- Workers: two
- Chunk size: one decision
- Outputs: candidate snapshots, analytical/actionable summaries, feature panel,
  schema, status, and manifest

## Promotion rule

The complete snapshot run may start only after the smoke command exits successfully
and writes its final manifest. The full run uses the same frozen market data and the
same code path, but removes the ticker whitelist and uses the agreed resource cap.

## Reuse rule

Completed snapshots are keyed by horizon, ticker, decision time, and source-data
version. Re-running the complete command reuses valid snapshots and computes only
missing or invalidated observations.

## Portable feature-panel format

The runner prefers Parquet when a compatible engine is installed. If neither
`pyarrow` nor `fastparquet` is available, it atomically falls back to compressed
CSV and records the selected format and path in the manifest. Candidate snapshots
remain the source of truth, so the storage fallback does not change model inputs.
