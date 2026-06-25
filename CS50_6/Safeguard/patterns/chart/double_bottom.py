import os
import pandas as pd
import numpy as np

# ── Double Bottom detection parameters ──────────────────────
_PIVOT_LEFT             = 3
_PIVOT_RIGHT            = 3
_BOTTOM_DIFF_THRESH     = 0.06
_NECKLINE_HEIGHT_THRESH = 0.04
_WIDTH_BALANCE_THRESH   = 0.30
_MIN_TOTAL_WIDTH        = 12
_MIN_SIDE_WIDTH         = 4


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
# Pivot detection
# =========================================================
def is_pivot_high(highs, i, left=2, right=2):
    center = highs[i]
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if highs[j] >= center:
            return False
    return True


def is_pivot_low(lows, i, left=2, right=2):
    center = lows[i]
    for j in range(i - left, i + right + 1):
        if j == i:
            continue
        if lows[j] <= center:
            return False
    return True


def detect_pivots(df: pd.DataFrame, time_col: str, left=2, right=2) -> pd.DataFrame:
    highs = df["high"].values
    lows = df["low"].values
    times = df[time_col].values

    pivots = []

    for i in range(left, len(df) - right):
        if is_pivot_high(highs, i, left, right):
            pivots.append({
                "index": i,
                "time": times[i],
                "price": float(highs[i]),
                "type": "H"
            })
        elif is_pivot_low(lows, i, left, right):
            pivots.append({
                "index": i,
                "time": times[i],
                "price": float(lows[i]),
                "type": "L"
            })

    if not pivots:
        return pd.DataFrame(columns=["index", "time", "price", "type"])

    piv = pd.DataFrame(pivots).sort_values("index").reset_index(drop=True)

    cleaned = []
    for _, row in piv.iterrows():
        row_dict = row.to_dict()

        if not cleaned:
            cleaned.append(row_dict)
        else:
            prev = cleaned[-1]
            if row["type"] == prev["type"]:
                if row["type"] == "H":
                    if row["price"] > prev["price"]:
                        cleaned[-1] = row_dict
                else:
                    if row["price"] < prev["price"]:
                        cleaned[-1] = row_dict
            else:
                cleaned.append(row_dict)

    return pd.DataFrame(cleaned)


# =========================================================
# Double Bottom rules
# =========================================================
def safe_div(a, b):
    if b == 0:
        return np.nan
    return a / b


def score_confidence(bottom1, neckline, bottom2, breakout):
    bottom_similarity = 1.0 - min(abs(bottom1 - bottom2) / max(abs(bottom1), 1e-9), 1.0)
    bounce_strength = min(max((neckline - min(bottom1, bottom2)) / max(abs(neckline), 1e-9), 0.0) * 5.0, 1.0)
    breakout_strength = min(max((breakout - neckline) / max(abs(neckline), 1e-9), 0.0) * 20.0, 1.0)

    return round(float(np.mean([
        max(0.0, bottom_similarity),
        max(0.0, bounce_strength),
        max(0.0, breakout_strength)
    ])), 4)


def is_valid_double_bottom(
    bottom1_price,
    neckline_price,
    bottom2_price,
    breakout_price,
    bottom1_idx,
    neckline_idx,
    bottom2_idx,
    breakout_idx
):
    """
    Sequence:
        L -> H -> L -> H
    meaning:
        first bottom -> neckline -> second bottom -> breakout

    Rules:
    1. Two bottoms should be close in price
    2. Neckline should be clearly above both bottoms
    3. Breakout should move above neckline
    4. Pattern width should be reasonable
    """
    if not (bottom1_idx < neckline_idx < bottom2_idx < breakout_idx):
        return False, {}

    if not (neckline_price > bottom1_price and neckline_price > bottom2_price):
        return False, {}

    bottom_diff_ratio = abs(bottom1_price - bottom2_price) / max(abs(bottom1_price), 1e-9)
    if bottom_diff_ratio > _BOTTOM_DIFF_THRESH:
        return False, {}

    trough_to_neckline = neckline_price - min(bottom1_price, bottom2_price)
    neckline_height_ratio = safe_div(trough_to_neckline, max(abs(neckline_price), 1e-9))
    if pd.isna(neckline_height_ratio) or neckline_height_ratio < _NECKLINE_HEIGHT_THRESH:
        return False, {}

    if breakout_price < neckline_price:
        return False, {}

    breakout_margin = (breakout_price - neckline_price) / max(abs(neckline_price), 1e-9)
    if breakout_margin < 0.0:
        return False, {}

    left_width = neckline_idx - bottom1_idx
    right_width = bottom2_idx - neckline_idx
    total_width = breakout_idx - bottom1_idx

    if left_width < _MIN_SIDE_WIDTH or right_width < _MIN_SIDE_WIDTH:
        return False, {}

    if total_width < _MIN_TOTAL_WIDTH:
        return False, {}

    width_balance = min(left_width, right_width) / max(left_width, right_width)
    if width_balance < _WIDTH_BALANCE_THRESH:
        return False, {}

    details = {
        "bottom1_price": round(float(bottom1_price), 6),
        "neckline_price": round(float(neckline_price), 6),
        "bottom2_price": round(float(bottom2_price), 6),
        "breakout_price": round(float(breakout_price), 6),
        "bottom_diff_ratio": round(float(bottom_diff_ratio), 6),
        "neckline_height_ratio": round(float(neckline_height_ratio), 6),
        "breakout_margin": round(float(breakout_margin), 6),
        "pattern_width": int(total_width),
    }

    return True, details


