# Chart Pattern Recognition Module — Technical Specifications
## Safeguard AI

---

## 1. Module Purpose and Core Philosophy

This module **does not generate standalone pattern signals**. Its purpose is to **evaluate multiple consecutive technical structures together** and output a meaningful market context interpretation.

Core direction: replace subjective visual judgement with quantifiable rules and data validation, rather than relying on AI black-box models.  
At the pattern recognition stage, **rule-based methods are the primary approach**.

---

## 2. System Parameters

| Parameter | Value |
|---|---|
| Primary timeframe | 1 hour (1H) |
| Additional timeframes (as implemented) | 1 day (1D), 1 week (1WK) |
| Pattern analysis window | Most recent consecutive **5** detected patterns (per timeframe) |
| Output format | Written text commentary (not a chart signal) |
| Output result | Positive / Neutral / Negative |

**Why 1H as the primary timeframe + most recent 5 patterns:**
- Analysing all historical patterns introduces significant noise; older patterns tend to lose relevance as market conditions change
- The 1H timeframe produces stable and actionable results for short-term context
- Recently clustered patterns better reflect current market behaviour
- 1D / 1WK were added in implementation to provide longer-horizon context alongside the 1H signal

> "Most recent consecutive 5 patterns" means the system focuses on the 5 most recently formed patterns and analyses their sequential structure (e.g. alternating bull/bear signals, changes in intensity) to derive a composite technical context — it does not mean the system can only process 5 patterns.

---

## 3. Output Logic

Each of the most recent 5 patterns is individually analysed for:
- **Direction** (bullish / bearish / neutral)
- **Structural strength**

These are combined into a single composite context verdict.

**Example:** If most of the last 5 patterns show weak or bearish structures → output: `"Negative technical context"`

The output will:
- Be passed to the **system communication layer** as written technical commentary
- Be evaluated jointly with other modules (anti-manipulation, fundamentals, psychological risk, social data, etc.)
- Contribute to Safeguard's **final risk and context score**

> This module does not make independent decisions, but is a key component of Safeguard's overall decision architecture. The output format remains open to evolution; the goal is to produce the most accurate context conclusion.

---

## 4. Detection Formulas — Candlestick Indicators

Pattern detection is based on proportional rules for candlestick body and shadows.

```
Body          = |close - open|
Upper shadow  = high - max(open, close)
Lower shadow  = min(open, close) - low
```

**Example rule:** small body + long lower shadow → Hammer / Pin Bar candidate signal

> Note: Thresholds and ratios shown are indicative; they will be continuously calibrated and updated with data.

---

## 5. Architecture Design — Modular

A modular architecture is used so that multiple patterns can be analysed through a unified core logic.

**Layer structure:**
- **Trend detection layer** — exists independently; shared by all patterns
- **Pattern logic layer** — each pattern defines its own shape rules
- **Pre/post trend layer** — measures trend behaviour before and after the pattern

**Adding a new pattern requires only:**
1. Define the shape rules for that pattern
2. Define the expected trend behaviour before and after the pattern

**Detection method:** Uses a **sliding window** to scan time-series data, systematically detecting patterns across different stock datasets.

---

## 6. Trend Context Function Descriptions

### Prior Trend Detection (`detect/before.py`)
```python
def higher_high(df, i, swing_window=3):
    # Returns True if the price structure before bar i shows higher highs

def lower_low(df, i, swing_window=3):
    # Returns True if the price structure before bar i shows lower lows
```

### Post-Pattern Trend Confirmation (`detect/after.py`)
```python
def higher_high(df, i, swing_window=3):
    # Returns True if a higher high appears after bar i

def lower_low(df, i, swing_window=3):
    # Returns True if a lower low appears after bar i
```

### Momentum (`detect/momentum.py`)
```python
def bullish(df, i):
    # close > MA20 at bar i+1 → bullish

def bearish(df, i):
    # close < MA20 at bar i → bearish
```

### Trend Strength (`detect/slope.py`) — uses linear regression
```python
def up(df, i, length=20):
    # Linear regression slope of the next 20 bars > 0

def down(df, i, length=20):
    # Linear regression slope of the prior 20 bars < 0
```

---

## 7. Pattern Coverage — 36 Total

