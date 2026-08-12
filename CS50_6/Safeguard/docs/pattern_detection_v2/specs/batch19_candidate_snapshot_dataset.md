# Batch 19: Candidate Snapshot and Reusable ML Dataset

## Why the previous backtest cannot train the aggregation model

The balanced rule-based backtest cached only final V1, V2 analytical, and V2 actionable signal rows. It did not persist the candidate-level fields required to learn pattern-specific weights.

The previous aggregate results remain reusable benchmarks, but one V2-only point-in-time pass is required to create candidate snapshots.

## Permanent computation boundary

The new boundary is:

```text
OHLCV
  -> V2 detector / AOI / matcher / candidate
  -> versioned candidate snapshot
  -> fixed feature panel
  -> multiple target panels
  -> rolling Ridge / Elastic Net / LightGBM experiments
```

Once snapshots exist, changing any of the following does not rerun pattern detection:

- model family;
- fixed hyperparameter variant;
- rolling training-window length;
- target transformation;
- transaction-cost assumption;
- portfolio selection rule;
- reporting metrics.

## Snapshot contents

Every snapshot is identified by:

- ticker;
- horizon;
- decision time;
- detector version;
- detector parameter version;
- matcher parameter version;
- pattern-knowledge version;
- candidate projection version;
- source-data version;
- snapshot schema version.

Candidates are serialized without losing enum values, timestamps, NumPy scalar values, or nested dataclass fields. Files are gzip-compressed and written atomically.

## Cache invalidation

Snapshots must be regenerated when any of the following changes:

- OHLCV history is corrected or replaced;
- pivot confirmation logic changes;
- a detector or detector parameter changes;
- AOI or matcher logic changes;
- pattern knowledge changes;
- candidate confidence, expiry, or projection logic changes.

Aggregation-model changes do not invalidate snapshots.

## Feature and target separation

Candidate snapshots are transformed into one fixed feature row per:

```text
ticker x decision_time x horizon
```

Return labels are attached separately. The same feature panel can therefore support 1d, 5d, 10d, absolute-return, excess-return, and rank targets without rerunning V2.

Quantile clipping is not applied globally by the dataset builder. It must be fitted independently inside each rolling training window.

## Performance expectation

The one-time snapshot pass runs V2 only and avoids the slower V1 detector pipeline. Subsequent ML experiments operate on Parquet feature/target panels and should take minutes rather than hours, depending on the number of rolling fits and fixed model variants.

## Next batch

The next step is to expose candidates from the V2 point-in-time signal path, populate the snapshot store with the resumable runner, and create the first aligned-target datasets.