def build_row(ticker, bottom1, neckline, bottom2, breakout, details):
    confidence = score_confidence(
        bottom1["price"],
        neckline["price"],
        bottom2["price"],
        breakout["price"]
    )

    return {
        "ticker": ticker,
        "pattern": "double_bottom",
        "direction": "bullish",
        "pattern_start_time": bottom1["time"],
        "pattern_end_time": breakout["time"],
        "confidence": confidence,

        "bottom1_time": bottom1["time"],
        "neckline_time": neckline["time"],
        "bottom2_time": bottom2["time"],
        "breakout_time": breakout["time"],

        "bottom1_price": bottom1["price"],
        "neckline_price": neckline["price"],
        "bottom2_price": bottom2["price"],
        "breakout_price": breakout["price"],

        "bottom_diff_ratio": details["bottom_diff_ratio"],
        "neckline_height_ratio": details["neckline_height_ratio"],
        "breakout_margin": details["breakout_margin"],
        "pattern_width": details["pattern_width"],
    }


def evaluate_sequences(pivots: pd.DataFrame, ticker: str):
    rows = []

    if len(pivots) < 4:
        return rows

    for i in range(len(pivots) - 3):
        seq = pivots.iloc[i:i + 4].reset_index(drop=True)
        pivot_types = "".join(seq["type"].tolist())

        if pivot_types != "LHLH":
            continue

        bottom1 = seq.iloc[0]
        neckline = seq.iloc[1]
        bottom2 = seq.iloc[2]
        breakout = seq.iloc[3]

        matched, details = is_valid_double_bottom(
            bottom1_price=bottom1["price"],
            neckline_price=neckline["price"],
            bottom2_price=bottom2["price"],
            breakout_price=breakout["price"],
            bottom1_idx=bottom1["index"],
            neckline_idx=neckline["index"],
            bottom2_idx=bottom2["index"],
            breakout_idx=breakout["index"],
        )

        if matched:
            rows.append(build_row(
                ticker=ticker,
                bottom1=bottom1,
                neckline=neckline,
                bottom2=bottom2,
                breakout=breakout,
                details=details
            ))

    return rows


# =========================================================
# Output formatting
# =========================================================
def results_to_df(rows, pattern_name="double_bottom") -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=[
            "ticker",
            "pattern",
            "direction",
            "pattern_start_time",
            "pattern_end_time",
            "confidence",
            "bottom1_time",
            "neckline_time",
            "bottom2_time",
            "breakout_time",
            "bottom1_price",
            "neckline_price",
            "bottom2_price",
            "breakout_price",
            "bottom_diff_ratio",
            "neckline_height_ratio",
            "breakout_margin",
            "pattern_width",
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

        if len(g) < 15:
            continue

        pivots = detect_pivots(g, time_col=time_col, left=_PIVOT_LEFT, right=_PIVOT_RIGHT)
        if len(pivots) < 4:
            continue

        rows = evaluate_sequences(pivots, ticker)
        all_rows.extend(rows)

    result = results_to_df(all_rows, pattern_name="double_bottom")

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

    print("\nDouble Bottom Detection Results:")
    if result.empty:
        print("No double_bottom detected.")
    else:
        print(result.to_string(index=False))