# Pattern Signal Candidate V2 Specification

## Meaning

One candidate is one causal, rule-based interpretation of one pattern occurrence.
It reports direction, expected effect duration, evidence quality, AOI context, and
risk references. It is not a final portfolio signal or a calibrated probability.

## Lifecycle instead of a recent-pattern cap

- Every occurrence receives a stable candidate ID.
- No legacy "latest 3-5 patterns" limit is applied.
- A candidate begins at its decision index.
- It remains active until its duration expires or the pattern is invalidated.
- Failed breakthroughs are suppressed rather than kept in the original direction.
- Aggregation will later consume all candidates active at a rebalance timestamp.

## Rule confidence

- Structure, confirmation, AOI context, and trend remain separate components.
- A missing AOI has neutral AOI score 0.5, not zero.
- Independent aligned AOI evidence increases context quality.
- Conflicting AOI evidence applies a transparent profile-specific penalty.
- Pattern-derived and future AOIs cannot strengthen a candidate.
- The result is a rule-confidence index, not an estimated win probability.

## Duration

- Candlesticks use fixed source-bar ranges.
- Chart, continuation, consolidation, and harmonic patterns use formation-span
  multipliers with profile caps.
- Market-state patterns remain active until invalidation/breakout with a safety cap.
- Trading-calendar conversion and 4h/1-session/5-session affinity are deferred to
  the horizon-aware aggregation layer.

## Customer-rule boundary

- Closed-candle, AOI prerequisite, timeframe role, and risk-location semantics are
  treated as client financial requirements.
- Candidate IDs, lifecycle, projection, and removal of the 3-5 pattern cap are
  engineering decisions.
- `passes_client_aoi_gate` is evidence for later entry logic; it is not a trade.
