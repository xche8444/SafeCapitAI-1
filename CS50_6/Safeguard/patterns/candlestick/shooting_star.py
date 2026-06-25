import pandas as pd
import numpy as np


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


def _prepare_data(df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("detect(df) expects a pandas DataFrame.")

    data = df.copy()
    normalized = {str(c).strip().lower(): c for c in data.columns}

    alias_map = {
        "ticker": ["ticker", "symbol", "code"],
        "timestamp": ["timestamp", "datetime", "date", "time"],
        "open_price": ["open_price", "open", "openprice"],
        "high_price": ["high_price", "high", "highprice"],
        "low_price": ["low_price", "low", "lowprice"],
        "close_price": ["close_price", "close", "adj_close", "closeprice"],
        "volume": ["volume", "vol"],
        "time_interval": ["time_interval", "interval", "timeframe"],
        "processed_at": ["processed_at", "processedtime", "created_at", "updated_at"],
    }

    rename_dict = {}
    missing = []

    for target_col, aliases in alias_map.items():
        found = None
        for a in aliases:
            if a in normalized:
                found = normalized[a]
                break
        if found is None:
            if target_col in ["volume", "time_interval", "processed_at"]:
                continue
            missing.append(target_col)
        else:
            rename_dict[found] = target_col

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    data = data.rename(columns=rename_dict)

    if "volume" not in data.columns:
        data["volume"] = np.nan
    if "time_interval" not in data.columns:
        data["time_interval"] = np.nan
    if "processed_at" not in data.columns:
        data["processed_at"] = pd.NaT

    data["timestamp"] = pd.to_datetime(data["timestamp"], errors="coerce")
    data["processed_at"] = pd.to_datetime(data["processed_at"], errors="coerce")

    for col in ["open_price", "high_price", "low_price", "close_price", "volume"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    data = data.dropna(
        subset=["ticker", "timestamp", "open_price", "high_price", "low_price", "close_price"]
    ).copy()

    data = data.sort_values(["ticker", "timestamp"]).reset_index(drop=True)
    return data


def _real_body(o: float, c: float) -> float:
    return abs(c - o)


def _upper_shadow(o: float, h: float, c: float) -> float:
    return h - max(o, c)


def _lower_shadow(o: float, l: float, c: float) -> float:
    return min(o, c) - l


def _body_gap_up(curr_open: float, curr_close: float, prev_open: float, prev_close: float) -> bool:
    curr_body_low = min(curr_open, curr_close)
    prev_body_high = max(prev_open, prev_close)
    return curr_body_low > prev_body_high


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = _prepare_data(df)
    results = []

    for ticker, g in data.groupby("ticker", sort=False):
        g = g.sort_values("timestamp").reset_index(drop=True)

        opens = g["open_price"].astype(float).values
        highs = g["high_price"].astype(float).values
        lows = g["low_price"].astype(float).values
        closes = g["close_price"].astype(float).values

        real_bodies = np.abs(closes - opens)
        high_low_ranges = highs - lows

        for i in range(10, len(g)):
            o = float(opens[i])
            h = float(highs[i])
            l = float(lows[i])
            c = float(closes[i])

            prev_o = float(opens[i - 1])
            prev_c = float(closes[i - 1])

            body = _real_body(o, c)
            upper = _upper_shadow(o, h, c)
            lower = _lower_shadow(o, l, c)

            # TA-Lib style approximation:
            # 1. small real body < previous 10 real body average
            body_short_avg = float(np.mean(real_bodies[i - 10:i]))

            # 2. long upper shadow > current real body
            shadow_long_threshold = body

            # 3. very short lower shadow < 10% of previous 10 high-low average
            shadow_very_short_avg = float(np.mean(high_low_ranges[i - 10:i])) * 0.1

            # 4. real body gap up vs previous candle real body
            small_real_body = body < body_short_avg
            long_upper_shadow = upper > shadow_long_threshold
            very_short_lower_shadow = lower < shadow_very_short_avg
            real_body_gap_up = _body_gap_up(o, c, prev_o, prev_c)

            if not (
                small_real_body
                and long_upper_shadow
                and very_short_lower_shadow
                and real_body_gap_up
            ):
                continue

            score = 0
            details = []

            if small_real_body:
                score += 1
                details.append("small_real_body_talib")
            if long_upper_shadow:
                score += 1
                details.append("long_upper_shadow_talib")
            if very_short_lower_shadow:
                score += 1
                details.append("very_short_lower_shadow_talib")
            if real_body_gap_up:
                score += 1
                details.append("real_body_gap_up_talib")

            confidence = round(score / 4, 4)

            results.append({
                "ticker": str(ticker) if pd.notna(ticker) else "",
                "pattern_name": "shooting_star",
                "pattern_type": "candlestick",
                "direction": "bearish",
                "pattern_start_time": g.at[i, "timestamp"],
                "pattern_end_time": g.at[i, "timestamp"],
                "signal_time": g.at[i, "timestamp"],
                "open_price": o,
                "high_price": h,
                "low_price": l,
                "close_price": c,
                "volume": g.at[i, "volume"],
                "time_interval": g.at[i, "time_interval"],
                "processed_at": g.at[i, "processed_at"],
                "confidence": confidence,
                "rule_score": score,
                "rule_details": "|".join(details),
            })

    if not results:
        return empty_result_df()

    result_df = pd.DataFrame(results)

    if result_df.empty:
        return empty_result_df()

    if "ticker" not in result_df.columns:
        result_df["ticker"] = ""
    else:
        result_df["ticker"] = result_df["ticker"].fillna("").astype(str)

    for col in OUTPUT_COLUMNS:
        if col not in result_df.columns:
            result_df[col] = np.nan

    result_df = result_df[OUTPUT_COLUMNS].copy()

    result_df["ticker"] = result_df["ticker"].fillna("").astype(str)
    result_df["pattern_name"] = result_df["pattern_name"].fillna("shooting_star")
    result_df["pattern_type"] = result_df["pattern_type"].fillna("candlestick")
    result_df["direction"] = result_df["direction"].fillna("bearish")

    for tcol in ["pattern_start_time", "pattern_end_time", "signal_time", "processed_at"]:
        result_df[tcol] = pd.to_datetime(result_df[tcol], errors="coerce")

    result_df = result_df.sort_values(
        ["ticker", "pattern_end_time"],
        na_position="last"
    ).reset_index(drop=True)

    return result_df


if __name__ == "__main__":
    file_path = "market_data_financial.csv"
    df = pd.read_csv(file_path)
    out = detect(df)
    print(out.head(20))
    print(f"shooting_star detections: {len(out)}")