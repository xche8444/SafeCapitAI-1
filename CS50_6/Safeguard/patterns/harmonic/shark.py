"""
shark.py  —  Shark harmonic pattern detector (optimized for 1-hour candlesticks)

Structure: O(high/low) → X(low/high) → A(high/low) → B(low/high, breaks through X) → C(high/low, retraces to 88.6% of OX)

Core ratios:
    XB / XA  ∈ [1.13, 1.618]   B's extension beyond X (core)
    OC / OX  ≈ 0.886            C's retracement of the full OX leg (core)

Output schema unified with other patterns:
    d_time = signal_time (price confirmation moment)
    d_price = c_price (price at Point C, i.e. Shark's PRZ)
    Shark-specific fields (o_time/c_time etc.) are also retained
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
import pandas as pd
import numpy as np

from detect.pivots import Pivot, find_pivots, standardize_ohlc


@dataclass
class SharkConfig:
    pivot_left:         int   = 3
    pivot_right:        int   = 3
    min_swing_pct:      float = 0.003

    xb_xa_lo:           float = 1.13
    xb_xa_hi:           float = 1.618
    oc_ox_target:       float = 0.886
    oc_ox_tol:          float = 0.06

    reversal_lookahead: int   = 10    # 1h bars: wait 10 bars (≈ 1.5 days)
    reversal_buffer:    float = 0.002

    min_span_bars:      int   = 20
    max_span_bars:      int   = 600


def _confidence(xb_xa, oc_ox, cfg: SharkConfig) -> float:
    def cls(v, target, span):
        return max(0.0, 1.0 - abs(v - target) / max(span, 1e-9))
    xb_mid = (cfg.xb_xa_lo + cfg.xb_xa_hi) / 2
    scores = [
        cls(oc_ox, cfg.oc_ox_target, 0.12) * 0.60,
        cls(xb_xa, xb_mid,           0.25) * 0.40,
    ]
    return round(min(1.0, sum(scores)), 4)


def _validate_ratios(o: Pivot, x: Pivot, a: Pivot, b: Pivot, c: Pivot,
                     cfg: SharkConfig) -> Optional[dict]:
    kinds = "".join(p.kind for p in [o, x, a, b, c])
    if kinds == "HLHLH":
        direction = "bullish"
        if b.price >= o.price:
            return None
        if not (x.price < c.price < o.price):
            return None
        ox = o.price - x.price
        xa = a.price - x.price
        xb = x.price - b.price
        oc = o.price - c.price
    elif kinds == "LHLHL":
        direction = "bearish"
        if b.price <= o.price:
            return None
        if not (x.price > c.price > o.price):
            return None
        ox = x.price - o.price
        xa = x.price - a.price
        xb = b.price - x.price
        oc = c.price - o.price
    else:
        return None

    if min(ox, xa, xb, oc) <= 0:
        return None

    xb_xa = xb / xa
    oc_ox = oc / ox

    ok = (
        cfg.xb_xa_lo <= xb_xa <= cfg.xb_xa_hi
        and abs(oc_ox - cfg.oc_ox_target) <= cfg.oc_ox_tol
    )
    if not ok:
        return None

    return {
        "direction": direction,
        "xb_xa": round(xb_xa, 6),
        "oc_ox": round(oc_ox, 6),
        "confidence": _confidence(xb_xa, oc_ox, cfg),
    }


def detect(df: pd.DataFrame, cfg: SharkConfig = None) -> pd.DataFrame:
    if cfg is None:
        cfg = SharkConfig()
    data = standardize_ohlc(df)
    rows = []

    for ticker, g in data.groupby("ticker", sort=False):
        g = g.reset_index(drop=True)
        closes = g["close"].values
        pivots = find_pivots(g, left=cfg.pivot_left, right=cfg.pivot_right,
                             min_swing_pct=cfg.min_swing_pct)
        if len(pivots) < 5:
            continue

        seen_signal = set()
        for i in range(len(pivots) - 4):
            o_p, x_p, a_p, b_p, c_p = pivots[i:i + 5]
            span = c_p.idx - o_p.idx
            if not (cfg.min_span_bars <= span <= cfg.max_span_bars):
                continue

            ratios = _validate_ratios(o_p, x_p, a_p, b_p, c_p, cfg)
            if ratios is None:
                continue

            # Wait for price reversal confirmation after Point C
            c_idx = c_p.idx
            search_end = min(len(g), c_idx + cfg.reversal_lookahead + 1)
            signal_idx = None

            if ratios["direction"] == "bullish":
                c_ref = max(float(g.at[c_idx, "high"]),
                            float(g.at[c_idx, "close"]),
                            float(g.at[c_idx, "open"]))
                for j in range(c_idx + 1, search_end):
                    if closes[j] > c_ref * (1.0 + cfg.reversal_buffer):
                        signal_idx = j
                        break
            else:
                c_ref = min(float(g.at[c_idx, "low"]),
                            float(g.at[c_idx, "close"]),
                            float(g.at[c_idx, "open"]))
                for j in range(c_idx + 1, search_end):
                    if closes[j] < c_ref * (1.0 - cfg.reversal_buffer):
                        signal_idx = j
                        break

            if signal_idx is None or signal_idx in seen_signal:
                continue
            seen_signal.add(signal_idx)

            rows.append({
                "ticker": str(ticker),
                "direction": ratios["direction"],
                # Shark-specific pivot points (O,X,A,B,C)
                "o_idx": o_p.idx, "x_idx": x_p.idx, "a_idx": a_p.idx,
                "b_idx": b_p.idx, "c_idx": c_p.idx,
                "o_time": o_p.ts, "x_time": x_p.ts, "a_time": a_p.ts,
                "b_time": b_p.ts, "c_time": c_p.ts,
                "o_price": o_p.price, "x_price": x_p.price, "a_price": a_p.price,
                "b_price": b_p.price, "c_price": c_p.price,
                # ── Unified schema fields ──────────────────────────────────────
                # d_time / d_price are mapped to the reversal confirmation point (signal), aligned with other patterns
                "d_time":  g.at[signal_idx, "time"],    # Reversal confirmation timestamp
                "d_price": float(closes[signal_idx]),   # Close price at confirmation
                # ─────────────────────────────────────────────────────────
                "xb_xa":    ratios["xb_xa"],
                "oc_ox":    ratios["oc_ox"],
                "confidence": ratios["confidence"],
            })

    cols = ["ticker", "direction",
            "o_idx", "x_idx", "a_idx", "b_idx", "c_idx",
            "o_time", "x_time", "a_time", "b_time", "c_time",
            "o_price", "x_price", "a_price", "b_price", "c_price",
            "d_time", "d_price",   # unified schema
            "xb_xa", "oc_ox", "confidence"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return (pd.DataFrame(rows, columns=cols)
            .sort_values(["ticker", "d_time", "confidence"], ascending=[True, True, False])
            .reset_index(drop=True))
