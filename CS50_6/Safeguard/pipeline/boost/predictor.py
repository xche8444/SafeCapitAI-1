"""
pipeline/boost/predictor.py — online prediction (boost_runner calls this).
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.abspath(os.path.join(_HERE, "../.."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from ._constants import (
    HORIZON, _DIR_ENC, _TREND_ENC, _chart_group_enc, _PATTERN_NAME_ENC,
    _FAMILY_FEATURE_COLS, FEATURE_COLS,
)
from .features import (
    _rsi, _atr_pct, _volume_ratio, _price_change_before, _volume_trend,
    _rsi_delta, _volume_contraction, _volume_breakout, _candle_shape,
    _macd_histogram, _bb_position, _pattern_tightness,
)
from .storage import _load_entry, model_key_exists, get_models_dir
from ._constants import _to_slug


def _build_feat_vector(
    pattern: dict,
    ohlcv_df: pd.DataFrame,
    feature_cols: list,
    interval: str = "1h",
) -> np.ndarray:
    """
    Build feature vector from a pattern dict + OHLCV DataFrame.
    [v2] Branches by family; uses the family-specific independent feature set.
    """
    df = ohlcv_df.copy()
    df.columns = [c.lower() for c in df.columns]
    for old, new in [("open_price", "open"), ("high_price", "high"),
                     ("low_price", "low"),   ("close_price", "close")]:
        if old in df.columns:
            df.rename(columns={old: new}, inplace=True)

    ref_time = pattern.get("reference_time")
    ref_time = (pd.Timestamp(ref_time) if not isinstance(ref_time, pd.Timestamp)
                else ref_time)
    if ref_time.tzinfo is None:
        ref_time = ref_time.tz_localize("UTC")

    ts_col  = "timestamp" if "timestamp" in df.columns else df.columns[0]
    ts      = pd.to_datetime(df[ts_col], utc=True)
    ref_idx = int(np.argmin(np.abs((ts - ref_time).dt.total_seconds().values)))

    family  = pattern.get("pattern_family", "chart")
    horizon = HORIZON.get(family, 20)
    dur     = int(pattern.get("duration_bars", 1))

    ohlcv_std = df.rename(columns={"open":  "open_price",  "high": "high_price",
                                   "low":   "low_price",   "close": "close_price"})
    close_arr = (df["close"].values if "close" in df.columns
                 else ohlcv_std["close_price"].values
                 if "close_price" in ohlcv_std.columns else np.array([]))

    if family == "candlestick":
        _br, _lw, _uw, _cr = _candle_shape(ohlcv_std, ref_idx)
        feats = [
            dur,
            _DIR_ENC.get(pattern.get("direction", "neutral"), 0),
            _volume_ratio(ohlcv_std, ref_idx),
            _volume_trend(ohlcv_std, ref_idx),
            _rsi(close_arr[: ref_idx + 1]),
            _rsi_delta(close_arr, ref_idx),
            _atr_pct(ohlcv_std, ref_idx),
            _price_change_before(ohlcv_std, ref_idx, dur * 4),
            _br, _lw, _uw, _cr,
        ]
    elif family == "chart":
        pattern_start_idx = max(0, ref_idx - dur)
        feats = [
            dur,
            _DIR_ENC.get(pattern.get("direction", "neutral"), 0),
            _chart_group_enc(pattern.get("pattern_name", "")),
            _volume_ratio(ohlcv_std, ref_idx),
            _volume_contraction(ohlcv_std, pattern_start_idx, ref_idx),
            _volume_breakout(ohlcv_std, ref_idx, pattern_start_idx),
            _rsi(close_arr[: ref_idx + 1]),
            _rsi_delta(close_arr, ref_idx),
            _atr_pct(ohlcv_std, ref_idx),
            _price_change_before(ohlcv_std, ref_idx, dur * 2),
            _macd_histogram(close_arr, ref_idx),
            _bb_position(close_arr, ref_idx),
            _pattern_tightness(ohlcv_std, pattern_start_idx, ref_idx),
        ]
    else:
        feats = [
            float(pattern.get("score", 0.5)),
            dur,
            _DIR_ENC.get(pattern.get("direction", "neutral"), 0),
            _TREND_ENC.get(pattern.get("trend_before", "flat"), 0),
            _TREND_ENC.get(pattern.get("trend_after", "flat"), 0),
            _volume_ratio(ohlcv_std, ref_idx),
            _atr_pct(ohlcv_std, ref_idx),
            _rsi(close_arr[: ref_idx + 1]),
            _price_change_before(ohlcv_std, ref_idx, horizon * 2),
        ]

    if "pattern_name_enc" in feature_cols:
        enc = _PATTERN_NAME_ENC.get(interval, {})
        feats.append(enc.get(pattern.get("pattern_name", ""), -1))

    return np.array([feats])


def predict(
    pattern: dict,
    ohlcv_df: pd.DataFrame,
    model_key: str | None = None,
    interval: str = "1h",
) -> float:
    """
    Compute model_confidence for a single scored pattern.
    [v2] Supports candlestick and chart families; routes to models/{interval}/.

    Returns float [0, 1] = P(correct); -1 if no usable model.
    """
    if model_key is None:
        family  = pattern.get("pattern_family", "chart")
        slug    = _to_slug(pattern.get("pattern_name", ""))
        per_key = f"boost_{family}_{slug}"
        model_key = per_key if model_key_exists(per_key, interval) \
                    else f"boost_{family}_general"

    entry = _load_entry(model_key, interval=interval)
    if entry is None:
        return -1.0

    # lazy-load pattern_name_enc for general models
    if model_key.endswith("_general") and interval not in _PATTERN_NAME_ENC:
        import joblib
        enc_path = os.path.join(get_models_dir(interval), f"{model_key}_enc.pkl")
        if os.path.exists(enc_path):
            _PATTERN_NAME_ENC[interval] = joblib.load(enc_path)

    feat   = _build_feat_vector(pattern, ohlcv_df, entry["feature_cols"], interval=interval)
    model  = entry["model"]
    scaler = entry.get("scaler")
    if scaler is not None:
        feat = scaler.transform(feat)

    prob = model.predict_proba(feat)[0][1]
    return round(float(prob), 4)
