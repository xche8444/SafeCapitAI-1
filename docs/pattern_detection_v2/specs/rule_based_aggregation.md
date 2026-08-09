# Rule-Based Aggregation V2 Specification

## Deliberate evidence-counting policy

- Financial evidence clustering is disabled.
- Every distinct active pattern candidate contributes independently.
- Evidence quantity is intentionally allowed to increase gross evidence and final
  confidence, reflecting the first human-like baseline requested for experiments.
- Only exact duplicate candidate IDs are removed as a data-pipeline safeguard.
- Client pattern priority and pattern-name-specific weights are not used.

## Linear core

For every active directional candidate:

`signed contribution = direction * rule confidence * freshness * horizon affinity`

Bullish and bearish support are accumulated separately. Net direction is their
normalized difference, while conflict preserves the existence of strong opposing
evidence.

## Confidence and actionability

- Gross evidence increases evidence strength up to a configurable saturation point.
- Directional conflict reduces consensus.
- Live neutral/indecision candidates reduce confidence but never reverse direction.
- Analytical direction may be returned without an actionable decision.
- Actionability requires sufficient evidence, confidence, acceptable conflict, and
  at least one dominant-direction candidate that passes the client AOI gate.

## Horizons

- `4h`: initial mapping of eight 30-minute source bars.
- `1_session`: initial mapping of seven 1-hour source bars.
- `5_sessions`: initial mapping of five daily source bars.
- Calendar-aware partial sessions, holidays, and trading-minute clocks remain a
  later scheduling/backtest responsibility.

All thresholds are editable initial assumptions, not calibrated probabilities or
profitability claims.
