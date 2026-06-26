"""
pipeline/boost/context.py — Task 2 context predictor (last-5-pattern → trend direction).
Note: context predictor supports 1h/1d/1wk as separate interval models.
"""
from __future__ import annotations

# Moved from pipeline.boost.context. This module is the Context Predictor,
# not the per-pattern ML boost model.

import os
import sys
import math
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from db.connection import get_connection

from pipeline.boost._constants import (
    _DIR_ENC,
    MIN_SAMPLES,
    RANDOM_SEED,
    GROUP_C_CANDLESTICK,
    _CHART_REVERSAL_NAMES,
    _CHART_CONTINUATION_NAMES,
)
from pipeline.boost.storage import MODELS_DIR, _entry_cache
from pipeline.boost.features import _macd_histogram, _bb_position, _rsi_delta

# ── Context predictor constants ───────────────────────────────────
CONTEXT_MODEL_KEY       = "context_predictor"   # base name; actual file adds _{interval}

# Forward-looking label window per interval. Values are bars of the matching
# interval, so 1h=3 means three 1-hour bars, 1d=5 means five daily bars, etc.
CONTEXT_PRICE_HORIZON: dict[str, int] = {"1h": 3, "1d": 5, "1wk": 3}

# Candidate horizons for diagnostics. Sweep runs should not overwrite the
# production model; use train_context_model(..., save_model=False).
CONTEXT_HORIZON_GRID: dict[str, list[int]] = {
    "1h":  [1, 2, 3, 6, 12, 24],
    "1d":  [1, 2, 3, 5, 10, 20],
    "1wk": [1, 2, 4, 8, 12],
}

# Per-interval label thresholds — calibrated so Neutral keeps a useful balance:
#   1h  threshold sweep selected 0.8% for horizon=3
#   1d  median |move| ≈ 4.6%  → 3.0% gives Neutral ~32%  (1% gave only 10%)
#   1wk median |move| ≈ 9.6%  → 5.0% gives Neutral ~28%  (1% gave only  6%)
CONTEXT_PRICE_THRESHOLD: dict[str, float] = {
    "1h":  0.008,
    "1d":  0.03,
    "1wk": 0.05,
}


def _ctx_model_key(interval: str) -> str:
    """Return the model storage key for a given interval, e.g. 'context_predictor_1h'."""
    return f"{CONTEXT_MODEL_KEY}_{interval}"

_CONTEXT_LABEL_DEC  = {0: "Negative", 1: "Neutral", 2: "Positive"}
_CONTEXT_FAMILY_ENC = {"candlestick": 0, "harmonic": 1, "chart": 2}
_FEATURE_VERSION_LEGACY = "legacy_57d"
_FEATURE_VERSION_P2_IDENTITY_DURATION = "p2_pattern_identity_duration"
_FEATURE_VERSION_RAW_WINDOW_SUFFIX = "+raw_window"

_CONTEXT_PATTERN_NAMES = [
    # candlestick
    "Bearish Engulfing", "Bullish Engulfing", "Doji", "Evening Star",
    "Hammer", "Harami", "Inverted Hammer", "Morning Star",
    "Shooting Star", "Spinning Top",
    # chart
    "Ascending Channel", "Ascending Triangle", "Cup & Handle",
    "Descending Channel", "Descending Triangle", "Diamond Bottom",
    "Diamond Top", "Double Bottom", "Double Top", "Falling Wedge",
    "Flag", "Head & Shoulders", "Inverse Head & Shoulders", "Megaphone",
    "Pennant", "Rectangle", "Rising Wedge", "Symmetrical Triangle",
    "Triple Bottom", "Triple Top",
    # harmonic
    "Bat", "Butterfly", "Crab", "Cypher", "Gartley", "Shark",
]
_CONTEXT_PATTERN_ENC = {
    name: idx for idx, name in enumerate(_CONTEXT_PATTERN_NAMES)
}

# Coarse pattern role encoding. This is deliberately hand-coded and stable so
# train/inference do not depend on data-derived encoders.
_CONTEXT_GROUP_ENC = {
    "unknown": 0,
    "candlestick_single": 1,
    "candlestick_multi": 2,
    "candlestick_neutral": 3,
    "chart_reversal": 4,
    "chart_continuation": 5,
    "chart_breakout": 6,
    "harmonic": 7,
}


def _context_group_enc(pattern_name: str, family: str) -> int:
    if family == "harmonic":
        return _CONTEXT_GROUP_ENC["harmonic"]
    if family == "candlestick":
        if pattern_name in {"Hammer", "Inverted Hammer", "Shooting Star"}:
            return _CONTEXT_GROUP_ENC["candlestick_single"]
        if pattern_name in GROUP_C_CANDLESTICK:
            return _CONTEXT_GROUP_ENC["candlestick_neutral"]
        return _CONTEXT_GROUP_ENC["candlestick_multi"]
    if family == "chart":
        if pattern_name in _CHART_REVERSAL_NAMES:
            return _CONTEXT_GROUP_ENC["chart_reversal"]
        if pattern_name in _CHART_CONTINUATION_NAMES:
            return _CONTEXT_GROUP_ENC["chart_continuation"]
        return _CONTEXT_GROUP_ENC["chart_breakout"]
    return _CONTEXT_GROUP_ENC["unknown"]