### Classic Chart Patterns (20)
| # | Pattern Name |
|---|---|
| 1 | Head & Shoulders |
| 2 | Inverse Head & Shoulders |
| 3 | Double Top |
| 4 | Double Bottom |
| 5 | Triple Top |
| 6 | Triple Bottom |
| 7 | Ascending Triangle |
| 8 | Descending Triangle |
| 9 | Symmetrical Triangle |
| 10 | Flag |
| 11 | Pennant |
| 12 | Cup & Handle |
| 13 | Ascending Channel |
| 14 | Descending Channel |
| 15 | Diamond Top |
| 16 | Diamond Bottom |
| 17 | Megaphone / Broadening Formation |
| 18 | Rectangle / Range |
| 19 | Rising Wedge |
| 20 | Falling Wedge |

### Candlestick Patterns (10)
| # | Pattern Name |
|---|---|
| 1 | Doji |
| 2 | Hammer |
| 3 | Inverted Hammer |
| 4 | Shooting Star |
| 5 | Bullish Engulfing |
| 6 | Bearish Engulfing |
| 7 | Morning Star |
| 8 | Evening Star |
| 9 | Harami |
| 10 | Spinning Top |

### Harmonic Patterns (6) — based on strict Fibonacci ratios
| # | Pattern Name |
|---|---|
| 1 | Gartley |
| 2 | Bat |
| 3 | Butterfly |
| 4 | Crab |
| 5 | Shark |
| 6 | Cypher |

> Harmonic pattern recognition is primarily based on strict Fibonacci ratio constraints; parameter thresholds are difficult to standardise and require continuous calibration.

---

## 8. Pattern Detection Example Code

### Hammer
```python
def is_hammer(open, high, low, close):
    # Bullish candle (close > open)
    # Lower shadow >= 2x body
    # Upper shadow <= 0.3x body
    # Body / total range <= 0.4
    # Prerequisite: a downtrend exists before the pattern (lower_low + slope.down)
    # Confirmation: an uptrend appears after (higher_high + slope.up)
```

### Bearish Engulfing
```python
def is_bearish_engulfing(prev_open, prev_close, curr_open, curr_close):
    # Previous bar is a bullish candle
    # Current bar is a bearish candle
    # Current body completely engulfs the previous bar's body
```

### Morning Star (three-bar combination)
```python
def is_morning_star(c1, c2, c3):
    # c1: large-body bearish candle
    # c2: small body (indecision)
    # c3: bullish candle; close above the midpoint of c1
    # Prerequisite: a downtrend exists before c1
    # Confirmation: an uptrend appears after c3
```

---

## 9. Validation Methods (client-confirmed)

A **dual validation strategy** is used to verify pattern detection accuracy; both methods must be cross-compared — consistent results indicate reliable recognition logic:

**1. Visual comparison**  
Compare detection results visually against standard pattern diagrams.

**2. Formula/label comparison**  
Cross-validate detection results against recognition labels from established external libraries (e.g. TA-Lib) or third-party tools.

> A single validation method should not be relied upon in isolation; if different methods yield inconsistent results, review and adjust the rule design.

---

## 10. Frontend Display Requirements (client-confirmed)

- Users can select different time ranges (e.g. 1 week, 1 month) **within the same chart interface**
- All patterns identified within the selected time range are **displayed together on the same candlestick chart**
- The backend must support flexible queries returning all pattern data within a specified time window
- The interface simultaneously displays the composite technical context conclusion and text commentary derived from the most recent 5 patterns

---

## 11. Data Sources

- **Market data:** Yahoo Finance public OHLCV across 1H / 1D / 1WK timeframes
- **News & social:** NewsAPI, Finnhub, Alpha Vantage, Reddit, StockTwits, X (Twitter)
- **Fundamentals:** SEC EDGAR, FRED
- **Database:** Neon cloud PostgreSQL (neon.tech); team-shared instance

---

## 12. System Integration Notes

- Output passed to the **System Communication Layer**
- Evaluated jointly with: anti-manipulation module, fundamentals module, psychological risk module, social data module
- Contributes to the final risk and context score
- Does not independently generate buy/sell decisions

---

> For backend / frontend startup instructions, see the **Getting Started** section in the project [README](../README.md).
