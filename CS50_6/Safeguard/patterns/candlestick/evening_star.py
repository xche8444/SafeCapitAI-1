import os
import numpy as np
import pandas as pd


PATTERN_NAME = "evening_star"
DEFAULT_PENETRATION = 0.3

OUTPUT_COLUMNS = [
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
]


def empty_result_df() -> pd.DataFrame:
    return pd.DataFrame(columns=OUTPUT_COLUMNS)


def _force_string_series(s: pd.Series) -> pd.Series:
    return s.astype("object").where(~s.isna(), "").astype(str)


def _first_existing(columns, candidates):
    for c in candidates:
        if c in columns:
            return c
    return None


def standardize_ohlc_columns(df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()

    col_map = {}

    ticker_col = _first_existing(data.columns, ["ticker", "Ticker", "symbol", "Symbol"])
    time_col = _first_existing(
        data.columns,
        ["timestamp", "time", "Time", "Datetime", "datetime", "Date", "date"]
    )
    open_col = _first_existing(data.columns, ["open", "Open", "open_price", "Open_price", "OpenPrice"])
    high_col = _first_existing(data.columns, ["high", "High", "high_price", "High_price", "HighPrice"])
    low_col = _first_existing(data.columns, ["low", "Low", "low_price", "Low_price", "LowPrice"])
    close_col = _first_existing(data.columns, ["close", "Close", "close_price", "Close_price", "ClosePrice"])
    volume_col = _first_existing(data.columns, ["volume", "Volume", "vol", "Vol"])
    interval_col = _first_existing(data.columns, ["time_interval", "interval", "timeframe"])
    processed_col = _first_existing(data.columns, ["processed_at", "processedtime", "created_at", "updated_at"])

    if ticker_col is not None:
        col_map[ticker_col] = "ticker"
    if time_col is not None:
        col_map[time_col] = "timestamp"
    if open_col is not None:
        col_map[open_col] = "open"
    if high_col is not None:
        col_map[high_col] = "high"
    if low_col is not None:
        col_map[low_col] = "low"
    if close_col is not None:
        col_map[close_col] = "close"
    if volume_col is not None:
        col_map[volume_col] = "volume"
    if interval_col is not None:
        col_map[interval_col] = "time_interval"
    if processed_col is not None:
        col_map[processed_col] = "processed_at"

    data = data.rename(columns=col_map)

    required_cols = ["open", "high", "low", "close"]
    missing = [c for c in required_cols if c not in data.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if "timestamp" not in data.columns:
        data["timestamp"] = pd.RangeIndex(start=0, stop=len(data), step=1)

    if "ticker" not in data.columns:
        data["ticker"] = ""
    else:
        data["ticker"] = _force_string_series(data["ticker"])

    if "volume" not in data.columns:
        data["volume"] = np.nan

    if "time_interval" not in data.columns:
        data["time_interval"] = np.nan

    if "processed_at" not in data.columns:
        data["processed_at"] = pd.NaT

    return data


def _real_body(o: float, c: float) -> float:
    return abs(c - o)


def _real_body_gap_up(curr_o: float, curr_c: float, prev_o: float, prev_c: float) -> bool:
    """
    Approximate TA_REALBODYGAPUP(curr, prev):
    current real body low > previous real body high
    """
    curr_body_low = min(curr_o, curr_c)
    prev_body_high = max(prev_o, prev_c)
    return curr_body_low > prev_body_high


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = standardize_ohlc_columns(df).copy()

    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")
    if "processed_at" in data.columns:
        data["processed_at"] = pd.to_datetime(data["processed_at"], errors="coerce")

    data = data.dropna(subset=["open", "high", "low", "close"]).copy()

    if data.empty:
        return empty_result_df()

    if data["timestamp"].isna().all():
        data["timestamp"] = pd.RangeIndex(start=0, stop=len(data), step=1)

    if "ticker" not in data.columns:
        data["ticker"] = ""
    data["ticker"] = _force_string_series(data["ticker"])

    data = data.sort_values(
        by=["ticker", "timestamp"],
        na_position="last",
        kind="stable"
    ).reset_index(drop=True)

    results = []

    for ticker, g in data.groupby("ticker", dropna=False, sort=False):
        g = g.copy()
        g["ticker"] = _force_string_series(g["ticker"])
        g = g.sort_values(
            by=["timestamp"],
            na_position="last",
            kind="stable"
        ).reset_index(drop=True)

        if len(g) < 13:
            continue

        o = g["open"].astype(float).to_numpy()
        h = g["high"].astype(float).to_numpy()
        l = g["low"].astype(float).to_numpy()
        c = g["close"].astype(float).to_numpy()
        times = g["timestamp"].to_numpy()

        real_bodies = np.abs(c - o)

        for i in range(12, len(g)):
            i1 = i - 2
            i2 = i - 1
            i3 = i

            body1_window = real_bodies[i1 - 10:i1]
            body2_window = real_bodies[i2 - 10:i2]
            body3_window = real_bodies[i3 - 10:i3]

            if len(body1_window) < 10 or len(body2_window) < 10 or len(body3_window) < 10:
                continue

            body1 = _real_body(o[i1], c[i1])
            body2 = _real_body(o[i2], c[i2])
            body3 = _real_body(o[i3], c[i3])

            body_long_avg_1 = float(np.mean(body1_window))
            body_short_avg_2 = float(np.mean(body2_window))
            body_short_avg_3 = float(np.mean(body3_window))

            if any(np.isnan(x) or x <= 0 for x in [body_long_avg_1, body_short_avg_2, body_short_avg_3]):
                continue

            # TA-Lib style approximation for CDLEVENINGSTAR
            # 1. first candle: long bullish
            cond1 = (
                c[i1] > o[i1] and
                body1 > body_long_avg_1
            )

            # 2. second candle: short body and real body gap up
            cond2 = (
                body2 <= body_short_avg_2 and
                _real_body_gap_up(o[i2], c[i2], o[i1], c[i1])
            )

            # 3. third candle: bearish and body longer than short threshold
            cond3 = (
                c[i3] < o[i3] and
                body3 > body_short_avg_3
            )

            # 4. close penetrates first candle by default penetration 0.3
            cond4 = (
                c[i3] < c[i1] - body1 * DEFAULT_PENETRATION
            )

            if not (cond1 and cond2 and cond3 and cond4):
                continue

            score = int(cond1) + int(cond2) + int(cond3) + int(cond4)
            confidence = round(score / 4, 4)

            details = []
            if cond1:
                details.append("first_long_white_talib")
            if cond2:
                details.append("second_short_gap_up_talib")
            if cond3:
                details.append("third_black_longer_than_short_talib")
            if cond4:
                details.append("penetration_0_3_talib")

            results.append({
                "ticker": str(ticker),
                "pattern_name": PATTERN_NAME,
                "pattern_type": "candlestick",
                "direction": "bearish",
                "pattern_start_time": pd.to_datetime(times[i1], errors="coerce"),
                "pattern_end_time": pd.to_datetime(times[i3], errors="coerce"),
                "signal_time": pd.to_datetime(times[i3], errors="coerce"),
                "open_price": float(o[i3]),
                "high_price": float(h[i3]),
                "low_price": float(l[i3]),
                "close_price": float(c[i3]),
                "volume": g.at[i3, "volume"] if "volume" in g.columns else np.nan,
                "time_interval": g.at[i3, "time_interval"] if "time_interval" in g.columns else np.nan,
                "processed_at": g.at[i3, "processed_at"] if "processed_at" in g.columns else pd.NaT,
                "confidence": confidence,
                "rule_score": score,
                "rule_details": "|".join(details),
            })

    if not results:
        return empty_result_df()

    result_df = pd.DataFrame(results)

    if result_df is None or len(result_df) == 0:
        return empty_result_df()

    if "ticker" not in result_df.columns:
        result_df["ticker"] = ""
    result_df["ticker"] = _force_string_series(result_df["ticker"])

    for col in OUTPUT_COLUMNS:
        if col not in result_df.columns:
            result_df[col] = np.nan

    result_df = result_df[OUTPUT_COLUMNS].copy()
    result_df["ticker"] = _force_string_series(result_df["ticker"])

    for tcol in ["pattern_start_time", "pattern_end_time", "signal_time", "processed_at"]:
        if tcol in result_df.columns:
            result_df[tcol] = pd.to_datetime(result_df[tcol], errors="coerce")

    result_df = result_df.sort_values(
        by=["ticker", "pattern_end_time"],
        na_position="last",
        kind="stable"
    ).reset_index(drop=True)

    return result_df


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"{csv_file} not found")

    df = pd.read_csv(csv_file)
    result = detect(df)

    print(result.head(20))
    print(f"\nTotal {PATTERN_NAME} detections: {len(result)}")