# Neutral defaults: used at inference time when OHLCV is unavailable
_PRICE_DEFAULTS = {
    "rsi_norm":   0.5,   # RSI=50, neither overbought nor oversold
    "ma20_ratio": 0.0,   # price at MA, no directional bias
    "atr_pct":    0.01,  # ~1% ATR, average volatility assumption
    "vol_ratio":  1.0,   # volume at average level
    "inter_ret":  0.0,   # no broad price trend bias
    "rsi_delta":  0.0,   # no RSI momentum shift
    "macd_hist":  0.0,   # neutral MACD
    "bb_pos":     0.5,   # mid Bollinger Band
    "vol_trend":  0.0,   # flat volume trend
}
_RAW_WINDOW_FEATURE_KEYS = [
    "ret_1", "ret_3", "ret_5", "ret_10", "ret_20",
    "realized_vol_5", "realized_vol_20",
    "range_pos_20", "drawdown_20", "runup_20",
    "volume_z20", "price_slope_10",
]
_RAW_WINDOW_DEFAULTS = {key: 0.0 for key in _RAW_WINDOW_FEATURE_KEYS}
_RAW_WINDOW_DEFAULTS["range_pos_20"] = 0.5


def _context_feature_version(
    use_identity_features: bool,
    use_raw_window_features: bool,
) -> str:
    base = (
        _FEATURE_VERSION_P2_IDENTITY_DURATION
        if use_identity_features
        else _FEATURE_VERSION_LEGACY
    )
    if use_raw_window_features:
        return f"{base}{_FEATURE_VERSION_RAW_WINDOW_SUFFIX}"
    return base


def _compute_price_ctx(
    close_arr: np.ndarray,
    vol_arr: "np.ndarray | None",
    ref_idx: int,
) -> dict:
    """
    Compute 9 price-level features at ref_idx.
    All features are orthogonal to rule-based scores — scorer.py never uses them.

      rsi_norm   — RSI(14)/100: overbought/oversold state [0,1]
      ma20_ratio — close/MA20−1: deviation from medium-term trend [-0.3,0.3]
      atr_pct    — mean(|Δclose|,14)/close: volatility regime [0,0.1]
      vol_ratio  — bar_volume/MA_volume(20): volume confirmation [0,5]
      inter_ret  — close[ref]/close[ref−40]−1: broad trend backdrop [-0.5,0.5]
      rsi_delta  — RSI change over last 5 bars: momentum acceleration [-100,100]
      macd_hist  — (MACD−signal)/close: trend momentum direction (normalised)
      bb_pos     — (close−BB_lower)/(BB_upper−BB_lower): price within Bollinger Bands [0,1]
      vol_trend  — normalised volume slope over 10 bars: expanding(+) / contracting(-) [-1,1]
    """
    from pipeline.boost.features import _rsi

    n = len(close_arr)
    if n == 0 or ref_idx >= n:
        return {}

    ref_close = float(close_arr[ref_idx])

    # 1. RSI normalised [0, 1]
    rsi_norm = _rsi(close_arr[: ref_idx + 1], period=14) / 100.0

    # 2. Price vs MA20
    w = min(20, ref_idx + 1)
    ma20 = float(close_arr[ref_idx - w + 1 : ref_idx + 1].mean())
    ma20_ratio = float(np.clip((ref_close / ma20 - 1.0) if ma20 > 0 else 0.0, -0.3, 0.3))

    # 3. ATR pct (mean absolute bar-to-bar change / close)
    diffs = np.abs(np.diff(close_arr[max(0, ref_idx - 14) : ref_idx + 1]))
    atr_pct = float(diffs.mean() / ref_close) if (len(diffs) > 0 and ref_close > 0) else 0.01

    # 4. Volume ratio: current bar vs 20-bar mean
    vol_ratio = 1.0
    if vol_arr is not None and len(vol_arr) > ref_idx:
        v_start = max(0, ref_idx - 20)
        recent_vols = vol_arr[v_start : ref_idx + 1].astype(float)
        mean_v = recent_vols.mean()
        if mean_v > 0:
            vol_ratio = float(np.clip(vol_arr[ref_idx] / mean_v, 0.0, 5.0))

    # 5. Broad return over last 40 bars (macro trend backdrop)
    lb = min(40, ref_idx)
    start_p = float(close_arr[ref_idx - lb])
    inter_ret = float(np.clip((ref_close / start_p - 1.0) if start_p > 0 else 0.0, -0.5, 0.5))

    # 6. RSI delta: momentum shift over last 5 bars (already in features.py)
    rsi_delta = _rsi_delta(close_arr, ref_idx, period=14, lookback=5)

    # 7. MACD histogram normalised by close (already in features.py)
    macd_hist = _macd_histogram(close_arr, ref_idx)

    # 8. Bollinger Band position [0,1] (already in features.py)
    bb_pos = _bb_position(close_arr, ref_idx, period=20)

    # 9. Volume trend: normalised slope of volume over last 10 bars
    #    Positive = expanding volume, negative = contracting volume
    vol_trend = 0.0
    if vol_arr is not None and ref_idx >= 2:
        v_start = max(0, ref_idx - 10)
        vols = vol_arr[v_start : ref_idx + 1].astype(float)
        if len(vols) >= 3:
            mean_v = vols.mean()
            if mean_v > 0:
                x = np.arange(len(vols), dtype=float)
                slope = float(np.polyfit(x, vols / mean_v, 1)[0])
                vol_trend = float(np.clip(slope, -1.0, 1.0))

    ctx = {
        "rsi_norm":   round(float(rsi_norm),  4),
        "ma20_ratio": round(ma20_ratio,        4),
        "atr_pct":    round(float(atr_pct),    6),
        "vol_ratio":  round(float(vol_ratio),  4),
        "inter_ret":  round(float(inter_ret),  4),
        "rsi_delta":  round(float(rsi_delta),  4),
        "macd_hist":  round(float(macd_hist),  6),
        "bb_pos":     round(float(bb_pos),     4),
        "vol_trend":  round(float(vol_trend),  4),
    }
    ctx.update(_compute_raw_window_ctx(close_arr, vol_arr, ref_idx))
    return ctx


