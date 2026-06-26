"""
gartley.py  —  Gartley harmonic pattern detector
================================================================
Default parameter values optimized for 1-hour candlesticks (US equities).
Approximately 7 bars per day: 20 bars ≈ 3 days, 100 bars ≈ 2 weeks, 600 bars ≈ 12 weeks.

Pattern structure (bullish example):
    X(low) → A(high) → B(low) → C(high) → D(low)
    D is the Potential Reversal Zone (PRZ); price is expected to bounce upward from here.

Core ratio rules:
    AB / XA  ≈ 0.618
    BC / AB  ∈ [0.382, 0.886]
    CD / BC  ∈ [1.272, 1.618]
    AD / XA  ≈ 0.786
================================================================
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List
import numpy as np
import pandas as pd

from detect.pivots import Pivot, find_pivots, standardize_ohlc


@dataclass
class GartleyConfig:
    pivot_left:    int   = 3      # Use 3 for 1h bars (≈ half a day) instead of 2
    pivot_right:   int   = 3
    min_swing_pct: float = 0.003

    ab_xa_target:  float = 0.618
    ab_xa_tol:     float = 0.05
    bc_ab_lo:      float = 0.382
    bc_ab_hi:      float = 0.886
    cd_bc_lo:      float = 1.272
    cd_bc_hi:      float = 1.618
    ad_xa_target:  float = 0.786
    ad_xa_tol:     float = 0.05
    symmetry_tol:  float = 0.30

    min_span_bars: int   = 20     # ≈ 3 days on 1h bars
    max_span_bars: int   = 600    # ≈ 12 weeks on 1h bars


def _confidence(ab_xa, bc_ab, cd_bc, ad_xa, symmetry, ab_xa_target, ad_xa_target):
    def cls(v, target, span):
        return max(0.0, 1.0 - abs(v - target) / max(span, 1e-9))
    scores = [
        cls(ab_xa,    ab_xa_target, 0.10) * 0.30,
        cls(ad_xa,    ad_xa_target, 0.10) * 0.35,
        cls(symmetry, 1.0,          0.20) * 0.20,
        cls(bc_ab,    0.634,        0.50) * 0.10,
        cls(cd_bc,    1.414,        0.35) * 0.05,
    ]
    return round(min(1.0, sum(scores)), 4)


def _validate(seq: List[Pivot], cfg: GartleyConfig, ticker: str):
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
        if not (x.price < b.price < a.price and b.price < c.price < a.price
                and x.price < d.price < c.price):
            return None
        xa = a.price - x.price
        ab = a.price - b.price
        bc = c.price - b.price
        cd = c.price - d.price
        ad = a.price - d.price
    elif kinds == "HLHLH":
        direction = "bearish"
        if not (x.price > b.price > a.price and a.price < c.price < b.price
                and c.price < d.price < x.price):
            return None
        xa = x.price - a.price
        ab = b.price - a.price
        bc = b.price - c.price
        cd = d.price - c.price
        ad = d.price - a.price
    else:
        return None

    if min(xa, ab, bc, cd, ad) <= 0:
        return None

    ab_xa    = ab / xa
    bc_ab    = bc / ab
    cd_bc    = cd / bc
    ad_xa    = ad / xa
    symmetry = cd / ab

    ok = (
        abs(ab_xa - cfg.ab_xa_target) <= cfg.ab_xa_tol
        and cfg.bc_ab_lo <= bc_ab <= cfg.bc_ab_hi
        and cfg.cd_bc_lo <= cd_bc <= cfg.cd_bc_hi
        and abs(ad_xa - cfg.ad_xa_target) <= cfg.ad_xa_tol
    )
    if not ok:
        return None

    return {
        "ticker": ticker, "direction": direction,
        "x_idx": x.idx, "a_idx": a.idx, "b_idx": b.idx, "c_idx": c.idx, "d_idx": d.idx,
        "x_time": x.ts, "a_time": a.ts, "b_time": b.ts, "c_time": c.ts, "d_time": d.ts,
        "x_price": x.price, "a_price": a.price, "b_price": b.price,
        "c_price": c.price, "d_price": d.price,
        "ab_xa":    round(ab_xa, 6),
        "bc_ab":    round(bc_ab, 6),
        "cd_bc":    round(cd_bc, 6),
        "ad_xa":    round(ad_xa, 6),
        "symmetry": round(symmetry, 6),
        "confidence": _confidence(ab_xa, bc_ab, cd_bc, ad_xa, symmetry,
                                  cfg.ab_xa_target, cfg.ad_xa_target),
    }


def detect(df: pd.DataFrame, cfg: GartleyConfig = None) -> pd.DataFrame:
    if cfg is None:
        cfg = GartleyConfig()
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
            "ab_xa", "bc_ab", "cd_bc", "ad_xa", "symmetry", "confidence"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return (pd.DataFrame(rows, columns=cols)
            .sort_values(["ticker", "d_time", "confidence"], ascending=[True, True, False])
            .reset_index(drop=True))
