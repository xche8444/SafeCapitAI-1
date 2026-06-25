import os
import pandas as pd
import numpy as np


# =========================================================
# Standardize columns
# =========================================================
def standardize_ohlc_columns(df: pd.DataFrame):
    """
    Only standardize OHLC and ticker columns.
    Do NOT rename the time column.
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
# Utility
# =========================================================
def safe_div(a, b):
    if b == 0:
        return np.nan
    return a / b


def score_confidence(left_peak, cup_bottom, right_peak, handle_low, breakout_price):
    cup_depth = safe_div(left_peak - cup_bottom, left_peak)
    rim_similarity = 1.0 - min(abs(left_peak - right_peak) / max(left_peak, 1e-9), 1.0)
    handle_shallow = 1.0 - min(abs(right_peak - handle_low) / max(right_peak - cup_bottom, 1e-9), 1.0)
    breakout_strength = min(max((breakout_price - right_peak) / max(right_peak, 1e-9), 0.0) * 20.0, 1.0)

    components = []
    if not pd.isna(cup_depth):
        if 0.12 <= cup_depth <= 0.35:
            components.append(1.0)
        elif 0.06 <= cup_depth <= 0.45:
            components.append(0.8)
        else:
            components.append(0.4)
    else:
        components.append(0.0)

    components.append(max(0.0, rim_similarity))
    components.append(max(0.0, handle_shallow))
    components.append(max(0.0, breakout_strength))

    return round(float(np.mean(components)), 4)


def is_valid_cup_and_handle(
    left_peak_price,
    cup_bottom_price,
    right_peak_price,
    handle_low_price,
    breakout_price,
    left_peak_idx,
    cup_bottom_idx,
    right_peak_idx,
    handle_low_idx,
    breakout_idx
):
    """
    More practical bullish Cup and Handle rules for your synthetic dataset.
    """
    if not (left_peak_idx < cup_bottom_idx < right_peak_idx < handle_low_idx < breakout_idx):
        return False, {}

    if not (cup_bottom_price < left_peak_price and cup_bottom_price < right_peak_price):
        return False, {}

    if not (handle_low_price < right_peak_price and handle_low_price > cup_bottom_price):
        return False, {}

    cup_depth = safe_div(max(left_peak_price, right_peak_price) - cup_bottom_price, max(left_peak_price, right_peak_price))
    if pd.isna(cup_depth) or not (0.06 <= cup_depth <= 0.50):
        return False, {}

    rim_diff = abs(left_peak_price - right_peak_price) / max(left_peak_price, 1e-9)
    if rim_diff > 0.12:
        return False, {}

    handle_depth_abs = right_peak_price - handle_low_price
    cup_height_abs = max(left_peak_price, right_peak_price) - cup_bottom_price
    handle_depth_ratio = safe_div(handle_depth_abs, cup_height_abs)
    if pd.isna(handle_depth_ratio) or not (0.01 <= handle_depth_ratio <= 0.35):
        return False, {}

    rim_resistance = max(left_peak_price, right_peak_price)
    breakout_margin = (breakout_price - rim_resistance) / max(rim_resistance, 1e-9)
    if breakout_margin < -0.002:
        return False, {}

    left_width = cup_bottom_idx - left_peak_idx
    right_width = right_peak_idx - cup_bottom_idx
    cup_width = right_peak_idx - left_peak_idx
    handle_width = breakout_idx - right_peak_idx

    if left_width < 2 or right_width < 2:
        return False, {}

    if cup_width < 8:
        return False, {}

    if handle_width < 1 or handle_width > max(12, cup_width):
        return False, {}

    width_balance = min(left_width, right_width) / max(left_width, right_width)
    if width_balance < 0.20:
        return False, {}

    details = {
        "left_peak_price": round(float(left_peak_price), 6),
        "cup_bottom_price": round(float(cup_bottom_price), 6),
        "right_peak_price": round(float(right_peak_price), 6),
        "handle_low_price": round(float(handle_low_price), 6),
        "breakout_price": round(float(breakout_price), 6),
        "cup_depth_ratio": round(float(cup_depth), 6),
        "rim_diff_ratio": round(float(rim_diff), 6),
        "handle_depth_ratio": round(float(handle_depth_ratio), 6),
        "cup_width": int(cup_width),
        "handle_width": int(handle_width),
        "breakout_margin": round(float(breakout_margin), 6),
    }
    return True, details


def build_row(
    ticker,
    left_peak,
    cup_bottom,
    right_peak,
    handle_low,
    breakout,
    details
):
    confidence = score_confidence(
        left_peak["price"],
        cup_bottom["price"],
        right_peak["price"],
        handle_low["price"],
        breakout["price"]
    )

    return {
        "ticker": ticker,
        "pattern": "cup_and_handle",
        "direction": "bullish",
        "pattern_start_time": left_peak["time"],
        "pattern_end_time": breakout["time"],
        "confidence": confidence,

        "left_peak_time": left_peak["time"],
        "cup_bottom_time": cup_bottom["time"],
        "right_peak_time": right_peak["time"],
        "handle_low_time": handle_low["time"],
        "breakout_time": breakout["time"],

        "left_peak_price": left_peak["price"],
        "cup_bottom_price": cup_bottom["price"],
        "right_peak_price": right_peak["price"],
        "handle_low_price": handle_low["price"],
        "breakout_price": breakout["price"],

        "cup_depth_ratio": details["cup_depth_ratio"],
        "rim_diff_ratio": details["rim_diff_ratio"],
        "handle_depth_ratio": details["handle_depth_ratio"],
        "cup_width": details["cup_width"],
        "handle_width": details["handle_width"],
        "breakout_margin": details["breakout_margin"],
    }


# =========================================================
# Edge-aware candidate search
# =========================================================

# Sliding window parameters (1-hour data)
# 200 bars ≈ 8 trading days; sufficient to contain a complete Cup & Handle pattern
_WINDOW_SIZE = 200
_WINDOW_STEP = 40   # Slide 40 bars at a time to ensure sufficient overlap between adjacent windows


def _is_local_extreme(values, idx, mode="max", radius=2) -> bool:
    left = max(0, idx - radius)
    right = min(len(values), idx + radius + 1)
    window = values[left:right]

    if mode == "max":
        return values[idx] >= np.max(window) * 0.995
    return values[idx] <= np.min(window) * 1.005


def _scan_single_window(highs, lows, closes, times, ticker, n):
    """
    Scan for Cup & Handle patterns within a fixed-length window.
    Structure: left rim high → cup bottom low → right rim high → handle low → breakout close.
    """
    rows = []

    # Left rim: local high within the first 20% of the window
    left_rim_end = max(4, int(n * 0.20))
    for left_peak_idx in range(0, left_rim_end):
        left_peak_price = float(highs[left_peak_idx])

        if not _is_local_extreme(highs, left_peak_idx, mode="max", radius=2):
            continue
        if left_peak_price < np.max(highs[:left_rim_end]) * 0.985:
            continue

        found_for_left = False  # Only one complete pattern per left rim

        # Cup bottom: between 5 bars after the left rim and the 50% position of the window
        cup_search_end = min(left_peak_idx + int(n * 0.45), n - 6)
        for cup_bottom_idx in range(left_peak_idx + 5, cup_search_end):
            if found_for_left:
                break
            cup_bottom_price = float(lows[cup_bottom_idx])

            if not _is_local_extreme(lows, cup_bottom_idx, mode="min", radius=2):
                continue

            # Right rim: between 5 bars after the cup bottom and the 85% position of the window
            right_start = cup_bottom_idx + 5
            right_end = min(int(n * 0.85) + 2, n - 3)
            if right_start >= right_end:
                continue

            for right_peak_idx in range(right_start, right_end):
                if found_for_left:
                    break
                right_peak_price = float(highs[right_peak_idx])

                if right_peak_idx < int(n * 0.45):
                    continue
                if not _is_local_extreme(highs, right_peak_idx, mode="max", radius=2):
                    continue

                # Handle low: 1–10 bars after the right rim
                for handle_low_idx in range(right_peak_idx + 1, min(right_peak_idx + 10, n - 1)):
                    if found_for_left:
                        break
                    handle_low_price = float(lows[handle_low_idx])

                    # Breakout: 1–8 bars after the handle; stop at the first valid breakout
                    for breakout_idx in range(handle_low_idx + 1, min(handle_low_idx + 8, n)):
                        breakout_price = float(closes[breakout_idx])

                        matched, details = is_valid_cup_and_handle(
                            left_peak_price=left_peak_price,
                            cup_bottom_price=cup_bottom_price,
                            right_peak_price=right_peak_price,
                            handle_low_price=handle_low_price,
                            breakout_price=breakout_price,
                            left_peak_idx=left_peak_idx,
                            cup_bottom_idx=cup_bottom_idx,
                            right_peak_idx=right_peak_idx,
                            handle_low_idx=handle_low_idx,
                            breakout_idx=breakout_idx,
                        )
                        if not matched:
                            continue

                        recovery = (right_peak_price - cup_bottom_price) / max(
                            left_peak_price - cup_bottom_price, 1e-9
                        )
                        if recovery < 0.75:
                            break

                        rows.append(
                            build_row(
                                ticker=ticker,
                                left_peak={"index": left_peak_idx, "time": times[left_peak_idx], "price": left_peak_price},
                                cup_bottom={"index": cup_bottom_idx, "time": times[cup_bottom_idx], "price": cup_bottom_price},
                                right_peak={"index": right_peak_idx, "time": times[right_peak_idx], "price": right_peak_price},
                                handle_low={"index": handle_low_idx, "time": times[handle_low_idx], "price": handle_low_price},
                                breakout={"index": breakout_idx, "time": times[breakout_idx], "price": breakout_price},
                                details=details,
                            )
                        )
                        found_for_left = True  # Only one complete pattern per left rim
                        break
    return rows


def _find_edge_aware_cup_and_handle(g: pd.DataFrame, time_col: str):
    """
    Sliding-window scan for Cup & Handle.
    Takes sub-windows of _WINDOW_SIZE bars, advancing by _WINDOW_STEP,
    and searches each sub-window for the complete "left rim → cup bottom → right rim → handle → breakout" structure.
    Deduplicates by breakout time to prevent adjacent windows from reporting the same pattern.
    """
    total_n = len(g)
    if total_n < 30:
        return []

    highs_all  = g["high"].to_numpy(dtype=float)
    lows_all   = g["low"].to_numpy(dtype=float)
    closes_all = g["close"].to_numpy(dtype=float)
    times_all  = g[time_col].to_numpy()
    ticker     = g["ticker"].iloc[0]

    all_rows = []
    # Deduplicate by (left rim time, right rim time) to prevent adjacent windows from reporting the same pattern
    seen = set()

    for win_start in range(0, total_n - 30, _WINDOW_STEP):
        win_end = min(win_start + _WINDOW_SIZE, total_n)
        wn = win_end - win_start

        if wn < 30:
            continue

        rows = _scan_single_window(
            highs_all[win_start:win_end],
            lows_all[win_start:win_end],
            closes_all[win_start:win_end],
            times_all[win_start:win_end],
            ticker,
            wn,
        )

        for row in rows:
            key = (row["left_peak_time"], row["right_peak_time"])
            if key not in seen:
                seen.add(key)
                all_rows.append(row)

    return all_rows


# =========================================================
# Output formatting
# =========================================================
def results_to_df(rows, pattern_name="cup_and_handle") -> pd.DataFrame:
    if not rows:
        return pd.DataFrame(columns=[
            "ticker",
            "pattern",
            "direction",
            "pattern_start_time",
            "pattern_end_time",
            "confidence",
            "left_peak_time",
            "cup_bottom_time",
            "right_peak_time",
            "handle_low_time",
            "breakout_time",
            "left_peak_price",
            "cup_bottom_price",
            "right_peak_price",
            "handle_low_price",
            "breakout_price",
            "cup_depth_ratio",
            "rim_diff_ratio",
            "handle_depth_ratio",
            "cup_width",
            "handle_width",
            "breakout_margin",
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

    for _, g in data.groupby("ticker", dropna=False):
        g = g.sort_values(time_col).reset_index(drop=True)
        rows = _find_edge_aware_cup_and_handle(g, time_col=time_col)
        all_rows.extend(rows)

    result = results_to_df(all_rows, pattern_name="cup_and_handle")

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


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"File not found: {csv_file}")

    df = pd.read_csv(csv_file)
    result = detect(df)

    print("\nCup and Handle Detection Results:")
    if result.empty:
        print("No cup_and_handle detected.")
    else:
        print(result.to_string(index=False))
