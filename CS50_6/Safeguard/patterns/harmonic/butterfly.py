"""
butterfly.py  —  Butterfly harmonic pattern detector (optimized for 1-hour candlesticks)

Key characteristic: Point D extends beyond Point X (external extension).

Core ratios:
    AB / XA  ≈ 0.786  (tolerance widened to 0.08 to accommodate 1h data noise)
    BC / AB  ∈ [0.382, 0.886]
    CD / BC  ∈ [1.618, 4.618]
    XD / XA  ∈ [1.200, 1.618]  (D extends beyond X; lower bound relaxed to 1.20)
    D must break through X
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List, Optional
import pandas as pd

from detect.pivots import Pivot, find_pivots, standardize_ohlc


@dataclass
class ButterflyConfig:
    pivot_left:    int   = 4      # Use larger window for 1h bars to capture Butterfly patterns
    pivot_right:   int   = 4
    min_swing_pct: float = 0.003

    ab_xa_target:  float = 0.786
    ab_xa_tol:     float = 0.08   # Relaxed: 0.06 → 0.08
    bc_ab_lo:      float = 0.382
    bc_ab_hi:      float = 0.886
    cd_bc_lo:      float = 1.618
    cd_bc_hi:      float = 4.618
    xd_xa_lo:      float = 1.200  # Relaxed: 1.250 → 1.200
    xd_xa_hi:      float = 1.618

    min_span_bars: int   = 20
    max_span_bars: int   = 600


def _confidence(ab_xa, bc_ab, cd_bc, xd_xa, cfg: ButterflyConfig) -> float:
    def cls(v, target, span):
        return max(0.0, 1.0 - abs(v - target) / max(span, 1e-9))
    scores = [
        cls(ab_xa, cfg.ab_xa_target, 0.10) * 0.35,
        cls(xd_xa, 1.41,             0.35) * 0.30,
        cls(bc_ab, 0.618,            0.50) * 0.20,
        cls(cd_bc, 2.00,             1.00) * 0.15,
    ]
    return round(min(1.0, sum(scores)), 4)


def _validate(seq: List[Pivot], cfg: ButterflyConfig, ticker: str) -> Optional[dict]:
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
        if d.price >= x.price:           # D must be below X
            return None
        if not (x.price < b.price < a.price and b.price < c.price < a.price):
            return None
        xa = a.price - x.price
        ab = a.price - b.price
        bc = c.price - b.price
        cd = c.price - d.price
        xd = x.price - d.price
    elif kinds == "HLHLH":
        direction = "bearish"
        if d.price <= x.price:
            return None
        if not (x.price > b.price > a.price and a.price < c.price < b.price):
            return None
        xa = x.price - a.price
        ab = b.price - a.price
        bc = b.price - c.price
        cd = d.price - c.price
        xd = d.price - x.price
    else:
        return None

    if min(xa, ab, bc, cd, xd) <= 0:
        return None

    ab_xa = ab / xa
    bc_ab = bc / ab
    cd_bc = cd / bc
    xd_xa = xd / xa

    ok = (
        abs(ab_xa - cfg.ab_xa_target) <= cfg.ab_xa_tol
        and cfg.bc_ab_lo <= bc_ab <= cfg.bc_ab_hi
        and cfg.cd_bc_lo <= cd_bc <= cfg.cd_bc_hi
        and cfg.xd_xa_lo <= xd_xa <= cfg.xd_xa_hi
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
        "bc_ab":  round(bc_ab, 6),
        "cd_bc":  round(cd_bc, 6),
        "xd_xa":  round(xd_xa, 6),
        "confidence": _confidence(ab_xa, bc_ab, cd_bc, xd_xa, cfg),
    }


def detect(df: pd.DataFrame, cfg: ButterflyConfig = None) -> pd.DataFrame:
    if cfg is None:
        cfg = ButterflyConfig()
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
            "ab_xa", "bc_ab", "cd_bc", "xd_xa", "confidence"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return (pd.DataFrame(rows, columns=cols)
            .sort_values(["ticker", "d_time", "confidence"], ascending=[True, True, False])
            .reset_index(drop=True))
