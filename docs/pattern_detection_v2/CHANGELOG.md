# Pattern Detection V2 Development Log

This file records completed development batches. A batch is recorded only after
its agreed implementation scope is complete. Test and validation status must be
reported explicitly and must never be implied.

## Documentation convention

Each completed batch must include:

- Date and batch identifier
- Objective
- Files added or changed
- Detector or shared-engine behavior added
- Differences from V1
- Parameters introduced or changed
- Known limitations
- Tests added
- Tests executed and results
- Baseline comparison status
- Follow-up work

## 2026-08-08: Planning baseline

### Objective

Establish the development boundary and ordered V2 roadmap before algorithm changes.

### Completed

- Confirmed that the existing SafeCapitAI frontend, backend, database, APIs,
  scheduler, and V1 detectors will remain in place.
- Defined V2 as an additional detector implementation for direct baseline comparison.
- Separated `structure_detected`, `confirmed`, and `tradable` concepts.
- Identified closed candles, causal pivots, continuous HH-HL-LH-LL structure,
  breakthrough handling, and AOI as shared cross-pattern requirements.
- Defined the planned development batches and deferred signal aggregation.

### Code changes

- None.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. The current V1 implementation remains unchanged.

### Next batch

- Batch 0: specify the V2 result contract, lifecycle, causal timing rules, and
  versioned configuration interface.

## 2026-08-08: Batch 0 - V2 contracts and lifecycle

### Objective

Create an isolated, versioned contract layer for V2 detectors without registering
them in, or changing, the V1 production pipeline.

### Files added

- `CS50_6/Safeguard/pipeline/v2/__init__.py`
- `CS50_6/Safeguard/pipeline/v2/config.py`
- `CS50_6/Safeguard/pipeline/v2/contracts.py`

### Completed

- Added explicit pattern family, type, direction, and lifecycle enums.
- Added lifecycle transition rules from forming through confirmation, failure,
  invalidation, and expiry.
- Added a detection context containing ticker, timeframe, as-of time, last closed
  candle time, detector version, and parameter version.
- Added causal pivot evidence with separate occurrence and confirmation indexes and
  timestamps.
- Added trend-line boundary, breakthrough, trend-context, and confidence evidence.
- Added an explainable V2 pattern result with closed-candle and causal-time
  invariants.
- Added JSON-ready serialization for later API and database adapters.
- Added versioned cross-pattern defaults and made closed-candle operation mandatory.

### Differences from V1

- V1 outputs are not changed.
- V2 explicitly separates structure detection from pattern confirmation.
- V2 records when a pivot occurred and when it became knowable.
- V2 prevents confirmed structures, pivots, and breakthroughs from using an
  unclosed candle.
- V2 preserves dynamic breakout direction in the result contract.

### Parameters introduced

- Parameter version: `pattern-v2.0.0`
- ATR period: `14`
- Weak breakthrough margin: `0.05 ATR`
- Strong breakthrough margin: `0.25 ATR`
- Default minimum confidence: `0.50`

These values are initial versioned defaults, not validated production thresholds.

### Known limitations

- The contracts are not connected to V1 runner, API, or database code.
- Closed-candle filtering is enforced at the output boundary, but the input filtering
  utility will be implemented with the shared structure engine.
- No swing extraction, HH-HL-LH-LL classification, or detector is implemented yet.
- Pattern-specific confidence weights are intentionally deferred.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 1: implement causal swing extraction and continuous HH-HL-LH-LL market
  structure using the V2 contracts.

## 2026-08-08: Batch 1 - Causal swings and market structure

### Objective