def _safe_ret(close_arr: np.ndarray, ref_idx: int, lookback: int) -> float:
    if ref_idx < lookback:
        return 0.0
    start = float(close_arr[ref_idx - lookback])
    end = float(close_arr[ref_idx])
    if start <= 0:
        return 0.0
    return float(np.clip(end / start - 1.0, -0.5, 0.5))


def _compute_raw_window_ctx(
    close_arr: np.ndarray,
    vol_arr: "np.ndarray | None",
    ref_idx: int,
) -> dict:
    """
    Compact pre-reference OHLCV summaries. These are intentionally simple
    backward-looking features so they are available both in training and live
    inference without using future bars.
    """
    n = len(close_arr)
    if n == 0 or ref_idx >= n:
        return _RAW_WINDOW_DEFAULTS.copy()

    ctx = _RAW_WINDOW_DEFAULTS.copy()
    for lb in (1, 3, 5, 10, 20):
        ctx[f"ret_{lb}"] = round(_safe_ret(close_arr, ref_idx, lb), 4)

    if ref_idx >= 2:
        for lb in (5, 20):
            start = max(0, ref_idx - lb)
            segment = close_arr[start: ref_idx + 1].astype(float)
            rets = np.diff(segment) / np.maximum(segment[:-1], 1e-12)
            if len(rets) > 0:
                ctx[f"realized_vol_{lb}"] = round(float(np.clip(np.std(rets), 0.0, 0.2)), 6)

    start_20 = max(0, ref_idx - 20)
    win_20 = close_arr[start_20: ref_idx + 1].astype(float)
    if len(win_20) >= 2:
        cur = float(close_arr[ref_idx])
        lo = float(np.min(win_20))
        hi = float(np.max(win_20))
        if hi > lo:
            ctx["range_pos_20"] = round(float(np.clip((cur - lo) / (hi - lo), 0.0, 1.0)), 4)
        if hi > 0:
            ctx["drawdown_20"] = round(float(np.clip(cur / hi - 1.0, -0.5, 0.0)), 4)
        if lo > 0:
            ctx["runup_20"] = round(float(np.clip(cur / lo - 1.0, 0.0, 0.5)), 4)

    if ref_idx >= 2:
        start_10 = max(0, ref_idx - 10)
        win_10 = close_arr[start_10: ref_idx + 1].astype(float)
        if len(win_10) >= 3:
            mean_p = float(np.mean(win_10))
            if mean_p > 0:
                x = np.arange(len(win_10), dtype=float)
                slope = float(np.polyfit(x, win_10 / mean_p, 1)[0])
                ctx["price_slope_10"] = round(float(np.clip(slope, -0.1, 0.1)), 6)

    if vol_arr is not None and len(vol_arr) > ref_idx:
        v_start = max(0, ref_idx - 20)
        vols = vol_arr[v_start: ref_idx + 1].astype(float)
        if len(vols) >= 3:
            std_v = float(np.std(vols))
            if std_v > 0:
                z = (float(vol_arr[ref_idx]) - float(np.mean(vols))) / std_v
                ctx["volume_z20"] = round(float(np.clip(z, -5.0, 5.0)), 4)

    return ctx


def _nf(val, default: float) -> float:
    """None/NaN-safe float: f != f is True only for NaN."""
    if val is None:
        return default
    try:
        f = float(val)
        return default if f != f else f
    except (TypeError, ValueError):
        return default


