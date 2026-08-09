# Area of Interest V2 Specification

## Purpose

AOI is contextual evidence, not a standalone buy or sell signal. It describes a
price zone where a pattern reaction may be more meaningful.

## Evidence layers

### Swing support and resistance

- Cluster causal pivots of the same kind within 0.50 ATR.
- Require at least two touches separated by at least three candles.
- Add 0.10 ATR padding around the observed pivot-price range.

### Supply and demand

- Require a base candle no larger than 0.80 ATR.
- Require at least 1.50 ATR displacement within the following three closed candles.
- Demand spans the base low to the top of its body.
- Supply spans the bottom of the base body to its high.

### Breakout and retest

- Require a closed breakout at least 0.05 ATR beyond a swing zone.
- Require a retest within ten closed candles.
- The retest must intersect the zone within 0.15 ATR and close on the breakout side.

### Confluence

- Preserve every component AOI separately.
- Add a confluence AOI when active zones from different sources overlap.
- Conflicting bullish and bearish components produce a neutral confluence zone.

## Causality and invalidation

- Swing zones exist only after the final required pivot has been confirmed.
- Supply/demand zones exist only after displacement has closed.
- Breakout-retest zones exist only after the retest candle has closed.
- Directional AOIs are invalidated by a close 0.10 ATR through their far side.

All thresholds are initial versioned hypotheses. AOI output remains isolated from
the V1 pipeline, production APIs, and final-signal aggregation.