Implement a shared closed-candle swing engine and continuous HH-HL-LH-LL market
structure without connecting V2 to the V1 production runner.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/market_structure.py`.
- Updated `CS50_6/Safeguard/pipeline/v2/config.py`.
- Updated `CS50_6/Safeguard/pipeline/v2/__init__.py`.

### Completed

- Added explicit filtering to the last closed candle in the detection context.
- Added OHLC timestamp, numeric-value, and high-low validation.
- Added Wilder-style ATR with an expanding warm-up period.
- Added fractal swing candidates with versioned left and right windows.
- Recorded pivot occurrence and confirmation times separately.
- Added ATR-normalized minimum swing filtering.
- Collapsed consecutive same-side pivots to the more extreme candidate.
- Added HH, HL, LH, LL, equal-high, and equal-low classification.
- Added an evolving market regime based on the latest high and low structure labels.
- Added JSON-ready market-structure output for later API and chart adapters.

### Differences from V1

- A pivot is not treated as knowable on its occurrence candle.
- Every pivot records the later candle on which the right-side fractal confirms it.
- Trend structure is represented as a continuous sequence rather than a single
  regression or momentum label over a fixed lookback window.
- Equal levels are explicit instead of being forced into higher or lower labels.
- All calculations stop at the supplied last closed candle.

### Parameters introduced

- Parameter version: `market-structure-v2.0.0`
- Pivot left window: `3` candles
- Pivot right window: `3` candles
- ATR period: `14`
- Minimum alternating swing: `0.75 ATR`
- Equal-level tolerance: `0.10 ATR`

These are initial versioned defaults and have not been accepted as production
thresholds.

### Known limitations

- Consecutive same-side pivots remain provisional until an opposite swing qualifies.
- The current regime uses the latest same-side high and low labels; BOS and CHOCH
  events are deferred to the shared breakthrough engine.
- Naive input timestamps are interpreted as UTC until the data adapter provides an
  explicit exchange timezone contract.
- The engine currently requires canonical lowercase `time`, `high`, `low`, and
  `close` columns.
- No V2 pattern detector consumes the structure output yet.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 2: implement shared horizontal/sloped boundaries, closed-candle
  breakthrough, failed-breakthrough, and invalidation evidence.

## 2026-08-08: Batch 2 - Boundaries and breakthrough

### Objective

Implement shared horizontal and sloped boundaries plus causal, closed-candle
breakthrough evaluation for later V2 chart detectors.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/boundaries.py`.
- Updated `CS50_6/Safeguard/pipeline/v2/contracts.py`.
- Updated `CS50_6/Safeguard/pipeline/v2/config.py`.
- Updated `CS50_6/Safeguard/pipeline/v2/__init__.py`.

### Completed

- Added linear-regression boundaries with R-squared fit quality.
- Added median horizontal support, resistance, and neckline zones.
- Added ATR-normalized boundary deviation and zone rejection.
- Added explicit touch, wick test, weak close-through, confirmed breakthrough,
  and failed-breakthrough interactions.
- Required a closed candle to exceed the weak ATR threshold before confirmation.
- Added valid and strong breakthrough classifications.
- Added configurable rapid re-entry detection after a breakthrough.
- Added closed-candle invalidation evaluation with an ATR buffer.
- Preserved dynamic bullish and bearish breakthrough directions.

### Differences from V1

- A wick crossing is evidence of a test, not a confirmed breakthrough.
- A close marginally beyond a boundary is recorded separately from confirmation.
- Breakthrough distance is normalized by ATR instead of one fixed percentage for all
  markets and timeframes.
- A confirmed pattern can later be identified as a failed breakthrough.
- Horizontal boundaries are represented as zones with measured ATR tolerance.

### Parameters introduced

- Parameter version: `boundary-v2.0.0`
- Minimum sloped-line touches: `2`
- Minimum horizontal-zone touches: `3`
- Maximum horizontal-zone deviation: `0.35 ATR`
- Minimum confirmed breakthrough margin: `0.05 ATR`
- Strong breakthrough margin: `0.25 ATR`
- Failed-breakthrough lookahead: `3` candles
- Failure re-entry buffer: `0.05 ATR`

These values are initial versioned defaults and have not been accepted as production
thresholds.

### Known limitations

- Volume confirmation is not included yet.
- Boundary fitting currently uses ordinary least squares and does not yet provide a
  robust-regression option for outliers.
- Independent-touch spacing is the responsibility of each detector until a shared
  touch-clustering utility is added.
- Breakthrough retests after the rapid-failure window are not yet modelled.
- No pattern detector consumes the boundary engine yet.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 3: design and implement V2 Head and Shoulders and Inverse Head and
  Shoulders using causal pivots, pre-trend structure, neckline evidence, and
  closed-candle confirmation.