def _build_context_vec(
    patterns: list[dict],
    price_ctx: dict | None = None,
    use_trend_after: bool = False,
    use_identity_features: bool = True,
    use_raw_window_features: bool = False,
) -> np.ndarray:
    """
    Encode last-5 patterns as a legacy 57D or P2 75D vector.
      Base 35D: [dir_enc, score, fam_enc, log_hours_ago,
                 trend_before_enc, trend_after_enc, ml_conf] × 5
      Sequence 13D: net_direction, bullish_count, bearish_count, score_std,
                    score_trend, family_diversity, max_score, min_score,
                    confirmed_pre_count, confirmed_post_count,
                    avg_trend_before, avg_trend_after, both_confirmed_count
      Price ctx 9D: rsi_norm, ma20_ratio, atr_pct, vol_ratio, inter_ret,
                    rsi_delta, macd_hist, bb_pos, vol_trend
                    (orthogonal to rule scores; neutral defaults when OHLCV unavailable)

    trend confirmation logic:
      confirmed_pre : trend_before opposes direction (bullish←down, bearish←up)
      confirmed_post: trend_after  aligns  direction (bullish→up,  bearish→down)

    Time anchor for log_hours_ago: reference_time of patterns[0] (newest pattern).
      This keeps the relative-recency feature stable between training and inference —
      patterns[0] always gets log_h=0 regardless of when the model is run.
    """
    # Production safety: trend_after is post-pattern information and can leak
    # future movement. Keep the feature slots for shape compatibility, but
    # always fill them as neutral.
    use_trend_after = False
    _TREND_ENC_VEC = {"up": 1.0, "down": -1.0, "flat": 0.0}

    # Anchor: reference_time of the newest pattern (index 0).
    # Using datetime.now() would cause training vs inference distribution mismatch
    # because historical training samples would show huge hours_ago values.
    _anchor_raw = patterns[0].get("reference_time") if patterns else None
    if _anchor_raw is None:
        anchor = datetime.now(timezone.utc)
    else:
        anchor = _anchor_raw
        if hasattr(anchor, "tzinfo") and anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)

    base: list[float] = []
    dirs:     list[float] = []
    scores:   list[float] = []
    families: list[str]   = []
    groups:   list[float] = []
    durations: list[float] = []
    tbs:      list[float] = []
    tas:      list[float] = []

    for i in range(5):
        if i < len(patterns):
            p         = patterns[i]
            name      = p.get("pattern_name", "")
            direction = p.get("direction", "neutral")
            score     = _nf(p.get("score"), 0.5)
            family    = p.get("pattern_family", "candlestick")
            ref_time  = p.get("reference_time")
            dur       = max(1.0, _nf(p.get("duration_bars"), 1.0))
            tb_raw    = p.get("trend_before")
            ta_raw    = p.get("trend_after") if use_trend_after else "flat"
            tb_str    = tb_raw if isinstance(tb_raw, str) else "flat"
            ta_str    = ta_raw if isinstance(ta_raw, str) else "flat"
            ml_conf   = _nf(p.get("model_confidence"), _nf(p.get("score"), 0.5))

            dir_enc = float(_DIR_ENC.get(direction, 0))
            fam_enc = float(_CONTEXT_FAMILY_ENC.get(family, 0))
            pattern_enc = float(_CONTEXT_PATTERN_ENC.get(name, -1))
            group_enc = float(_context_group_enc(name, family))
            log_dur = math.log(dur + 1.0)
            tb_enc  = _TREND_ENC_VEC.get(tb_str, 0.0)
            ta_enc  = _TREND_ENC_VEC.get(ta_str, 0.0)

            if ref_time is None:
                log_h = math.log(25.0)
            else:
                if hasattr(ref_time, "tzinfo") and ref_time.tzinfo is None:
                    ref_time = ref_time.replace(tzinfo=timezone.utc)
                hours_ago = max(0.0, (anchor - ref_time).total_seconds() / 3600.0)
                log_h = math.log(hours_ago + 1.0)

            row = [dir_enc, score, fam_enc, log_h, tb_enc, ta_enc, ml_conf]
            if use_identity_features:
                row.extend([pattern_enc, group_enc, log_dur])
            base.extend(row)
            dirs.append(dir_enc)
            scores.append(score)
            families.append(family)
            groups.append(group_enc)
            durations.append(log_dur)
            tbs.append(tb_enc)
            tas.append(ta_enc)
        else:
            row = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5]
            if use_identity_features:
                row.extend([-1.0, 0.0, 0.0])
            base.extend(row)
            dirs.append(0.0)
            scores.append(0.0)
            families.append("candlestick")
            groups.append(0.0)
            durations.append(0.0)
            tbs.append(0.0)
            tas.append(0.0)

    # trend confirmation: pre opposes direction (-1 product), post aligns (+1 product)
    confirmed_pre  = sum(1 for d, tb in zip(dirs, tbs) if d != 0 and d * tb < 0)
    confirmed_post = sum(1 for d, ta in zip(dirs, tas) if d != 0 and d * ta > 0)
    both_confirmed = sum(
        1 for d, tb, ta in zip(dirs, tbs, tas)
        if d != 0 and d * tb < 0 and d * ta > 0
    )

    seq = [
        float(sum(dirs)),
        float(sum(1 for d in dirs if d == 1.0)),
        float(sum(1 for d in dirs if d == -1.0)),
        float(np.std(scores)),
        float(scores[0] - scores[-1]),
        float(len(set(families))),
        float(max(scores)),
        float(min(scores)),
        float(confirmed_pre),
        float(confirmed_post),
        float(np.mean(tbs)),
        float(np.mean(tas)),
        float(both_confirmed),
    ]
    if use_identity_features:
        seq = seq[:6] + [
            float(len(set(groups))),
            float(np.mean(durations)),
            float(np.std(durations)),
        ] + seq[6:]

    ctx = price_ctx if price_ctx else _PRICE_DEFAULTS
    price_feats = [
        ctx.get("rsi_norm",   _PRICE_DEFAULTS["rsi_norm"]),
        ctx.get("ma20_ratio", _PRICE_DEFAULTS["ma20_ratio"]),
        ctx.get("atr_pct",    _PRICE_DEFAULTS["atr_pct"]),
        ctx.get("vol_ratio",  _PRICE_DEFAULTS["vol_ratio"]),
        ctx.get("inter_ret",  _PRICE_DEFAULTS["inter_ret"]),
        ctx.get("rsi_delta",  _PRICE_DEFAULTS["rsi_delta"]),
        ctx.get("macd_hist",  _PRICE_DEFAULTS["macd_hist"]),
        ctx.get("bb_pos",     _PRICE_DEFAULTS["bb_pos"]),
        ctx.get("vol_trend",  _PRICE_DEFAULTS["vol_trend"]),
    ]
    if use_raw_window_features:
        price_feats.extend([
            ctx.get(key, _RAW_WINDOW_DEFAULTS[key])
            for key in _RAW_WINDOW_FEATURE_KEYS
        ])

    return np.array(base + seq + price_feats, dtype=float)


