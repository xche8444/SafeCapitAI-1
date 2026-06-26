import os
import pandas as pd


# =========================================================
# Standardize columns
# =========================================================
def standardize_ohlc_columns(df: pd.DataFrame):
    """
    Only standardize OHLC and ticker columns.
    Do NOT rename the time column.

    Returns
    -------
    data : pd.DataFrame
        Data with standardized OHLC column names
    time_col : str
        Original time column name
    """
    data = df.copy()

    original_cols = list(data.columns)
    lower_map = {col.lower().strip(): col for col in original_cols}

    # Find time column, but do not rename it
    time_col = None
    for candidate in ["time", "date", "datetime", "timestamp"]:
        if candidate in lower_map:
            time_col = lower_map[candidate]
            break

    if time_col is None:
        raise ValueError(f"Missing time column. Existing columns: {original_cols}")

    rename_map = {}
    for col in original_cols:
        c = col.lower().strip()

        if c in ["open", "o", "open_price"]:
            rename_map[col] = "open"
        elif c in ["high", "h", "high_price"]:
            rename_map[col] = "high"
        elif c in ["low", "l", "low_price"]:
            rename_map[col] = "low"
        elif c in ["close", "c", "adj close", "adj_close", "close_price"]:
            rename_map[col] = "close"
        elif c in ["ticker", "symbol", "stock", "code"]:
            rename_map[col] = "ticker"

    data = data.rename(columns=rename_map)

    required = ["open", "high", "low", "close"]
    missing = [c for c in required if c not in data.columns]
    if missing:
        print("Current columns:", data.columns.tolist())
        raise ValueError(f"Missing required columns: {missing}")

    if "ticker" not in data.columns:
        data["ticker"] = "UNKNOWN"

    data[time_col] = pd.to_datetime(data[time_col], errors="coerce")

    for col in ["open", "high", "low", "close"]:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    data = data.dropna(subset=[time_col, "open", "high", "low", "close"]).copy()
    data = data.sort_values(["ticker", time_col]).reset_index(drop=True)

    return data, time_col


# =========================================================
# Bearish Engulfing rules
# =========================================================
def is_bullish_candle(open_price, close_price) -> bool:
    return close_price > open_price


def is_bearish_candle(open_price, close_price) -> bool:
    return close_price < open_price


def real_body_size(open_price, close_price) -> float:
    return abs(close_price - open_price)


def is_bearish_engulfing(prev_row: pd.Series, curr_row: pd.Series, min_body_ratio: float = 1.0):
    """
    Strict bearish engulfing core rules:

    Previous candle:
        bullish
    Current candle:
        bearish
    Engulfing body:
        current open >= previous close
        current close <= previous open
    Additional strength:
        current real body >= previous real body * min_body_ratio

    Notes:
    - Focuses on real body engulfing, not wick engulfing
    - Equality is allowed on edges to avoid missing near exact matches
    """
    prev_open = float(prev_row["open"])
    prev_close = float(prev_row["close"])
    curr_open = float(curr_row["open"])
    curr_close = float(curr_row["close"])

    prev_bullish = is_bullish_candle(prev_open, prev_close)
    curr_bearish = is_bearish_candle(curr_open, curr_close)

    prev_body = real_body_size(prev_open, prev_close)
    curr_body = real_body_size(curr_open, curr_close)

    # avoid tiny meaningless bodies
    if prev_body <= 0 or curr_body <= 0:
        return False, {}

    body_engulf = (curr_open >= prev_close) and (curr_close <= prev_open)
    strong_enough = curr_body >= prev_body * min_body_ratio

    matched = prev_bullish and curr_bearish and body_engulf and strong_enough

    details = {
        "prev_body": round(prev_body, 6),
        "curr_body": round(curr_body, 6),
        "body_ratio": round(curr_body / prev_body, 6) if prev_body != 0 else None,
    }

    return matched, details


def score_confidence(details: dict) -> float:
    """
    Confidence is mainly based on how much larger the second body is
    compared with the first body.
    """
    ratio = details.get("body_ratio", 0)

    if ratio is None:
        return 0.0

    if ratio >= 2.0:
        return 1.0
    if ratio >= 1.5:
        return 0.9
    if ratio >= 1.2:
        return 0.8
    if ratio >= 1.0:
        return 0.7
    return 0.5


def build_row(ticker: str, prev_row: pd.Series, curr_row: pd.Series, prev_time, curr_time, details: dict):
    return {
        "ticker": ticker,
        "pattern": "bearish_engulfing",
        "direction": "bearish",
        "pattern_start_time": prev_time,
        "pattern_end_time": curr_time,
        "confidence": round(score_confidence(details), 4),

        "prev_open": float(prev_row["open"]),
        "prev_high": float(prev_row["high"]),
        "prev_low": float(prev_row["low"]),
        "prev_close": float(prev_row["close"]),

        "curr_open": float(curr_row["open"]),
        "curr_high": float(curr_row["high"]),
        "curr_low": float(curr_row["low"]),
        "curr_close": float(curr_row["close"]),

        "prev_body": details.get("prev_body"),
        "curr_body": details.get("curr_body"),
        "body_ratio": details.get("body_ratio"),
    }


# =========================================================
# Output formatting
# =========================================================
def results_to_df(rows, pattern_name="bearish_engulfing") -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=[
            "ticker",
            "pattern",
            "direction",
            "pattern_start_time",
            "pattern_end_time",
            "confidence",
            "prev_open",
            "prev_high",
            "prev_low",
            "prev_close",
            "curr_open",
            "curr_high",
            "curr_low",
            "curr_close",
            "prev_body",
            "curr_body",
            "body_ratio",
        ])

    out = pd.DataFrame(rows)
    if "pattern" not in out.columns:
        out["pattern"] = pattern_name
    return out


# =========================================================
# Main detect interface
# =========================================================
def detect(df: pd.DataFrame) -> pd.DataFrame:
    data, time_col = standardize_ohlc_columns(df)
    all_rows = []

    for ticker, g in data.groupby("ticker"):
        g = g.sort_values(time_col).reset_index(drop=True)

        if len(g) < 2:
            continue

        for i in range(1, len(g)):
            prev_row = g.iloc[i - 1]
            curr_row = g.iloc[i]

            matched, details = is_bearish_engulfing(prev_row, curr_row, min_body_ratio=1.0)

            if matched:
                row = build_row(
                    ticker=ticker,
                    prev_row=prev_row,
                    curr_row=curr_row,
                    prev_time=prev_row[time_col],
                    curr_time=curr_row[time_col],
                    details=details,
                )
                all_rows.append(row)

    result = results_to_df(all_rows, pattern_name="bearish_engulfing")

    if result.empty:
        return result

    result = result.sort_values(
        ["ticker", "pattern_end_time", "confidence"],
        ascending=[True, True, False]
    ).reset_index(drop=True)

    result = result.drop_duplicates(
        subset=["ticker", "pattern_end_time", "direction"],
        keep="first"
    ).reset_index(drop=True)

    return result


# =========================================================
# Standalone test
# =========================================================
if __name__ == "__main__":
    csv_file = "market_data_financial.csv"

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"File not found: {csv_file}")

    df = pd.read_csv(csv_file)
    result = detect(df)

    print("\nBearish Engulfing Detection Results:")
    if result.empty:
        print("No bearish_engulfing detected.")
    else:
        print(result.to_string(index=False))
