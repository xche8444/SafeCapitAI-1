# Batch 25: Weekly Long-History Frozen Panel

## Objective

Create the reusable data layer for `weekly-lgbm-reliability-v1.0` without changing
the existing multi-horizon Exact-60 artifacts.

## Inputs

- All available weekly V2 candidate snapshots from frozen adjusted daily OHLCV.
- The feature vocabulary frozen before the long-history model run.
- V2 Analytical and Actionable summaries embedded in each candidate snapshot.

## Outputs

- Weekly fixed-width aggregation features.
- Paired V2 Analytical and Actionable rule scores.
- Frozen feature schema.
- Versioned panel manifest and resumable status.

The feature and rule panels use the same snapshot identity, ticker, decision time,
and source-data version. This permits exact paired model and baseline comparisons.

## Integrity rules

- Only `5_sessions` snapshots are read.
- No target or future return is used while constructing features.
- Pattern and family vocabulary is not re-inferred from the long-history outcomes.
- Duplicate horizon-ticker-decision observations are removed by cache identity order.
- No candidate, price, feature, or rule score is forward-filled.
