"""
cypher.py  —  Cypher harmonic pattern detector (optimized for 1-hour candlesticks)

Point D is the 78.6% retracement of the full XC leg (not XA!), which is what makes Cypher unique.

Core ratios:
    AB / XA   ∈ [0.382, 0.618]
    XC / XA   ∈ [1.272, 1.414]
    CD / XC   ≈ 0.786          denominator is the full XC leg
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
import pandas as pd

from detect.pivots import Pivot, find_pivots, standardize_ohlc


@dataclass
class CypherConfig:
    pivot_left:    int   = 3
    pivot_right:   int   = 3
    min_swing_pct: float = 0.003

    ab_xa_lo:      float = 0.382
    ab_xa_hi:      float = 0.618
    xc_xa_lo:      float = 1.272
    xc_xa_hi:      float = 1.414
    cd_xc_target:  float = 0.786
    cd_xc_tol:     float = 0.05

    min_span_bars: int   = 20
    max_span_bars: int   = 600


def _confidence(ab_xa, xc_xa, cd_xc, cfg: CypherConfig) -> float:
    def cls(v, target, span):
        return max(0.0, 1.0 - abs(v - target) / max(span, 1e-9))
    xc_mid = (cfg.xc_xa_lo + cfg.xc_xa_hi) / 2
    scores = [
        cls(cd_xc, cfg.cd_xc_target, 0.10) * 0.45,
        cls(xc_xa, xc_mid,           0.15) * 0.30,
        cls(ab_xa, 0.50,             0.24) * 0.25,
    ]
    return round(min(1.0, sum(scores)), 4)


def _validate(seq: List[Pivot], cfg: CypherConfig, ticker: str) -> Optional[dict]:
    if len(seq) != 5:
        return None
    x, a, b, c, d = seq
    if not (x.idx < a.idx < b.idx < c.idx < d.idx):
        return None
    span = d.idx - x.idx
    if not (cfg.min_span_bars <= span <= cfg.max_span_bars):
        return None

    kinds = "".join(p.kind for p in seq)
    if kinds == "LHLHL":
        direction = "bullish"
        if c.price <= a.price:           # C must be above A (extension)
            return None
        if not (x.price < b.price < a.price):
            return None
        if not (x.price < d.price < c.price):
            return None
        xa      = a.price - x.price
        ab      = a.price - b.price
        xc      = c.price - x.price
        cd_move = c.price - d.price
    elif kinds == "HLHLH":
        direction = "bearish"
        if c.price >= a.price:
            return None
        if not (x.price > b.price > a.price):
            return None
        if not (x.price > d.price > c.price):
            return None
        xa      = x.price - a.price
        ab      = b.price - a.price
        xc      = x.price - c.price
        cd_move = d.price - c.price
    else:
        return None

    if min(xa, ab, xc, cd_move) <= 0:
        return None

    ab_xa = ab / xa
    xc_xa = xc / xa
    cd_xc = cd_move / xc   # D's retracement ratio relative to the full XC leg

    ok = (
        cfg.ab_xa_lo <= ab_xa <= cfg.ab_xa_hi
        and cfg.xc_xa_lo <= xc_xa <= cfg.xc_xa_hi
        and abs(cd_xc - cfg.cd_xc_target) <= cfg.cd_xc_tol
    )
    if not ok:
        return None

    return {
        "ticker": ticker, "direction": direction,
        "x_idx": x.idx, "a_idx": a.idx, "b_idx": b.idx, "c_idx": c.idx, "d_idx": d.idx,
        "x_time": x.ts, "a_time": a.ts, "b_time": b.ts, "c_time": c.ts, "d_time": d.ts,
        "x_price": x.price, "a_price": a.price, "b_price": b.price,
        "c_price": c.price, "d_price": d.price,
        "ab_xa":  round(ab_xa, 6),
        "xc_xa":  round(xc_xa, 6),
        "cd_xc":  round(cd_xc, 6),
        "confidence": _confidence(ab_xa, xc_xa, cd_xc, cfg),
    }


def detect(df: pd.DataFrame, cfg: CypherConfig = None) -> pd.DataFrame:
    if cfg is None:
        cfg = CypherConfig()
    data = standardize_ohlc(df)
    rows = []
    for ticker, g in data.groupby("ticker", sort=False):
        g = g.reset_index(drop=True)
        pivots = find_pivots(g, left=cfg.pivot_left, right=cfg.pivot_right,
                             min_swing_pct=cfg.min_swing_pct)
        if len(pivots) < 5:
            continue
        seen_d = set()
        for i in range(len(pivots) - 4):
            res = _validate(pivots[i:i + 5], cfg, str(ticker))
            if res and res["d_idx"] not in seen_d:
                seen_d.add(res["d_idx"])
                rows.append(res)

    cols = ["ticker", "direction",
            "x_idx", "a_idx", "b_idx", "c_idx", "d_idx",
            "x_time", "a_time", "b_time", "c_time", "d_time",
            "x_price", "a_price", "b_price", "c_price", "d_price",
            "ab_xa", "xc_xa", "cd_xc", "confidence"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return (pd.DataFrame(rows, columns=cols)
            .sort_values(["ticker", "d_time", "confidence"], ascending=[True, True, False])
            .reset_index(drop=True))