## 2026-08-08: Batch 2 correction - evaluated range

### Completed

- Corrected `evaluated_through_index` to report the candle actually reached by the
  breakthrough loop.
- Added an optional inclusive `search_end_index` so detectors can enforce a finite
  confirmation horizon.

### Tests

- No tests were requested or executed.

## 2026-08-08: Batch 3 - Head and Shoulders family

### Objective

Implement isolated V2 H&S detectors using causal pivots, structural pre-trend,
neckline evidence, closed-candle confirmation, and finite expiry.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/__init__.py`.
- Added `CS50_6/Safeguard/pipeline/v2/detectors/head_shoulders.py`.
- Added `docs/pattern_detection_v2/specs/head_and_shoulders.md`.
- Updated V2 boundary, configuration, and package exports.

### Completed

- Added bearish H&S and bullish Inverse H&S from one mirrored implementation.
- Required continuous structural pre-trend before the left shoulder.
- Required five alternating, causally confirmed pivots.
- Added ATR-normalized head prominence and shoulder similarity.
- Added time symmetry, leg width, total span, and neckline-slope constraints.
- Added finite 20-candle neckline confirmation horizon.
- Added awaiting, confirmed, failed-breakthrough, invalidated, and expired states.
- Added detector-level confidence breakdown and measured-move target evidence.
- Preserved V2 isolation; no V1 registration or production signal was changed.

### Parameters introduced

- Parameter version: `head-shoulders-v2.0.0`
- Pattern span: 8 to 120 candles
- Minimum leg width: 2 candles
- Minimum head prominence: 0.50 ATR
- Maximum shoulder difference: 0.60 ATR
- Maximum neckline slope: 0.15 ATR per candle
- Minimum time symmetry: 0.35
- Required preceding structure points: 4
- Maximum confirmation horizon: 20 candles
- Head invalidation buffer: 0.05 ATR

### Known limitations

- The structural pre-trend requirement is intentionally strict and may reduce recall.
- The neckline uses two-point linear fitting; robust multi-touch neckline fitting is
  deferred.
- Volume confirmation and retest confirmation are not yet included.
- V2 results are not persisted or exposed through the production API.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 4: design and implement Double Top, Double Bottom, Triple Top, and Triple
  Bottom using zone similarity, independent touches, and neckline confirmation.

## 2026-08-08: Batch 4 - Double and Triple Top/Bottom

### Objective

Implement repeated-extrema reversal patterns with ATR-normalized zones, structural
pre-trend, independent retracements, and closed-candle neckline confirmation.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/multiple_extrema.py`.
- Added `docs/pattern_detection_v2/specs/multiple_extrema.md`.
- Updated V2 detector exports and configuration.

### Completed

- Added Double Top, Double Bottom, Triple Top, and Triple Bottom detectors.
- Required causal alternating pivots and structural pre-trend alignment.
- Represented repeated extremes as ATR-normalized horizontal zones.
- Required independent retracement pivots and minimum leg spacing.
- Required minimum ATR retracement depth between repeated touches.
- Added horizontal double-pattern and sloped triple-pattern necklines.
- Added finite closed-candle confirmation, failed-breakthrough, invalidation, and
  expiry states.
- Added measured target and explainable detector confidence.
- Preserved V2 isolation; V1 registration and production signal remain unchanged.

### Parameters introduced

- Parameter version: `multiple-extrema-v2.0.0`
- Required preceding structure points: 4
- Minimum leg width: 2 candles
- Double minimum span: 6 candles
- Triple minimum span: 12 candles
- Maximum span: 160 candles
- Maximum extrema-zone deviation: 0.50 ATR
- Minimum retracement: 0.75 ATR
- Maximum neckline slope: 0.15 ATR per candle
- Minimum time symmetry: 0.30
- Maximum confirmation horizon: 20 candles
- Invalidation buffer: 0.05 ATR

### Known limitations

- Touch independence is currently represented by alternating pivots and minimum leg
  width; session-level or volatility-time clustering is not yet implemented.
- Double-pattern neckline quality has only one retracement point and therefore has
  no regression fit evidence.
