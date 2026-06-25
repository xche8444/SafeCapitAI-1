import pandas as pd
import numpy as np


REQUIRED_COLUMNS = [
    "ticker",
    "timestamp",
    "open_price",
    "high_price",
    "low_price",
    "close_price",
    "volume",
    "time_interval",
    "processed_at",
]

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


# TA Lib like rolling windows
BODY_SHORT_PERIOD = 10
SHADOW_SHORT_PERIOD = 10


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


def _trend_context(prior_closes: pd.Series) -> str:
    vals = prior_closes.dropna().values
    if len(vals) < 4:
        return "neutral"

    if vals[-4] < vals[-3] < vals[-2] < vals[-1]:
        return "after_uptrend"
    if vals[-4] > vals[-3] > vals[-2] > vals[-1]:
        return "after_downtrend"
    return "neutral"


def _add_features(g: pd.DataFrame) -> pd.DataFrame:
    g = g.copy()

    g["real_body"] = (g["close_price"] - g["open_price"]).abs()
    g["upper_shadow"] = g["high_price"] - g[["open_price", "close_price"]].max(axis=1)
    g["lower_shadow"] = g[["open_price", "close_price"]].min(axis=1) - g["low_price"]
    g["candle_range"] = g["high_price"] - g["low_price"]

    # Use only prior candles for averages
    g["avg_body_short"] = (
        g["real_body"].shift(1).rolling(BODY_SHORT_PERIOD, min_periods=BODY_SHORT_PERIOD).mean()
    )
    g["avg_shadow_short_upper"] = (
        g["upper_shadow"].shift(1).rolling(SHADOW_SHORT_PERIOD, min_periods=SHADOW_SHORT_PERIOD).mean()
    )
    g["avg_shadow_short_lower"] = (
        g["lower_shadow"].shift(1).rolling(SHADOW_SHORT_PERIOD, min_periods=SHADOW_SHORT_PERIOD).mean()
    )

    return g

def _is_spinning_top(row):
    body = row["real_body"]
    upper_shadow = row["upper_shadow"]
    lower_shadow = row["lower_shadow"]
    candle_range = row["candle_range"]

    avg_body_short = row["avg_body_short"]
    avg_upper_short = row["avg_shadow_short_upper"]
    avg_lower_short = row["avg_shadow_short_lower"]

    if pd.isna(avg_body_short) or pd.isna(avg_upper_short) or pd.isna(avg_lower_short):
        return False, [], 0

    if candle_range <= 0:
        return False, [], 0

    details = []
    score = 0

    cond_small_body = body <= avg_body_short
    if cond_small_body:
        score += 1
        details.append("body_short_vs_prior_avg")

    cond_upper_present = upper_shadow > 0 and upper_shadow >= 0.5 * avg_upper_short
    if cond_upper_present:
        score += 1
        details.append("upper_shadow_present")

    cond_lower_present = lower_shadow > 0 and lower_shadow >= 0.5 * avg_lower_short
    if cond_lower_present:
        score += 1
        details.append("lower_shadow_present")

    cond_body_not_dominant = body <= 0.33 * candle_range
    if cond_body_not_dominant:
        score += 1
        details.append("body_not_dominant")

    bigger_shadow = max(upper_shadow, lower_shadow)
    smaller_shadow = min(upper_shadow, lower_shadow)
    cond_mild_balance = bigger_shadow > 0 and smaller_shadow >= 0.20 * bigger_shadow
    if cond_mild_balance:
        score += 1
        details.append("mild_shadow_balance")

    is_match = (
        cond_small_body
        and cond_upper_present
        and cond_lower_present
        and cond_body_not_dominant
        and cond_mild_balance
    )

    return is_match, details, score

def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = _prepare_data(df)
    results = []

    for ticker, g in data.groupby("ticker", sort=False):
        g = g.sort_values("timestamp").reset_index(drop=True)
        g = _add_features(g)

        warmup = max(BODY_SHORT_PERIOD, SHADOW_SHORT_PERIOD)

        for i in range(warmup, len(g)):
            row = g.iloc[i]

            is_match, details, score = _is_spinning_top(row)
            if not is_match:
                continue

            trend_ctx = _trend_context(g.loc[max(0, i - 4): i - 1, "close_price"])
            details = details + [trend_ctx]

            confidence = round(score / 5, 4)

            results.append({
                "ticker": ticker,
                "pattern_name": "spinning_top",
                "pattern_type": "candlestick",
                "direction": "neutral",
                "pattern_start_time": g.at[i, "timestamp"],
                "pattern_end_time": g.at[i, "timestamp"],
                "signal_time": g.at[i, "timestamp"],
                "open_price": row["open_price"],
                "high_price": row["high_price"],
                "low_price": row["low_price"],
                "close_price": row["close_price"],
                "volume": g.at[i, "volume"],
                "time_interval": g.at[i, "time_interval"],
                "processed_at": g.at[i, "processed_at"],
                "confidence": confidence,
                "rule_score": score,
                "rule_details": "|".join(details),
            })

    if not results:
        return empty_result_df()

    return pd.DataFrame(results, columns=OUTPUT_COLUMNS)


if __name__ == "__main__":
    file_path = "market_data_financial.csv"
    df = pd.read_csv(file_path)
    out = detect(df)
    print(out.head(20))
    print(f"spinning_top detections: {len(out)}")