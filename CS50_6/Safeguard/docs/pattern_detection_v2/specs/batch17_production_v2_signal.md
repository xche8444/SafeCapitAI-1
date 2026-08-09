# Batch 17: V2 as the Default Production Signal

## Decision

The live detection endpoint now uses V2 actionable as its default `final` and `score` signal. V2 analytical is returned alongside it for research and diagnostics.

## Compatibility strategy

The existing V1 detector pipeline is retained for:

- legacy pattern persistence;
- existing chart generation;
- historical V1 comparison;
- database contracts consumed by the current frontend and reporting code.

The live response retains the existing fields:

```text
patterns
final
score
details
interpretation
```

It additionally returns:

```text
signal_engine = v2
v2_analytical
v2_actionable
legacy_v1
```

## Default signal

`v2_actionable` is the public final signal because it represents the completed rule-based decision process, including abstention. `v2_analytical` remains available as the continuous pre-gate research score.

The compatibility score maps V2 alpha from `[-1, 1]` to `[1, 100]`, with neutral at `50`.

## Cache behavior

The existing cached detection endpoint reconstructs its aggregate from legacy V1 database pattern rows. The standard run-detection route therefore bypasses that legacy aggregate cache and executes the live V2 path.

A dedicated V2 cache should later persist:

- analytical and actionable payloads;
- signal configuration version;
- decision timestamp;
- source interval and horizon;
- candidate and AOI audit summaries.

## Explicitly unchanged

- V1 source code and detector behavior;
- scheduler pattern persistence;
- historical scan behavior;
- frontend response field names;
- V2 financial rules and thresholds;
- backtest definitions.
