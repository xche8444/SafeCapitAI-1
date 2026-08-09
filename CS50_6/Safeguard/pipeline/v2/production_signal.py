"""Production compatibility adapter for the V2 pattern signal engine.

V2 actionable is the default public signal. V2 analytical and the legacy V1
aggregate are exposed separately so the migration remains observable.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from research.pattern_backtest.config import HORIZONS
from research.pattern_backtest.signals import _v2_signal


_HORIZON_BY_INTERVAL = {
    "15m": "4h",
    "30m": "4h",
    "1h": "1_session",
    "4h": "1_session",
    "1d": "5_sessions",
    "1wk": "5_sessions",
}


def _normalise_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    frame = df.copy()
    aliases = {
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Volume": "volume",
        "Datetime": "time",
        "Date": "time",
        "timestamp": "time",
        "Timestamp": "time",
    }
    frame = frame.rename(columns={key: value for key, value in aliases.items() if key in frame.columns})
    if "time" not in frame.columns:
        frame = frame.reset_index()
        first = frame.columns[0]
        frame = frame.rename(columns={first: "time"})
    frame["time"] = pd.to_datetime(frame["time"], utc=True)
    required = ("open", "high", "low", "close", "volume", "time")
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"V2 signal requires OHLCV columns; missing {missing}")
    return frame.loc[:, required].dropna(subset=["open", "high", "low", "close", "time"]).reset_index(drop=True)


def _primitive(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _primitive(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_primitive(item) for item in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if np.isnan(value) else float(value)
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _public_variant(payload: dict) -> dict:
    alpha = float(payload.get("alpha_score") or 0.0)
    confidence = float(payload.get("confidence") or 0.0)
    if alpha > 0:
        final = "bullish"
    elif alpha < 0:
        final = "bearish"
    else:
        final = "neutral"
    return {
        **_primitive(payload),
        "final": final,
        "score": int(round(max(1.0, min(100.0, 50.0 + 50.0 * alpha)))),
        "confidence": confidence,
    }


def compute_v2_aggregation(
    ticker: str,
    df: pd.DataFrame,
    interval: str = "1h",
) -> dict:
    """Return a legacy-compatible aggregate with V2 actionable as default."""
    frame = _normalise_ohlcv(df)
    if frame.empty:
        raise ValueError("V2 signal cannot run on an empty OHLCV frame")
    horizon = _HORIZON_BY_INTERVAL.get(interval, "1_session")
    analytical_raw, actionable_raw = _v2_signal(
        ticker,
        frame,
        pd.Timestamp(frame["time"].iloc[-1]),
        HORIZONS[horizon],
    )
    analytical = _public_variant(analytical_raw)
    actionable = _public_variant(actionable_raw)
    details = [{
        "engine": "v2",
        "variant": "actionable",
        "horizon": horizon,
        "direction_score": actionable.get("direction_score", 0.0),
        "confidence": actionable.get("confidence", 0.0),
        "actionable": actionable.get("actionable", False),
        "abstain": actionable.get("abstain", True),
        "pattern_count": actionable.get("pattern_count", 0),
        "candidate_count": actionable.get("candidate_count", 0),
        "active_candidate_count": actionable.get("active_candidate_count", 0),
        "aoi_count": actionable.get("aoi_count", 0),
    }]
    return {
        "signal_engine": "v2",
        "final": actionable["final"],
        "score": actionable["score"],
        "details": details,
        "interpretation": (
            f"{ticker}: V2 actionable signal is {actionable['final']} "
            f"with confidence {actionable['confidence']:.3f} ({horizon} horizon)."
        ),
        "v2_analytical": analytical,
        "v2_actionable": actionable,
    }
