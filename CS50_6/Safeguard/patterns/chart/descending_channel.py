import os
import numpy as np
import pandas as pd


PATTERN_NAME = "descending_channel"


def standardize_ohlc_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Standardize common OHLC column names to:
    ['time', 'open', 'high', 'low', 'close', 'ticker']
    """
    data = df.copy()

    rename_map = {}
    for col in data.columns:
        c = str(col).strip().lower()
        if c in ["time", "datetime", "date", "timestamp"]:
            rename_map[col] = "time"
        elif c in ["open", "o", "open_price"]:
            rename_map[col] = "open"
        elif c in ["high", "h", "high_price"]:
            rename_map[col] = "high"
        elif c in ["low", "l", "low_price"]:
            rename_map[col] = "low"
        elif c in ["close", "c", "adj close", "adj_close", "close_price"]:
            rename_map[col] = "close"
        elif c in ["ticker", "symbol", "stock", "code"]:
            rename_map[col] = "ticker"
        elif c in ["volume", "vol"]:
            rename_map[col] = "volume"

    data = data.rename(columns=rename_map)

    required = {"open", "high", "low", "close"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if "time" not in data.columns:
        data["time"] = pd.RangeIndex(start=0, stop=len(data), step=1)

    if "ticker" not in data.columns:
        data["ticker"] = "UNKNOWN"

    data["time"] = pd.to_datetime(data["time"], errors="coerce")
    return data


def results_to_df(results):
    if not results:
        return pd.DataFrame(columns=[
            "ticker",
            "pattern_name",
            "pattern_start_time",
            "pattern_end_time",
            "pattern_direction",
            "pattern_type",
            "confidence",
            "start_index",
            "end_index",
        ])
    return pd.DataFrame(results)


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


def extract_pivots(df: pd.DataFrame, left=2, right=2):
    highs = df["high"].values
    lows = df["low"].values

    pivot_highs = []
    pivot_lows = []

    for i in range(left, len(df) - right):
        if is_pivot_high(highs, i, left, right):
            pivot_highs.append((i, highs[i]))
        if is_pivot_low(lows, i, left, right):
            pivot_lows.append((i, lows[i]))

    return pivot_highs, pivot_lows


def fit_line(points):
    if len(points) < 2:
        return None, None
    xs = np.array([p[0] for p in points], dtype=float)
    ys = np.array([p[1] for p in points], dtype=float)
    m, b = np.polyfit(xs, ys, 1)
    return float(m), float(b)


def line_value(m, b, x):
    return m * x + b


def relative_distance(actual, expected):
    if expected == 0:
        return np.inf
    return abs(actual - expected) / abs(expected)


def deduplicate_overlaps(results):
    if not results:
        return results

    rank_map = {"high": 3, "medium": 2, "low": 1}

    results = sorted(
        results,
        key=lambda x: (
            x["ticker"],
            x["pattern_end_time"],
            -rank_map.get(x["confidence"], 0),
        )
    )

    deduped = []
    seen = set()
    for row in results:
        key = (row["ticker"], row["pattern_end_time"])
        if key in seen:
            continue
        seen.add(key)
        deduped.append(row)

    return deduped


def _score_channel(
    upper_slope,
    lower_slope,
    upper_points,
    lower_points,
    upper_b,
    lower_b,
    close_series,
    start_idx,
    end_idx
):
    slope_similarity = 1.0 - min(abs(upper_slope - lower_slope) / max(abs(upper_slope), abs(lower_slope), 1e-9), 1.0)

    fit_errors = []
    for x, y in upper_points:
        fit_errors.append(relative_distance(y, line_value(upper_slope, upper_b, x)))
    for x, y in lower_points:
        fit_errors.append(relative_distance(y, line_value(lower_slope, lower_b, x)))

    fit_error = np.mean(fit_errors) if fit_errors else 1.0
    fit_score = max(0.0, 1.0 - fit_error / 0.03)

    inside_count = 0
    total_count = end_idx - start_idx + 1
    for i in range(start_idx, end_idx + 1):
        upper_now = line_value(upper_slope, upper_b, i)
        lower_now = line_value(lower_slope, lower_b, i)
        price = close_series.iloc[i]
        if lower_now * (1 - 0.01) <= price <= upper_now * (1 + 0.01):
            inside_count += 1

    inside_ratio = inside_count / max(total_count, 1)

    score = (
        0.30 * slope_similarity +
        0.30 * fit_score +
        0.40 * inside_ratio
    )

    return float(max(0.0, min(score, 1.0)))


def _detect_one_ticker(
    df: pd.DataFrame,
    pivot_left=2,
    pivot_right=2,
    min_bars=20,
    max_bars=80,
    min_high_points=4,
    min_low_points=4,
    slope_tolerance_ratio=0.15,
    touch_tolerance=0.01,
    inside_ratio_threshold=0.95
):
    """
    Mirror of the improved ascending channel logic:
    1. Pivot highs must be decreasing
    2. Pivot lows must be decreasing
    3. Upper/lower lines must both slope down
    4. Two lines should be roughly parallel
    5. Most closes should stay inside the channel
    """
    results = []
    if len(df) < min_bars:
        return results

    df = df.sort_values("time").reset_index(drop=True)
    pivot_highs, pivot_lows = extract_pivots(df, left=pivot_left, right=pivot_right)

    if len(pivot_highs) < min_high_points or len(pivot_lows) < min_low_points:
        return results

    close_series = df["close"]

    for start_idx in range(0, len(df) - min_bars + 1):
        max_end = min(len(df) - 1, start_idx + max_bars - 1)
        min_end = start_idx + min_bars - 1

        for end_idx in range(min_end, max_end + 1):
            ups = [(i, p) for i, p in pivot_highs if start_idx <= i <= end_idx]
            lows = [(i, p) for i, p in pivot_lows if start_idx <= i <= end_idx]

            if len(ups) < min_high_points or len(lows) < min_low_points:
                continue

            up_prices = [p for _, p in ups]
            low_prices = [p for _, p in lows]

            if not all(up_prices[k] < up_prices[k - 1] for k in range(1, len(up_prices))):
                continue
            if not all(low_prices[k] < low_prices[k - 1] for k in range(1, len(low_prices))):
                continue

            upper_slope, upper_b = fit_line(ups)
            lower_slope, lower_b = fit_line(lows)

            if upper_slope is None or lower_slope is None:
                continue

            if upper_slope >= 0 or lower_slope >= 0:
                continue

            slope_base = max(abs(upper_slope), abs(lower_slope), 1e-9)
            slope_gap_ratio = abs(upper_slope - lower_slope) / slope_base
            if slope_gap_ratio > slope_tolerance_ratio:
                continue

            valid_order = True
            for x in [start_idx, (start_idx + end_idx) // 2, end_idx]:
                upper_val = line_value(upper_slope, upper_b, x)
                lower_val = line_value(lower_slope, lower_b, x)
                if upper_val <= lower_val:
                    valid_order = False
                    break
            if not valid_order:
                continue

            touch_ok = True
            for x, y in ups:
                pred = line_value(upper_slope, upper_b, x)
                if relative_distance(y, pred) > touch_tolerance:
                    touch_ok = False
                    break
            if not touch_ok:
                continue

            for x, y in lows:
                pred = line_value(lower_slope, lower_b, x)
                if relative_distance(y, pred) > touch_tolerance:
                    touch_ok = False
                    break
            if not touch_ok:
                continue

            inside_count = 0
            total_count = end_idx - start_idx + 1
            for i in range(start_idx, end_idx + 1):
                upper_now = line_value(upper_slope, upper_b, i)
                lower_now = line_value(lower_slope, lower_b, i)
                price = close_series.iloc[i]

                if lower_now * (1 - 0.01) <= price <= upper_now * (1 + 0.01):
                    inside_count += 1

            inside_ratio = inside_count / max(total_count, 1)
            if inside_ratio < inside_ratio_threshold:
                continue

            mid_x = (start_idx + end_idx) / 2
            width = line_value(upper_slope, upper_b, mid_x) - line_value(lower_slope, lower_b, mid_x)
            width_ratio = width / max(abs(close_series.iloc[end_idx]), 1e-9)

            if width_ratio <= 0 or width_ratio < 0.015 or width_ratio > 0.25:
                continue

            score = _score_channel(
                upper_slope=upper_slope,
                lower_slope=lower_slope,
                upper_points=ups,
                lower_points=lows,
                upper_b=upper_b,
                lower_b=lower_b,
                close_series=close_series,
                start_idx=start_idx,
                end_idx=end_idx,
            )

            confidence = (
                "high" if score >= 0.85 else
                "medium" if score >= 0.70 else
                "low"
            )

            results.append({
                "ticker": df["ticker"].iloc[0],
                "pattern_name": PATTERN_NAME,
                "pattern_start_time": df["time"].iloc[start_idx],
                "pattern_end_time": df["time"].iloc[end_idx],
                "pattern_direction": "bearish",
                "pattern_type": "continuation_or_reversal",
                "confidence": confidence,
                "start_index": int(start_idx),
                "end_index": int(end_idx),
            })

    return deduplicate_overlaps(results)


def detect(df: pd.DataFrame) -> pd.DataFrame:
    data = standardize_ohlc_columns(df)

    needed = ["time", "open", "high", "low", "close", "ticker"]
    data = data[needed].copy()
    data = data.dropna(subset=["open", "high", "low", "close"])

    if data.empty:
        return results_to_df([])

    all_results = []

    for _, g in data.groupby("ticker", dropna=False):
        g = g.sort_values("time").reset_index(drop=True)
        ticker_results = _detect_one_ticker(g)
        all_results.extend(ticker_results)

    return results_to_df(all_results)


if __name__ == "__main__":
    csv_file = "market_data_financial.csv"

    if not os.path.exists(csv_file):
        raise FileNotFoundError(f"{csv_file} not found")

    df = pd.read_csv(csv_file)
    result = detect(df)

    print(result.head(20))
    print(f"\nTotal {PATTERN_NAME} detections: {len(result)}")
