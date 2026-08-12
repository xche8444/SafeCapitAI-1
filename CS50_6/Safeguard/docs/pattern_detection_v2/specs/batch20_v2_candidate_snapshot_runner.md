# Batch 20: Resumable V2 Candidate Snapshot Runner

## Objective

Run the expensive point-in-time V2 detector, AOI, matcher, and candidate path once, then persist the complete candidates required by ML aggregation experiments.

V1 is not executed by this runner.

## Canonical-path capture

The snapshot runner calls the same `_v2_signal` function used by the rule-based backtest. In each isolated process worker, the candidate builder is temporarily wrapped to record every successful candidate and is restored immediately after the call.

This avoids maintaining a second copy of detector orchestration. The wrapper does not modify candidate fields or V2 analytical/actionable outputs.

Snapshot capture is intentionally restricted to process workers. It must not run concurrently in multiple threads inside one worker process.

## Resumability

Work is partitioned by:

```text
horizon / ticker / consecutive decision chunk
```

Each decision writes its snapshot atomically. Rerunning the same command compares ticker, horizon, decision time, and source-data content hash, then skips valid snapshots.

The worker count is capped at eight and defaults to six.

## Source-data invalidation

Every ticker snapshot stores a SHA-256-derived source-data version. Replacing or modifying a cached OHLCV file therefore causes only that ticker and horizon to regenerate.

Detector, matcher, knowledge, and projection versions remain part of the snapshot identity.

## Audit data

Each snapshot stores:

- all successfully generated candidates;
- the rule-based V2 analytical summary;
- the rule-based V2 actionable summary;
- candidate and detector error counts through those summaries;
- all component versions;
- source-data version.

These summaries allow the candidate cache to be compared with the existing balanced rule-based benchmark.

## Feature panel

The runner can optionally build a Parquet feature panel after snapshots complete. Target panels remain separate, allowing multiple future-return definitions to reuse one feature computation.

## Performance expectation

This pass still performs point-in-time V2 detection and remains expensive. It avoids V1, is resumable, and is intended to be the final repeated as-of detection pass for the current detector/candidate version.

After completion, rolling model fitting and target experiments use snapshots or Parquet features and should be substantially faster.
