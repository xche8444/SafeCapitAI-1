# Pattern Detection V2 Roadmap

## Objective

Add a second pattern-detection implementation to the existing SafeCapitAI
architecture without replacing the frontend, backend, database, APIs, scheduler,
or the current detectors.

The current implementation remains available as `v1` for baseline comparison.
The new implementation is developed as `v2` and must be evaluated on identical
closed-candle market data.

Signal aggregation is explicitly out of scope until the individual detectors and
their shared market-structure components have been designed and validated.

## Core distinctions

- `structure_detected`: the geometric pattern exists.
- `confirmed`: the pattern-specific closed-candle confirmation has occurred.
- `tradable`: a later decision layer has accepted trend, AOI, entry, and risk rules.

Pattern detectors must not use `tradable` as a synonym for `confirmed`.

## Shared foundations

The following components should be shared by all V2 detectors rather than being
implemented independently in every pattern file.

1. Closed-candle filter
2. Causal pivot confirmation
3. ATR-normalized ZigZag or fractal swing extraction
4. Continuous HH, HL, LH, and LL market-structure classification
5. Trend leg and regime representation
6. Trend-line and horizontal-zone fitting
7. Closed-candle breakout and breakdown evaluation
8. False-breakout and invalidation tracking
9. Pattern identity and overlap deduplication
10. Explainable confidence breakdown

## Development batches

### Batch 0: V2 contracts and shared structure design

- Define the V2 `PatternResult` contract.
- Define pivot and swing confirmation timestamps.
- Define `forming`, `structure_detected`, `awaiting_confirmation`, `confirmed`,
  `failed_breakout`, `invalidated`, and `expired` states.
- Define the closed-candle input rule.
- Define versioned parameter configuration.
- Define V1 versus V2 comparison output.

### Batch 1: Swing and continuous market structure

- Implement stable swing-high and swing-low extraction.
- Separate pivot occurrence time from pivot confirmation time.
- Label continuous HH, HL, LH, and LL sequences.
- Detect trend legs and sideways/ambiguous structure.
- Expose structure without generating an investment signal.

### Batch 2: Shared boundary and breakthrough engine

- Fit horizontal levels and sloped boundaries.
- Distinguish wick tests from close breakouts.
- Normalize breakout margin by ATR.
- Record breakout direction, level, candle, and confirmation time.
- Detect failed breakouts and pattern invalidation.

### Batch 3: Head and Shoulders family

- Head and Shoulders
- Inverse Head and Shoulders
- Require the expected pre-trend.
- Separate shoulder completion from neckline confirmation.
- Return pivots, neckline, breakout, invalidation, and measured target evidence.

### Batch 4: Double and Triple structures

- Double Top
- Double Bottom
- Triple Top
- Triple Bottom
- Use zone-based peak/trough similarity and independent-touch spacing.
- Require neckline confirmation for directional output.

### Batch 5: High-priority candlestick patterns

- Bullish Engulfing
- Bearish Engulfing
- Doji
- Shooting Star
- Evening Star
- Hammer
- Inverted Hammer
- Morning Star
- Spinning Top
- Bullish Harami
- Bearish Harami
- Rejection Candle

### Batch 6: Triangles and consolidation breakouts

- Ascending Triangle
- Descending Triangle
- Symmetrical Triangle
- Rectangle
- Preserve neutral structure before breakout.
- Derive direction from the actual closed-candle breakout.

### Batch 7: Continuation patterns

- Bullish and Bearish Flag
- Bullish and Bearish Pennant
- Cup and Handle
- Preserve detector direction through the complete pipeline.

### Batch 8: Wedges, Diamonds, and Megaphone

- Rising Wedge
- Falling Wedge
- Diamond Top
- Diamond Bottom
- Megaphone

### Batch 9: Channels

- Ascending Channel
- Descending Channel
- Separate channel existence, boundary tests, continuation, and breakout events.

### Batch 10: Harmonic patterns

- Gartley
- Bat
- Butterfly
- Crab
- Shark
- Cypher
- Add PRZ representation, causal D-point completion, reversal confirmation,
  invalidation, and ratio-error confidence.

### Batch 11: Area of Interest engine

- Build AOI zones from confirmed market structure and repeated price interaction.
- Use Daily AOI as the primary reference and expose Weekly AOI.
- Require at least three independent touches.
- Associate zones with HH-HL or LH-LL structure legs.
- Define active, tested, broken, flipped, and expired zone states.
- Define asset-specific width units instead of applying Forex pips to every market.
- Keep AOI separate from pattern existence and attach it as contextual evidence.

### Batch 12: Detector evaluation

- Run V1 and V2 on identical closed-candle data.
- Evaluate Crypto, Forex, and Equities.
- Evaluate trending, range-bound, and high-volatility conditions.
- Use multiple timeframes and at least 1,000 labelled cases.
- Report precision, recall, false-positive rate, direction accuracy, confirmation
  delay, stability, and processing time.
- Include out-of-sample and forward-testing results.

## Deferred work

The following work begins only after detector-level evaluation is complete.

- Pattern-chain aggregation
- Pattern-family weighting
- Multi-timeframe final signal
- News, social, and fundamental aggregation
- Entry, stop-loss, and take-profit decision engine
- Portfolio backtesting and execution assumptions

## Acceptance rule

A V2 detector may replace or supplement its V1 equivalent only when it improves
predefined detector metrics on the same dataset without increasing the false-signal
rate, and the result remains stable across assets, regimes, and timeframes.
