# Batch 16: Resource-Bounded Resumable Backtest

## Purpose

The original walk-forward runner treated a complete horizon as one transaction. A timeout or worker failure discarded hours of pattern-detection work, and excessive worker counts could make the workstation unresponsive.

Batch 16 adds a research-only runner. Production detectors, AOI logic, matching, candidate generation, aggregation, and frontend/backend interfaces are unchanged.

## Execution unit

The checkpoint unit is:

```text
cache version / horizon / ticker / consecutive decision chunk
```

Each chunk contains a small number of decision periods plus the next decision boundary required to construct the future-return label. Completed chunks are written atomically and reused after interruption.

## Safety controls

- Worker count is hard-capped at eight.
- The default worker count is six.
- The default chunk contains five decision periods.
- Checkpoints are written after each completed chunk.
- Run status is updated every ten chunks.
- Each horizon writes results independently.
- Prior pilot signal files can seed matching decisions without recomputation.
- Cache identity includes an explicit cache version and the exact schedule.

## Point-in-time semantics

This runner deliberately continues to invoke the existing detector stack on each historical as-of window. It therefore preserves the prior point-in-time behavior and does not infer historical events from a detector run on future data.

The next optimization layer should introduce confirmed event caches for pivots, AOIs, and patterns. That change must model confirmation delay, invalidation, expiry, and breakout availability explicitly before it can replace as-of detector replay.

## Balanced experiment

The first expanded experiment targets the same maximum number of consecutive decision periods for all three horizons. V1, V2 analytical, and V2 actionable always share the same ticker, decision time, execution price, and future-return label within a horizon.

Because equal observation counts represent different calendar spans, balanced results must be reported separately from full-available-history results.
