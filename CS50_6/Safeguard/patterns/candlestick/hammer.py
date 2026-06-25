import pandas as pd
import numpy as np

from detect.utils import standardize_ohlc_columns, results_to_df


PATTERN_NAME = "hammer"


def _fix_columns(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()

    rename_map = {
        "open_price": "open",
        "high_price": "high",
        "low_price": "low",
        "close_price": "close",
        "timestamp": "time",
    }

    for src, dst in rename_map.items():
        if src in data.columns and dst not in data.columns:
            data[dst] = data[src]

    return data


def _get_ticker_value(df: pd.DataFrame) -> str:
    if "ticker" in df.columns and len(df) > 0:
        val = df["ticker"].iloc[0]
        return "" if pd.isna(val) else str(val)
    return ""


def _real_body(open_, close_) -> float:
    return abs(close_ - open_)


def _upper_shadow(open_, high_, close_) -> float:
    return high_ - max(open_, close_)


def _lower_shadow(open_, low_, close_) -> float:
    return min(open_, close_) - low_


def _avg_real_body(df: pd.DataFrame, idx: int, period: int = 10) -> float:
    start = idx - period
    bodies = (df["close"].iloc[start:idx] - df["open"].iloc[start:idx]).abs()
    return float(bodies.mean())


def _avg_high_low(df: pd.DataFrame, idx: int, period: int) -> float:
    start = idx - period
    ranges = df["high"].iloc[start:idx] - df["low"].iloc[start:idx]
    return float(ranges.mean())


def _is_hammer_talib(df: pd.DataFrame, idx: int) -> bool:
    """
    TA-Lib CDLHAMMER logic:

    real body < average(BodyShort, previous 10 real bodies)
    lower shadow > average(ShadowLong, current real body)
    upper shadow < average(ShadowVeryShort, previous 10 high-low ranges * 0.1)
    min(open, close) <= previous low + average(Near, previous 5 high-low ranges * 0.2)

    TA-Lib does not check downtrend here.
    """
    open_ = float(df.at[idx, "open"])
    high_ = float(df.at[idx, "high"])
    low_ = float(df.at[idx, "low"])
    close_ = float(df.at[idx, "close"])

    prev_low = float(df.at[idx - 1, "low"])

    body = _real_body(open_, close_)
    lower = _lower_shadow(open_, low_, close_)
    upper = _upper_shadow(open_, high_, close_)

    body_short_avg = _avg_real_body(df, idx, period=10)
    shadow_long_threshold = body  # TA_ShadowLong default: real body, avgPeriod=0, factor=1.0
    shadow_very_short_threshold = _avg_high_low(df, idx, period=10) * 0.1
    near_threshold = _avg_high_low(df, idx - 1, period=5) * 0.2

    cond_small_body = body < body_short_avg
    cond_long_lower = lower > shadow_long_threshold
    cond_very_short_upper = upper < shadow_very_short_threshold
    cond_body_near_prev_low = min(open_, close_) <= (prev_low + near_threshold)

    return bool(
        cond_small_body
        and cond_long_lower
        and cond_very_short_upper
        and cond_body_near_prev_low
    )


def _build_result(df: pd.DataFrame, time_col: str, idx: int) -> dict:
    open_ = float(df.at[idx, "open"])
    high_ = float(df.at[idx, "high"])
    low_ = float(df.at[idx, "low"])
    close_ = float(df.at[idx, "close"])

    body = _real_body(open_, close_)
    lower = _lower_shadow(open_, low_, close_)
    upper = _upper_shadow(open_, high_, close_)

    body_short_avg = _avg_real_body(df, idx, period=10)
    shadow_very_short_threshold = _avg_high_low(df, idx, period=10) * 0.1
    near_threshold = _avg_high_low(df, idx - 1, period=5) * 0.2
    prev_low = float(df.at[idx - 1, "low"])

    score = 0
    details = []

    if body < body_short_avg:
        score += 1
        details.append("small_real_body_talib")

    if lower > body:
        score += 1
        details.append("long_lower_shadow_talib")

    if upper < shadow_very_short_threshold:
        score += 1
        details.append("very_short_upper_shadow_talib")

    if min(open_, close_) <= (prev_low + near_threshold):
        score += 1
        details.append("body_near_prev_low_talib")

    confidence = round(score / 4, 4)

    return {
        "ticker": _get_ticker_value(df),
        "pattern_name": PATTERN_NAME,
        "pattern_type": "candlestick",
        "direction": "bullish",
        "pattern_start_time": df.at[idx, time_col],
        "pattern_end_time": df.at[idx, time_col],
        "signal_time": df.at[idx, time_col],
        "open_price": open_,
        "high_price": high_,
        "low_price": low_,
        "close_price": close_,
        "volume": df.at[idx, "volume"] if "volume" in df.columns else np.nan,
        "time_interval": df.at[idx, "time_interval"] if "time_interval" in df.columns else np.nan,
        "processed_at": df.at[idx, "processed_at"] if "processed_at" in df.columns else pd.NaT,
        "confidence": confidence,
        "rule_score": score,
        "rule_details": "|".join(details),
    }


def _detect_one_ticker(df: pd.DataFrame, time_col: str) -> list:
    df = df.reset_index(drop=True).copy()
    results = []

    # Need 10 previous bars for BodyShort / ShadowVeryShort
    # Need previous candle and 5-bar Near window on i-1
    start_idx = max(10, 6)

    for i in range(start_idx, len(df)):
        if _is_hammer_talib(df, i):
            results.append(_build_result(df, time_col, i))

    return results


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = _fix_columns(df)
    data = standardize_ohlc_columns(data).copy()

    time_col = "time"
    if time_col not in data.columns:
        raise ValueError("Missing required time column: timestamp/time")

    data[time_col] = pd.to_datetime(data[time_col], errors="coerce")
    if "processed_at" in data.columns:
        data["processed_at"] = pd.to_datetime(data["processed_at"], errors="coerce")

    needed = [time_col, "open", "high", "low", "close"]
    data = data.dropna(subset=needed).copy()

    if "volume" not in data.columns:
        data["volume"] = np.nan
    if "time_interval" not in data.columns:
        data["time_interval"] = np.nan
    if "processed_at" not in data.columns:
        data["processed_at"] = pd.NaT
    if "ticker" not in data.columns:
        data["ticker"] = ""

    data = data.sort_values(["ticker", time_col]).reset_index(drop=True)

    results = []

    for _, g in data.groupby("ticker", sort=False):
        g = g.sort_values(time_col).reset_index(drop=True)
        if len(g) == 0:
            continue
        results.extend(_detect_one_ticker(g.copy(), time_col))

    result_df = results_to_df(results)

    if result_df is None or len(result_df) == 0:
        return pd.DataFrame(columns=[
            "ticker",
            "pattern_name",
            "pattern_type",
            "direction",
            "pattern_start_time",
            "pattern_end_time",
            "signal_time",
            "open_price",
            "high_price",
            "low_price",
            "close_price",
            "volume",
            "time_interval",
            "processed_at",
            "confidence",
            "rule_score",
            "rule_details",
        ])

    if "ticker" not in result_df.columns:
        result_df["ticker"] = ""
    else:
        result_df["ticker"] = result_df["ticker"].fillna("").astype(str)

    return result_df


if __name__ == "__main__":
    df = pd.read_csv("market_data_financial.csv")
    out = detect(df)
    print(out.tail(20))
    print(f"hammer detections: {len(out)}")