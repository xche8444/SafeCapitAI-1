import pandas as pd
import numpy as np

from detect.utils import (
    standardize_ohlc_columns,
    results_to_df,
)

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


def _find_pivots(values: np.ndarray, left: int = 2, right: int = 2, mode: str = "high"):
    pivots = []
    n = len(values)

    for i in range(left, n - right):
        center = values[i]
        window = values[i - left:i + right + 1]

        if np.isnan(center) or np.isnan(window).any():
            continue

        if mode == "high":
            if center == np.max(window) and np.sum(window == center) == 1:
                pivots.append(i)
        elif mode == "low":
            if center == np.min(window) and np.sum(window == center) == 1:
                pivots.append(i)
        else:
            raise ValueError("mode must be 'high' or 'low'")

    return pivots


def _fit_line(xs, ys):
    xs = np.asarray(xs, dtype=float)
    ys = np.asarray(ys, dtype=float)

    if len(xs) < 2 or len(ys) < 2:
        return None, None

    m, b = np.polyfit(xs, ys, 1)
    return float(m), float(b)


def _line_value(m: float, b: float, x: float) -> float:
    return m * x + b


def detect(
    df: pd.DataFrame,
    pivot_left: int = 2,
    pivot_right: int = 2,
    min_touches: int = 3,
    min_bars: int = 15,
    max_bars: int = 120,
    convergence_min: float = 0.1,
    max_boundary_error_ratio: float = 0.03,
    breakout_lookahead: int = 20,
    breakout_buffer: float = 0.002,
) -> pd.DataFrame:

    data = _prepare_data(df)
    results = []

    for ticker, g in data.groupby("ticker", sort=False):
        g = g.sort_values("timestamp").reset_index(drop=True)

        highs = g["high_price"].values
        lows = g["low_price"].values
        closes = g["close_price"].values

        high_pivots = _find_pivots(highs, left=pivot_left, right=pivot_right, mode="high")
        low_pivots = _find_pivots(lows, left=pivot_left, right=pivot_right, mode="low")

        if len(high_pivots) < min_touches or len(low_pivots) < min_touches:
            continue

        used_breakouts = set()


        for hs in range(len(high_pivots) - min_touches + 1):
            high_group = high_pivots[hs: hs + min_touches]

            for ls in range(len(low_pivots) - min_touches + 1):
                low_group = low_pivots[ls: ls + min_touches]

                start_idx = min(high_group[0], low_group[0])
                end_idx = max(high_group[-1], low_group[-1])
                width = end_idx - start_idx

                if width < min_bars or width > max_bars:
                    continue

                
                highs_in = [i for i in high_pivots if start_idx <= i <= end_idx]
                lows_in = [i for i in low_pivots if start_idx <= i <= end_idx]

                if len(highs_in) < min_touches or len(lows_in) < min_touches:
                    continue


               
                upper_x = np.array(highs_in, dtype=float)
                upper_y = np.array([highs[i] for i in highs_in], dtype=float)

                lower_x = np.array(lows_in, dtype=float)
                lower_y = np.array([lows[i] for i in lows_in], dtype=float)

                m_up, b_up = _fit_line(upper_x, upper_y)
                m_lo, b_lo = _fit_line(lower_x, lower_y)

                if m_up is None or m_lo is None:
                    continue

                
                if not (m_up > 0 and m_lo > 0):
                    continue


                if m_up < 0 or m_lo < 0:
                    continue
                
                if not (m_lo > m_up):
                    continue

                # slopes must be sufficiently different (avoid channel)
                if abs(m_lo - m_up) < 0.0001:
                    continue


                width_float = float(max(width, 1))
                top_start = _line_value(m_up, b_up, start_idx)
                bot_start = _line_value(m_lo, b_lo, start_idx)
                top_end = _line_value(m_up, b_up, end_idx)
                bot_end = _line_value(m_lo, b_lo, end_idx)

                gap_start = top_start - bot_start
                gap_end = top_end - bot_end


                # gap must shrink significantly (strong convergence)
                if gap_end > gap_start * 0.5:
                    continue

                if gap_start <= 0 or gap_end <= 0:
                    continue


                if (gap_start - gap_end) < gap_start * 0.4:
                    continue 

                convergence = (gap_start - gap_end) / abs(gap_start)
                if convergence < 0.1:
                    continue

                
                mid_price = np.nanmean(g.loc[start_idx:end_idx, "close_price"].values)
                if pd.isna(mid_price) or mid_price <= 0:
                    continue

                # wedge must not be too thick
                height_ratio = gap_start / mid_price
                if height_ratio > 0.08:
                    continue




                upper_errors = [
                    abs(highs[i] - _line_value(m_up, b_up, i)) / mid_price
                    for i in highs_in
                ]
                lower_errors = [
                    abs(lows[i] - _line_value(m_lo, b_lo, i)) / mid_price
                    for i in lows_in
                ]

                if max(upper_errors) > max_boundary_error_ratio:
                    continue
                if max(lower_errors) > max_boundary_error_ratio:
                    continue

                
                inside = []
                for j in range(start_idx, end_idx + 1):
                    upper_bound = _line_value(m_up, b_up, j) * 1.003
                    lower_bound = _line_value(m_lo, b_lo, j) * 0.997
                    inside.append(lower_bound <= closes[j] <= upper_bound)

                inside_ratio = float(np.mean(inside)) if inside else 0.0
                if inside_ratio < 0.7:
                    continue

                #if closes[end_idx] <= closes[start_idx]:
                    #continue                


                trend_up_ratio = np.mean(np.diff(closes[start_idx:end_idx+1]) > 0)

                if trend_up_ratio < 0.55:
                    continue






                breakout_idx = None
                search_end = min(len(g), end_idx + breakout_lookahead + 1)
                for j in range(end_idx + 1, search_end):
                    lower_line_j = _line_value(m_lo, b_lo, j)
                    if closes[j] < lower_line_j * (1.0 - breakout_buffer):
                        breakout_idx = j
                        break

                if breakout_idx is None:
                    continue

                if breakout_idx in used_breakouts:
                    continue
                used_breakouts.add(breakout_idx)

                # avoid overlapping wedges
                if results:
                    last = results[-1]
                    if start_idx <= last["end_index"]:
                        continue


                score = 0
                details = []

                if len(highs_in) >= min_touches:
                    score += 1
                    details.append("multiple_upper_touches")
                if len(lows_in) >= min_touches:
                    score += 1
                    details.append("multiple_lower_touches")
                if m_up > 0 and m_lo > 0:
                    score += 1
                    details.append("both_trendlines_rising")
                if m_lo > m_up and convergence >= convergence_min:
                    score += 1
                    details.append("converging_structure")
                if inside_ratio >= 0.65:
                    score += 1
                    details.append("price_contained_in_wedge")
                if breakout_idx is not None:
                    score += 1
                    details.append("bearish_breakdown_confirmed")

                
                avg_err = (float(np.mean(upper_errors)) + float(np.mean(lower_errors))) / 2.0
                fit_bonus = max(0.0, 1.0 - avg_err / max(max_boundary_error_ratio, 1e-9))
                convergence_bonus = min(1.0, convergence / max(convergence_min, 1e-9))
                confidence = round(min(1.0, (score / 6) * 0.75 + 0.15 * fit_bonus + 0.10 * convergence_bonus), 4)

                results.append({
                    "ticker": ticker,
                    "pattern_name": "rising_wedge",
                    "pattern_type": "chart_pattern",
                    "direction": "bearish",

                    "start_index": start_idx,
                    "end_index": breakout_idx,


                    "pattern_start_time": g.at[start_idx, "timestamp"],
                    "pattern_end_time": g.at[breakout_idx, "timestamp"],
                    "signal_time": g.at[breakout_idx, "timestamp"],
                    "open_price": g.at[breakout_idx, "open_price"],
                    "high_price": g.at[breakout_idx, "high_price"],
                    "low_price": g.at[breakout_idx, "low_price"],
                    "close_price": g.at[breakout_idx, "close_price"],
                    "volume": g.at[breakout_idx, "volume"],
                    "time_interval": g.at[breakout_idx, "time_interval"],
                    "processed_at": g.at[breakout_idx, "processed_at"],
                    "confidence": confidence,
                    "rule_score": score,
                    "rule_details": (
                        "|".join(details)
                        + f"|upper_slope={round(m_up, 8)}"
                        + f"|lower_slope={round(m_lo, 8)}"
                        + f"|gap_start={round(gap_start, 6)}"
                        + f"|gap_end={round(gap_end, 6)}"
                        + f"|inside_ratio={round(inside_ratio, 6)}"
                    ),
                })

    if not results:
        return empty_result_df()

    out = pd.DataFrame(results, columns=OUTPUT_COLUMNS)
    out = out.sort_values(["ticker", "signal_time"]).reset_index(drop=True)
    return out


if __name__ == "__main__":
    file_path = "market_data_financial.csv"
    df = pd.read_csv(file_path)
    out = detect(df)
    print(out.head(20))
    print(f"rising_wedge detections: {len(out)}")