- Volume, AOI, and retest confirmation are not included.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 5: implement high-priority closed-candle candlestick detectors, explicitly
  separating neutral structures, directional reversal context, and AOI-dependent
  rejection candles.

## 2026-08-08: Batch 5 - Candlestick detectors

### Objective

Implement closed-candle candlestick geometry while preserving structural pre-trend,
neutral direction, and AOI separation.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/candlesticks.py`.
- Added `docs/pattern_detection_v2/specs/candlesticks.md`.
- Updated V2 detector exports and configuration.

### Completed

- Added Bullish and Bearish Engulfing.
- Added Doji and Spinning Top as neutral patterns.
- Added Hammer, Inverted Hammer, and Shooting Star with structural context.
- Added Morning Star and Evening Star without cross-market gap requirements.
- Split Harami into explicit bullish and bearish detectors.
- Added contextual Bullish and Bearish Rejection Candle detection.
- Required Rejection Candle to receive an external zone rather than discovering AOI.
- Added ATR-normalized size filters and explainable candle geometry.
- Preserved V2 isolation; V1 registration and production signal remain unchanged.

### Parameters introduced

- Parameter version: `candlestick-v2.0.0`
- Minimum range: 0.10 ATR
- Minimum directional body: 0.20 ATR
- Strong body ratio: 0.55
- Small body ratio: 0.35
- Doji body ratio: 0.10
- Long shadow/body multiple: 2.00
- Opposite-shadow maximum: 0.15 of range
- Star penetration: 0.50
- Harami inner-body maximum: 0.60
- Required preceding structure points: 4

### Known limitations

- Rejection Candle depends on externally supplied zones; AOI discovery is deferred.
- Volume and next-candle follow-through are not part of the base detector.
- Naive timestamps continue to be interpreted as UTC.
- Statistical slope pre-trend is not yet included as secondary evidence.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 6: implement Ascending, Descending, and Symmetrical Triangles plus Rectangle,
  preserving neutral structures before closed-candle directional breakthrough.

## 2026-08-08: Batch 6 - Triangles and Rectangle

### Objective

Implement consolidation structures whose direction is determined by actual
closed-candle breakthrough rather than static registry metadata.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/consolidations.py`.
- Added `docs/pattern_detection_v2/specs/consolidations.md`.
- Updated V2 detector exports and configuration.

### Completed

- Added Ascending, Descending, and Symmetrical Triangle detectors.
- Added Rectangle as a neutral range structure.
- Required causal pivots, independent touches, span, containment, and boundary fit.
- Added ATR-normalized slope and contraction requirements.
- Evaluated upper bullish and lower bearish breakthrough independently.
- Preserved unexpected opposite-direction breakthroughs.
- Added failed-breakthrough and finite expiry behavior.
- Selected the best overlapping candidate for each structure endpoint.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Parameters introduced

- Parameter version: `consolidation-v2.0.0`
- Pivots: 6 to 10
- Minimum touches: 3 per side
- Pattern span: 12 to 160 candles
- Minimum leg width: 2 candles
- Flat slope: at most 0.03 ATR per candle
- Trending slope: at least 0.02 ATR per candle
- Maximum boundary error: 0.50 ATR
- Minimum triangle contraction: 0.20
- Minimum close containment: 0.80
- Rectangle height: 0.75 to 8.00 ATR
- Confirmation horizon: 20 candles

### Known limitations

- Ordinary least squares remains sensitive to outlier pivots.
- Apex timing and breakout-volume confirmation are not included.
- Rectangle support/resistance flips after breakout are deferred.
- Opposite-direction triangle breaks are recorded but not yet assigned a separate
  failure-pattern taxonomy.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 7: implement bullish and bearish Flag, bullish and bearish Pennant, and Cup
  and Handle using pole/continuation structure and directional close confirmation.

## 2026-08-08: Batch 7 - Continuation patterns

### Objective

