# Pattern-AOI Matcher V2 Specification

## Responsibility

The matcher describes how a detected pattern interacted with AOIs that were
knowable at the pattern decision time. It does not change pattern validity,
produce a trade signal, or assign aggregation weights.

## Interaction roles

- `REVERSAL_ORIGIN`: wick, repeated extrema, shoulder/head region, or harmonic PRZ.
- `BREAKOUT_TRIGGER`: the boundary price at the confirmed breakthrough candle.
- `CONTINUATION_BASE`: the terminal pivots of a continuation structure.
- `RETEST_AREA`: reserved for explicit detector retest events.
- `FULL_PATTERN_RANGE`: reserved for patterns whose complete range is relevant.

## Spatial relations

- `INSIDE`, `CONTAINS`, and `OVERLAPPING` preserve zone-to-zone geometry.
- `NEAR` means no overlap and distance no greater than 0.25 ATR.
- `WEAKLY_NEAR` means distance from 0.25 to 0.50 ATR.
- Greater distance is `UNRELATED` and rejected from eligible context.
- Pattern-side and AOI-side overlap ratios are retained separately.

## Causality and dependency

- AOIs created after the pattern decision are future evidence and rejected.
- AOI status is reconstructed at decision time using its invalidation/retest index.
- AOIs using all their pivots from the pattern are marked `DERIVED_FROM_PATTERN`
  and cannot strengthen that pattern.
- Partial shared pivots are retained as `SHARED_PIVOTS` for later deduplication.
- AOIs formed at or after the interaction are marked `CONTEMPORANEOUS`.
- Only earlier, non-overlapping evidence is marked `INDEPENDENT`.

## Output policy

- All eligible and rejected matches retain reason codes for audit.
- At most three eligible matches per interaction role are retained.
- `ranking_quality` only selects diagnostic best matches; it is not a trading
  probability or aggregation feature.
- Absence of an eligible AOI is neutral, not negative evidence.
- No context confidence or final signal is produced in this batch.

All thresholds are initial versioned hypotheses and require later ablation tests.