def build_context_features(
    interval: str = "1h",
    price_horizon: int | None = None,
    price_threshold: float | None = None,
    use_trend_after: bool = False,
    use_identity_features: bool = True,
    use_raw_window_features: bool = False,
) -> pd.DataFrame:
    """
    Build Task 2 training data: 5-pattern sliding window → price direction (3-class).

    interval : "1h" | "1d" | "1wk"
      Filters both detected_patterns and market_data to the same interval so
      that label horizons and OHLCV bar resolution stay consistent.
      Label horizon is taken from CONTEXT_PRICE_HORIZON[interval].
    """
    use_trend_after = False
    backend_path = os.path.join(_ROOT, "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, backend_path)
    from service import get_market_data

    price_horizon = int(price_horizon or CONTEXT_PRICE_HORIZON.get(interval, 3))
    effective_threshold = float(
        price_threshold
        if price_threshold is not None
        else CONTEXT_PRICE_THRESHOLD[interval]
    )

    conn = get_connection()
    cur  = conn.cursor()
    cur.execute(
        """
        SELECT ticker, pattern_name, pattern_family, direction,
               reference_time, score, duration_bars,
               trend_before, trend_after, model_confidence
        FROM detected_patterns
        WHERE score IS NOT NULL
          AND reference_time IS NOT NULL
          AND time_interval = %s
        ORDER BY ticker, reference_time ASC
        """,
        (interval,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        print("[context_model] No data in detected_patterns")
        return pd.DataFrame()

    df_pat = pd.DataFrame(rows, columns=[
        "ticker", "pattern_name", "pattern_family", "direction",
        "reference_time", "score", "duration_bars",
        "trend_before", "trend_after", "model_confidence",
    ])
    df_pat["reference_time"] = pd.to_datetime(df_pat["reference_time"], utc=True)

    records = []
    for ticker, grp in df_pat.groupby("ticker"):
        grp = grp.sort_values("reference_time").reset_index(drop=True)
        if len(grp) < 5:
            continue

        # Pad window: chart patterns need a few extra bars on each side
        pad_days = {"1h": 5, "1d": 30, "1wk": 90}.get(interval, 5)
        t_min = grp["reference_time"].min() - timedelta(days=pad_days)
        t_max = grp["reference_time"].max() + timedelta(days=pad_days)
        ohlcv = get_market_data(ticker, t_min, t_max, time_interval=interval)
        if ohlcv.empty:
            continue
        ohlcv["timestamp"] = pd.to_datetime(ohlcv["timestamp"], utc=True)
        ohlcv = ohlcv.sort_values("timestamp").reset_index(drop=True)
        ts_arr    = ohlcv["timestamp"].values
        close_arr = ohlcv["close_price"].values.astype(float)
        vol_arr   = ohlcv["volume"].values.astype(float) if "volume" in ohlcv.columns else None

        for i in range(0, len(grp) - 4, 1):
            window_5 = grp.iloc[i: i + 5].to_dict("records")
            newest   = window_5[-1]
            ref_time_newest = newest["reference_time"]

            diffs   = np.abs((ts_arr - np.datetime64(ref_time_newest)).astype("int64"))
            ref_idx = int(np.argmin(diffs))

            exit_idx = ref_idx + price_horizon
            if exit_idx >= len(ohlcv):
                continue

            p_entry = float(ohlcv["close_price"].iloc[ref_idx])
            p_exit  = float(ohlcv["close_price"].iloc[exit_idx])
            if p_entry == 0:
                continue

            change    = (p_exit - p_entry) / p_entry
            if change > effective_threshold:
                label = 2   # Positive
            elif change < -effective_threshold:
                label = 0   # Negative
            else:
                label = 1   # Neutral

            price_ctx = _compute_price_ctx(close_arr, vol_arr, ref_idx)
            vec = _build_context_vec(
                list(reversed(window_5)),
                price_ctx=price_ctx,
                use_trend_after=use_trend_after,
                use_identity_features=use_identity_features,
                use_raw_window_features=use_raw_window_features,
            )
            records.append({
                "ticker": ticker,
                "reference_time": ref_time_newest,
                "features": vec,
                "label": label,
            })

    if not records:
        print("[context_model] No 5-pattern sliding window samples available")
        return pd.DataFrame()

    # TimeSeriesSplit later assumes row order is temporal. Grouping by ticker
    # above breaks global order, so sort all event-window samples here.
    records.sort(key=lambda r: r["reference_time"])

    X = np.stack([r["features"] for r in records])
    y = np.array([r["label"] for r in records])

    feature_cols = [f"f{i}" for i in range(X.shape[1])]
    result_df = pd.DataFrame(X, columns=feature_cols)
    result_df["ticker"] = [r["ticker"] for r in records]
    result_df["reference_time"] = [r["reference_time"] for r in records]
    result_df["label"] = y

    label_names = {0: "Negative", 1: "Neutral", 2: "Positive"}
    dist = {label_names[k]: int(v)
            for k, v in zip(*np.unique(y, return_counts=True))}
    print(f"[context_model/{interval}] Built {len(result_df)} samples, "
          f"horizon={price_horizon} bars, "
          f"threshold={effective_threshold:.4f}, label dist: {dist}")
    return result_df


def train_context_model(
    interval: str = "1h",
    price_horizon: int | None = None,
    price_threshold: float | None = None,
    save_model: bool = True,
    use_trend_after: bool = False,
    use_identity_features: bool = True,
    use_raw_window_features: bool = False,
) -> dict:
    """
    Train Task 2 context predictor (HistGradientBoostingClassifier, 3-class).
    Saved to models/context_predictor_{interval}.pkl.

    interval : "1h" | "1d" | "1wk"
      Each interval trains and saves an independent model so label horizons
      and OHLCV resolutions stay consistent per timeframe.

    [v2] Uses TimeSeriesSplit(5-fold) instead of random train_test_split to
    eliminate time leakage; full-data refit after CV.
    [v3] Switched to HistGradientBoostingClassifier with class_weight='balanced'
    to compensate for Neutral class under-representation.
    [v4] Reverted to fixed ±1% label threshold. Sliding window step 2→1.
    Fixed log_hours_ago anchor. Price context expanded 5D→9D.
    [v5] Multi-interval: each interval has its own model file and horizon.
    SQL filters by time_interval.
    [v6] Defaults changed to 1h=3bars, 1d=5bars, 1wk=4bars. Optional
    price_horizon enables horizon sweeps without editing constants.
    [v7] Defaults use_trend_after=False to avoid using post-pattern trend
    information that is not reliably available at signal time.
    """
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.model_selection import TimeSeriesSplit
    from sklearn.metrics import f1_score, confusion_matrix

    use_trend_after = False
    model_key = _ctx_model_key(interval)

    effective_horizon = int(price_horizon or CONTEXT_PRICE_HORIZON.get(interval, 3))
    effective_threshold = float(
        price_threshold
        if price_threshold is not None
        else CONTEXT_PRICE_THRESHOLD[interval]
    )
    feature_version = _context_feature_version(
        use_identity_features=use_identity_features,
        use_raw_window_features=use_raw_window_features,
    )
    feature_df = build_context_features(
        interval=interval,
        price_horizon=effective_horizon,
        price_threshold=effective_threshold,
        use_trend_after=use_trend_after,
        use_identity_features=use_identity_features,
        use_raw_window_features=use_raw_window_features,
    )
    if feature_df.empty or len(feature_df) < MIN_SAMPLES:
        print(f"[context_model/{interval}] Insufficient samples "
              f"({len(feature_df)} < {MIN_SAMPLES}), skipped")
        return {"status": "insufficient_data", "n_samples": len(feature_df),
                "interval": interval, "price_horizon": effective_horizon,
                "price_threshold": effective_threshold,
                "use_trend_after": use_trend_after,
                "use_identity_features": use_identity_features,
                "use_raw_window_features": use_raw_window_features,
                "feature_version": feature_version}

    metadata_cols = {"label", "ticker", "reference_time"}
    feature_cols = [c for c in feature_df.columns if c not in metadata_cols]
    X = feature_df[feature_cols].values.astype(float)
    X = np.nan_to_num(X, nan=0.0)  # guard: any residual NaN → 0
    y = feature_df["label"].values.astype(int)

    def _make_model():
        # class_weight='balanced' chosen empirically: removing it caused the model
        # to collapse to predicting the majority class (Positive ~45%), tanking
        # Negative recall. 'balanced' is the better local optimum despite mild
        # Neutral over-prediction.
        return HistGradientBoostingClassifier(
            max_iter=300,
            max_depth=4,
            learning_rate=0.05,
            class_weight="balanced",
            random_state=RANDOM_SEED,
        )

    # TimeSeriesSplit CV — respects temporal order, no future leakage
    tscv = TimeSeriesSplit(n_splits=5)
    fold_f1s: list[float] = []
    last_pred = last_true = None    # save last fold's predictions for diagnostics
    print(f"\n[context_model/{interval}] TimeSeriesSplit×5 CV  "
          f"(n={len(X)}, horizon={effective_horizon} bars, "
          f"threshold={effective_threshold:.4f}, "
          f"use_trend_after={use_trend_after}, "
          f"feature_version={feature_version})")
    for fold, (train_idx, val_idx) in enumerate(tscv.split(X), 1):
        X_tr, X_va = X[train_idx], X[val_idx]
        y_tr, y_va = y[train_idx], y[val_idx]
        if len(np.unique(y_tr)) < 2 or len(np.unique(y_va)) < 2:
            print(f"  fold {fold}: skipped (single-class)")
            continue
        m = _make_model()
        m.fit(X_tr, y_tr)
        y_pred = m.predict(X_va)
        f1 = f1_score(y_va, y_pred, average="macro", zero_division=0)
        f1_per = f1_score(y_va, y_pred, average=None, labels=[0, 1, 2], zero_division=0)
        fold_f1s.append(f1)
        print(f"  fold {fold}: F1(macro)={f1:.4f}  "
              f"[Neg={f1_per[0]:.3f}  Neu={f1_per[1]:.3f}  Pos={f1_per[2]:.3f}]  "
              f"val_n={len(val_idx)}")
        last_pred, last_true = y_pred, y_va

    mean_f1 = float(np.mean(fold_f1s)) if fold_f1s else 0.0
    recent_f1 = float(np.mean(fold_f1s[-3:])) if len(fold_f1s) >= 3 else mean_f1
    print(f"  mean F1(macro) = {mean_f1:.4f}   recent3 F1 = {recent_f1:.4f}")

    # Confusion matrix on last fold (most recent data, most predictive of live performance)
    if last_pred is not None:
        cm = confusion_matrix(last_true, last_pred, labels=[0, 1, 2])
        print(f"\n  Confusion matrix [last fold, rows=true, cols=pred]")
        print(f"             pred_Neg  pred_Neu  pred_Pos")
        for i, name in enumerate(["true_Neg", "true_Neu", "true_Pos"]):
            row = cm[i]
            tot = row.sum()
            pcts = [f"{100*v/tot:5.1f}%" if tot else "  -  " for v in row]
            print(f"  {name}   {row[0]:>6} {pcts[0]}   {row[1]:>6} {pcts[1]}   {row[2]:>6} {pcts[2]}")

    if save_model:
        # Retrain on full data using the same hyperparameters.
        model = _make_model()
        model.fit(X, y)

        import joblib
        path = os.path.join(MODELS_DIR, f"{model_key}.pkl")
        entry = {
            "model": model, "scaler": None,
            "model_name": "HistGradientBoosting-balanced-3class",
            "feature_cols": feature_cols, "f1": mean_f1,
            "interval": interval,
            "price_horizon": effective_horizon,
            "price_threshold": effective_threshold,
            "use_trend_after": use_trend_after,
            "use_identity_features": use_identity_features,
            "use_raw_window_features": use_raw_window_features,
            "feature_version": feature_version,
        }
        joblib.dump(entry, path)
        _entry_cache[f"{interval}/{model_key}"] = entry
    else:
        path = "(not saved; sweep mode)"
    if save_model:
        print(f"[context_model/{interval}] Saved → {path}")
    else:
        print(f"[context_model/{interval}] Sweep mode: model not saved")
    return {
        "status":    "trained",
        "model_key": model_key,
        "interval":  interval,
        "price_horizon": effective_horizon,
        "price_threshold": effective_threshold,
        "use_trend_after": use_trend_after,
        "use_identity_features": use_identity_features,
        "use_raw_window_features": use_raw_window_features,
        "feature_version": feature_version,
        "n_samples": len(feature_df),
        "n_folds":   len(fold_f1s),
        "cv_f1":     mean_f1,
    }


def predict_context(
    patterns: list[dict],
    close_arr: "np.ndarray | None" = None,
    vol_arr:   "np.ndarray | None" = None,
    ref_idx:   "int | None"        = None,
    interval:  str                 = "1h",
) -> str | None:
    """
    Online inference: predict trend direction from the last 5 patterns.
    Returns "Positive" / "Negative" / "Neutral"; None if model unavailable.

    interval  : "1h" | "1d" | "1wk" — selects the matching trained model file.
    close_arr / vol_arr / ref_idx: when provided, compute real price context
    features; otherwise fall back to neutral defaults (_PRICE_DEFAULTS).
    """
    import joblib
    model_key = _ctx_model_key(interval)
    path      = os.path.join(MODELS_DIR, f"{model_key}.pkl")
    cache_key = f"{interval}/{model_key}"
    if cache_key in _entry_cache:
        entry = _entry_cache[cache_key]
    elif os.path.exists(path):
        entry = joblib.load(path)
        _entry_cache[cache_key] = entry
    else:
        return None

    price_ctx = None
    if close_arr is not None and ref_idx is not None:
        price_ctx = _compute_price_ctx(close_arr, vol_arr, ref_idx)

    expected_dim = len(entry.get("feature_cols") or [])
    feature_version = entry.get("feature_version")
    use_trend_after = False
    use_identity_features = bool(entry.get(
        "use_identity_features",
        feature_version in {
            _FEATURE_VERSION_P2_IDENTITY_DURATION,
            f"{_FEATURE_VERSION_P2_IDENTITY_DURATION}{_FEATURE_VERSION_RAW_WINDOW_SUFFIX}",
        }
        or expected_dim in {75, 87},
    ))
    use_raw_window_features = bool(entry.get(
        "use_raw_window_features",
        isinstance(feature_version, str)
        and feature_version.endswith(_FEATURE_VERSION_RAW_WINDOW_SUFFIX)
        or expected_dim in {69, 87},
    ))
    vec = _build_context_vec(
        patterns[:5],
        price_ctx=price_ctx,
        use_trend_after=use_trend_after,
        use_identity_features=use_identity_features,
        use_raw_window_features=use_raw_window_features,
    )
    if expected_dim > 0 and vec.shape[0] != expected_dim:
        vec = None
        for identity_flag in (False, True):
            for raw_flag in (False, True):
                candidate = _build_context_vec(
                    patterns[:5],
                    price_ctx=price_ctx,
                    use_trend_after=use_trend_after,
                    use_identity_features=identity_flag,
                    use_raw_window_features=raw_flag,
                )
                if candidate.shape[0] == expected_dim:
                    vec = candidate
                    break
            if vec is not None:
                break
        if vec is None:
            return None

    proba      = entry["model"].predict_proba(vec.reshape(1, -1))[0]
    best_label = int(np.argmax(proba))
    best_conf  = float(proba[best_label])

    if best_conf < 0.45:
        return "Neutral"
    return _CONTEXT_LABEL_DEC.get(best_label, "Neutral")


def predict_context_proba(
    patterns: list[dict],
    close_arr: "np.ndarray | None" = None,
    vol_arr:   "np.ndarray | None" = None,
    ref_idx:   "int | None"        = None,
    interval:  str                 = "1h",
) -> "np.ndarray | None":
    """
    Like predict_context() but returns the raw probability array
    [P(Negative), P(Neutral), P(Positive)] (shape 3,) instead of label string.
    Returns None when model unavailable or feature dimension mismatch.
    """
    import joblib
    model_key = _ctx_model_key(interval)
    path      = os.path.join(MODELS_DIR, f"{model_key}.pkl")
    cache_key = f"{interval}/{model_key}"
    if cache_key in _entry_cache:
        entry = _entry_cache[cache_key]
    elif os.path.exists(path):
        entry = joblib.load(path)
        _entry_cache[cache_key] = entry
    else:
        return None

    price_ctx = None
    if close_arr is not None and ref_idx is not None:
        price_ctx = _compute_price_ctx(close_arr, vol_arr, ref_idx)

    expected_dim = len(entry.get("feature_cols") or [])
    feature_version = entry.get("feature_version")
    use_trend_after = False
    use_identity_features = bool(entry.get(
        "use_identity_features",
        feature_version in {
            _FEATURE_VERSION_P2_IDENTITY_DURATION,
            f"{_FEATURE_VERSION_P2_IDENTITY_DURATION}{_FEATURE_VERSION_RAW_WINDOW_SUFFIX}",
        }
        or expected_dim in {75, 87},
    ))
    use_raw_window_features = bool(entry.get(
        "use_raw_window_features",
        isinstance(feature_version, str)
        and feature_version.endswith(_FEATURE_VERSION_RAW_WINDOW_SUFFIX)
        or expected_dim in {69, 87},
    ))
    vec = _build_context_vec(
        patterns[:5],
        price_ctx=price_ctx,
        use_trend_after=use_trend_after,
        use_identity_features=use_identity_features,
        use_raw_window_features=use_raw_window_features,
    )
    if expected_dim > 0 and vec.shape[0] != expected_dim:
        vec = None
        for identity_flag in (False, True):
            for raw_flag in (False, True):
                candidate = _build_context_vec(
                    patterns[:5],
                    price_ctx=price_ctx,
                    use_trend_after=use_trend_after,
                    use_identity_features=identity_flag,
                    use_raw_window_features=raw_flag,
                )
                if candidate.shape[0] == expected_dim:
                    vec = candidate
                    break
            if vec is not None:
                break
        if vec is None:
            return None

    return entry["model"].predict_proba(vec.reshape(1, -1))[0]  # shape (3,)


def batch_predict_context_proba(
    inputs: list,
    interval: str = "1h",
) -> np.ndarray:
    """
    Batch version of predict_context_proba — one predict_proba call for all N rows.

    inputs : list of (patterns, close_arr, vol_arr, ref_idx) tuples
             same semantics as individual predict_context_proba arguments.
    Returns: np.ndarray shape (N, 3).
             Rows where feature building fails keep the uniform prior [1/3, 1/3, 1/3].
    """
    import joblib

    N      = len(inputs)
    result = np.full((N, 3), 1.0 / 3.0)
    if N == 0:
        return result

    model_key = _ctx_model_key(interval)
    path      = os.path.join(MODELS_DIR, f"{model_key}.pkl")
    cache_key = f"{interval}/{model_key}"
    if cache_key in _entry_cache:
        entry = _entry_cache[cache_key]
    elif os.path.exists(path):
        entry = joblib.load(path)
        _entry_cache[cache_key] = entry
    else:
        return result

    expected_dim = len(entry.get("feature_cols") or [])
    feature_version = entry.get("feature_version")
    use_trend_after = False
    use_identity_features = bool(entry.get(
        "use_identity_features",
        feature_version in {
            _FEATURE_VERSION_P2_IDENTITY_DURATION,
            f"{_FEATURE_VERSION_P2_IDENTITY_DURATION}{_FEATURE_VERSION_RAW_WINDOW_SUFFIX}",
        }
        or expected_dim in {75, 87},
    ))
    use_raw_window_features = bool(entry.get(
        "use_raw_window_features",
        isinstance(feature_version, str)
        and feature_version.endswith(_FEATURE_VERSION_RAW_WINDOW_SUFFIX)
        or expected_dim in {69, 87},
    ))

    good_indices: list[int]      = []
    feature_vecs: list[np.ndarray] = []

    for i, (patterns, close_arr, vol_arr, ref_idx) in enumerate(inputs):
        try:
            price_ctx = None
            if close_arr is not None and ref_idx is not None:
                price_ctx = _compute_price_ctx(close_arr, vol_arr, ref_idx)

            vec = _build_context_vec(
                patterns[:5],
                price_ctx=price_ctx,
                use_trend_after=use_trend_after,
                use_identity_features=use_identity_features,
                use_raw_window_features=use_raw_window_features,
            )
            if expected_dim > 0 and vec.shape[0] != expected_dim:
                vec = None
                for id_flag in (False, True):
                    for raw_flag in (False, True):
                        candidate = _build_context_vec(
                            patterns[:5],
                            price_ctx=price_ctx,
                            use_trend_after=use_trend_after,
                            use_identity_features=id_flag,
                            use_raw_window_features=raw_flag,
                        )
                        if candidate.shape[0] == expected_dim:
                            vec = candidate
                            break
                    if vec is not None:
                        break
            if vec is not None:
                good_indices.append(i)
                feature_vecs.append(vec)
        except Exception:
            continue

    if feature_vecs:
        batch_matrix = np.vstack(feature_vecs)                        # (K, D)
        batch_probas = entry["model"].predict_proba(batch_matrix)     # (K, 3)
        for idx, proba in zip(good_indices, batch_probas):
            result[idx] = proba

    return result