Implement Flag, Pennant, and Cup and Handle with explicit impulse, consolidation,
and closed-candle continuation confirmation.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/flags_pennants.py`.
- Added `CS50_6/Safeguard/pipeline/v2/detectors/cup_handle.py`.
- Added `docs/pattern_detection_v2/specs/continuations.md`.
- Updated V2 configuration and detector exports.

### Completed

- Added dynamically bullish or bearish Flag detection.
- Added dynamically bullish or bearish Pennant detection.
- Added structural pre-trend and ATR-normalized pole requirements.
- Added consolidation width, slope, fit, contraction, and containment evidence.
- Preserved opposite-direction breaks as continuation failures.
- Added Cup and Handle with causal rim, bottom, handle, and rim breakthrough.
- Added finite confirmation, failed-breakthrough, invalidation, expiry, and targets.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Known limitations

- Pole detection currently uses one confirmed swing leg rather than a multi-leg
  impulse classifier.
- Flag and Pennant volume contraction is not included.
- Cup curvature is represented by pivot geometry, not a quadratic fit.
- Handle may later need a dedicated mini-channel quality score.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 8: implement Rising Wedge, Falling Wedge, Diamond Top, Diamond Bottom, and
  Megaphone with actual boundary-break direction and invalidation states.

## 2026-08-08: Batch 8 - Wedges, Diamonds, and Megaphone

### Objective

Implement converging, expand-then-contract, and expanding structures with actual
closed-candle boundary-break direction.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/wedges.py`.
- Added `CS50_6/Safeguard/pipeline/v2/detectors/diamonds_megaphone.py`.
- Added `docs/pattern_detection_v2/specs/complex_shapes.md`.
- Updated V2 configuration and detector exports.

### Completed

- Added Rising and Falling Wedge with structural pre-trend and contraction.
- Added Diamond Top and Diamond Bottom with expansion/contraction geometry.
- Added neutral Megaphone with dynamic upper/lower breakthrough direction.
- Preserved opposite-direction breaks as failed expected patterns.
- Added finite confirmation, failed breakthrough, expiry, and measured targets.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Known limitations

- Diamond geometry uses a seven-pivot structural approximation.
- Diamond left-side boundaries are validated through width expansion rather than
  returned as separate evidence objects.
- Volume confirmation and retest behavior are not included.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 9: implement Ascending and Descending Channel as market-state structures,
  separating channel existence, boundary tests, continuation, and breakout events.

## 2026-08-08: Batch 8 correction - Megaphone boundary quality

### Completed

- Added the missing `maximum_boundary_error_atr` gate to Megaphone upper and lower
  regression boundaries.

### Tests

- No tests were requested or executed.

## 2026-08-08: Batch 9 - Channels

### Objective

Implement Ascending and Descending Channel as persistent market-state structures,
with boundary interactions separated from channel existence.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/channels.py`.
- Added `docs/pattern_detection_v2/specs/channels.md`.
- Updated V2 configuration and detector exports.

### Completed

- Added Ascending and Descending Channel detection.
- Required structural pre-trend, causal pivots, parallel slopes, stable width,
  boundary fit, and close containment.
- Confirmed channel existence without requiring breakout.
- Added upper/lower tests, failed breakthroughs, upside breakout, and downside
  breakdown events.
- Ended the active channel state after a valid closed-candle boundary break.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Known limitations

- Boundary bounces are represented as tests; multi-candle bounce confirmation is
  deferred.
- Channel acceleration and curved channels are out of scope.
- Retests after a terminal breakout are not tracked.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 10: implement Gartley, Bat, Butterfly, Crab, Shark, and Cypher with causal
  pivot completion, PRZ evidence, reversal confirmation, and invalidation.

## 2026-08-08: Batch 10 - Harmonic patterns

### Objective

Implement six causal harmonic detectors while separating ratio-qualified structure,
Potential Reversal Zone, and actual closed-candle reversal confirmation.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/detectors/harmonics.py`.
- Added `docs/pattern_detection_v2/specs/harmonics.md`.
- Updated V2 contracts, configuration, and package exports.

### Completed

- Added Gartley, Bat, Butterfly, Crab, Cypher, and Shark detectors.
- Required five alternating, causally confirmed pivots.
- Added explicit versioned Fibonacci ratio gates and explainable ratio metadata.
- Added structured Potential Reversal Zone evidence.
- Separated ratio completion from closed-candle reversal confirmation.
- Added finite confirmation, invalidation, expiry, and measured target output.
- Tightened Butterfly and Crab CD ranges relative to the broad V1 settings.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Known limitations

- PRZ is currently one terminal-ratio zone rather than a multi-projection cluster.
- Shark compatibility semantics require domain validation.
- Volume, AOI confluence, and retest confirmation are not included.
- V2 outputs are not persisted or exposed through production APIs.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 11: implement the reusable Area of Interest engine for support/resistance,
  supply/demand, breakout-retest, and detector confluence evidence.

## 2026-08-08: Batch 11 - Area of Interest engine

### Objective

Create causal AOI evidence that can be consumed by pattern detectors without
turning the AOI itself into a trading signal.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/areas_of_interest.py`.
- Added `docs/pattern_detection_v2/specs/areas_of_interest.md`.
- Updated V2 configuration and package exports.

### Completed

- Added causal swing support and resistance clustering.
- Added base-candle plus displacement supply and demand zones.
- Added closed-breakout and closed-retest AOI flips.
- Added cross-source confluence zones while retaining component evidence.
- Added explicit creation time, evaluation range, strength, touches, source,
  invalidation, breakout, and retest evidence.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Known limitations

- Supply/demand uses compact base-candle geometry rather than multi-candle bases.
- Confluence currently merges pairs and may emit overlapping candidates.
- Session weighting, volume profile, order-book data, and zone decay are deferred.
- AOIs are not yet injected into individual pattern confidence scores.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Batch 12: connect AOI evidence to eligible V2 detectors as explicit context,
  without coupling it to final-signal aggregation.

## 2026-08-09: Batch 12 - Pattern-AOI Matcher

### Objective

Match detector-specific interaction areas to AOIs using causal, spatial,
directional, lifecycle, and evidence-dependency rules.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/pattern_aoi_matcher.py`.
- Added `docs/pattern_detection_v2/specs/pattern_aoi_matcher.md`.
- Updated V2 matcher configuration and package exports.

### Completed

- Added pattern-specific reversal, continuation, PRZ, candlestick, and breakout
  interaction areas.
- Added zone overlap, dual overlap ratios, and ATR-normalized proximity.
- Added aligned, conflicting, neutral, and not-applicable direction relations.
- Reconstructed AOI status at the pattern decision index.
- Rejected future AOIs and AOIs invalidated before the decision.
- Distinguished independent, contemporaneous, shared-pivot, pattern-derived, and
  future evidence.
- Prevented pattern-derived AOIs from strengthening their source pattern.
- Retained eligible and rejected matches with explicit reason codes.
- Preserved rich diagnostic output without creating Signal Candidate features.
- Preserved V2 isolation; V1 and production signals remain unchanged.

### Known limitations

- Interaction adapters currently use pattern family/type and shared V2 evidence;
  dedicated per-detector interaction contracts may replace them later.
- Retest interaction roles are reserved but not yet emitted by pattern detectors.
- Ranking quality is heuristic and exists only to cap diagnostic matches.
- AOI age is reported but does not yet apply type-specific decay.

### Tests

- No tests were requested or executed.

### Baseline comparison

- Not started. V1 remains unchanged and is still the production baseline.

### Next batch

- Discuss and design the compact `PatternSignalCandidateV2` projection before any
  implementation or aggregation work.

## 2026-08-09: Batch 13 - Pattern Signal Candidate

### Objective

Project each causal pattern occurrence and its AOI context into an independent,
rule-based candidate with direction, duration, confidence, lifecycle, and risk data.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/pattern_knowledge.py`.
- Added `CS50_6/Safeguard/pipeline/v2/pattern_knowledge_v2.json`.
- Added `CS50_6/Safeguard/pipeline/v2/pattern_signal_candidate.py`.
- Added candidate specification and customer-editable knowledge documentation.
- Updated V2 package exports.

### Completed

- Added a shared Candidate schema across all pattern families.
- Added stable occurrence IDs and explicit provisional, active, invalidated,
  expired, and suppressed lifecycle states.
- Replaced the legacy latest 3-5 pattern limit with candidate validity intervals.
- Added fixed-bar, formation-multiplier, and until-invalidation duration models.
- Added transparent structure, confirmation, AOI, trend, bonus, and penalty
  confidence components.
- Added AOI gate, primary AOI summary, risk references, reward/risk, freshness,
  source provenance, and version fields.
- Separated client financial requirements from engineering decisions and initial
  unvalidated assumptions.
- Preserved V2 isolation; no aggregation, backtest, API, or V1 signal was changed.

### Known limitations

- Duration and confidence profile values are initial assumptions.
- Calendar-aware 4h, one-session, and five-session mapping is deferred.
- Target reached is not tracked because execution/path simulation belongs to the
  future backtest layer.
- Top-down H4/D1/Weekly trend alignment is not yet projected into one candidate.

### Tests

- No tests were requested or executed.

### Next batch

- Design the horizon-aware, rule-based aggregation model using all candidates active
  at each rebalance timestamp, without a fixed recent-pattern count.

## 2026-08-09: Batch 14 - Rule-based aggregation engine

### Objective

Combine every distinct active Candidate using a transparent horizon-aware linear
rule while preserving evidence quantity, conflict, indecision, and AOI actionability.

### Files added or changed

- Added `CS50_6/Safeguard/pipeline/v2/rule_based_aggregation.py`.
- Added `CS50_6/Safeguard/pipeline/v2/aggregation_rules_v2.json`.
- Added `docs/pattern_detection_v2/specs/rule_based_aggregation.md`.
- Updated V2 package exports.

### Completed

- Added lifecycle, as-of-time, direction, and horizon filtering.
- Added direct linear contribution from every distinct active Candidate.
- Explicitly disabled financial evidence clustering and client-priority weighting.
- Added exact candidate-ID deduplication only.
- Added bullish support, bearish support, gross evidence, normalized direction,
  conflict ratio, indecision strength, and evidence strength.
- Added analytical direction separated from AOI-gated actionability and abstention.
- Added editable 4h, one-session, and five-session horizon defaults.
- Preserved full contribution and exclusion audit evidence.
- Preserved V2 isolation; V1, APIs, portfolio execution, and backtests are unchanged.

### Known limitations

- Correlated but distinct patterns intentionally count separately in this baseline.
- Horizon defaults are source-bar approximations rather than exchange-calendar time.
- Thresholds and evidence saturation are unvalidated initial assumptions.
- Multi-timeframe top-down trend combination is deferred.

### Tests

- No tests were requested or executed.

### Next batch

- Design the event-driven, exchange-calendar-aware backtest that evaluates the 4h,
  one-session, and five-session aggregation outputs under explicit execution costs.

## 2026-08-09: Batch 15 - V1/V2 pattern-signal backtest

### Completed

- Added immutable yfinance snapshots and per-horizon availability audit.
- Added next-open 4h, one-session, and five-session forward-return labels.
- Added rolling as-of V1 production-signal and V2 aggregation adapters.
- Added all-universe and active-only Spearman/Pearson IC.
- Added Top-10 long-only and Top/Bottom-10 long-short portfolio simulations.
- Added drift-aware double-sided turnover and 10 bps per traded notional.
- Added reproducible manifests, signal files, period files, metrics, and report output.
- Kept risk controls, stop-loss, take-profit, APIs, V1, and production signals unchanged.

## 2026-08-12 - Temporary single-asset raw-score product adapter

- Added an all-horizon product contract for 4h, 1d, 5d and 10d V2 evidence.
- Kept the frozen component weights at 1/6, 1/6, 1/3 and 1/3.
- Exposed an uncalibrated 0-100 composite where 50 is neutral.
- Added explicit API metadata that the score is not a probability or cross-sectional percentile.
- Returned the V2 candidates actually used by aggregation to the live frontend response.
- Updated the frontend headline and horizon cards to use `/100` rather than percent notation.
- Preserved legacy database patterns, chart images and AOI display scope.

## 2026-08-12 - LightGBM production inference bundle

- Added reproducible bundle generation from cached V2 feature panels.
- Trained separate latest-rolling LightGBM boosters for 4h, 1d, 5d and 10d targets.
- Stored selected feature names and training support in a versioned manifest.
- Switched this branch's default product engine from rulebase to LightGBM.
- Added Unicode-safe Windows model save/load handling.
- Kept the output explicitly uncalibrated and single-asset only.
