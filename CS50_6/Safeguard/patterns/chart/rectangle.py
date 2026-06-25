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
    """
    Normalize input column names to be compatible with:
    - ticker,timestamp,open_price,high_price,low_price,close_price,volume,time_interval,processed_at
    - Ticker, Timestamp, Open, High, Low, Close, Volume ...
    - open/high/low/close
    The output is always normalized to:
    ticker,timestamp,open_price,high_price,low_price,close_price,volume,time_interval,processed_at
    """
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

    numeric_cols = ["open_price", "high_price", "low_price", "close_price", "volume"]
    for col in numeric_cols:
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


def detect(
    df: pd.DataFrame,
    pivot_left: int = 2,
    pivot_right: int = 2,
    min_touches: int = 3,
    max_height_ratio: float = 0.06,
    min_bars: int = 12,
    max_bars: int = 80,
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

        all_pivots = sorted(set(high_pivots + low_pivots))
        for start_idx in range(len(all_pivots)):
            for end_idx in range(start_idx + 1, len(all_pivots)):


                if end_idx - start_idx < 3:
                    continue
                if end_idx - start_idx > 8:
                    break


                s = all_pivots[start_idx]
                e = all_pivots[end_idx]

                width = e - s
                if width < min_bars:
                    continue
                if width > max_bars:
                    break

                highs_in = [i for i in high_pivots if s <= i <= e]
                lows_in = [i for i in low_pivots if s <= i <= e]

                if len(highs_in) < min_touches or len(lows_in) < min_touches:
                    continue

                resistance_vals = np.array([highs[i] for i in highs_in], dtype=float)
                support_vals = np.array([lows[i] for i in lows_in], dtype=float)

                resistance = float(np.mean(resistance_vals))
                support = float(np.mean(support_vals))

                if resistance <= support:
                    continue

                mid_price = (resistance + support) / 2.0
                if mid_price <= 0:
                    continue

                rect_height_ratio = (resistance - support) / mid_price
                #if rect_height_ratio > max_height_ratio:
                    #continue

                max_height_ratio = 0.10

                #if rect_height_ratio < 0.01:
                    #continue

                
                high_dev = np.max(np.abs(resistance_vals - resistance)) / mid_price
                
                low_dev = np.max(np.abs(support_vals - support)) / mid_price

                if high_dev > max_height_ratio / 4:
                    continue
                if low_dev > max_height_ratio / 4:
                    continue

                
                zone_closes = closes[s:e + 1]

                zone_highs = highs[s:e + 1]
                zone_lows = lows[s:e + 1]

                # -------------------------
                # Must not be a strong trend (avoid flag/pennant)
                price_range = np.max(zone_closes) - np.min(zone_closes)
                trend_move = abs(zone_closes[-1] - zone_closes[0])

                if trend_move > price_range * 0.25:
                    continue

                # -------------------------
                # Must have a good mix of up and down moves (avoid strong trends)
                upper = np.max(zone_highs)
                lower = np.min(zone_lows)

                touch_upper = np.mean(zone_highs >= upper * 0.995)
                touch_lower = np.mean(zone_lows <= lower * 1.005)

                if touch_upper < 0.1 or touch_lower < 0.1:
                    continue

                # -------------------------
                # Must have relatively low volatility within the zone (avoid noisy patterns)
                std_ratio = np.std(zone_closes) / (price_range + 1e-6)

                if std_ratio > 0.4:
                    continue







                price_range = np.max(zone_closes) - np.min(zone_closes)
                trend_move = abs(zone_closes[-1] - zone_closes[0])



                
                diffs = np.diff(zone_closes)
                up_ratio = np.mean(diffs > 0)
                down_ratio = np.mean(diffs < 0)


                if min(up_ratio, down_ratio) < 0.35:
                    continue


                up_moves = np.sum(np.diff(zone_closes) > 0)
                down_moves = np.sum(np.diff(zone_closes) < 0)

                balance_ratio = min(up_moves, down_moves) / max(up_moves + down_moves, 1)

                if balance_ratio < 0.4:
                    continue

                if trend_move > price_range * 0.25:
                    continue



                # Trend filter: reject strong trending zones
                trend = abs(zone_closes[-1] - zone_closes[0]) / mid_price
                if trend > 0.02:
                    continue                
                inside_ratio = np.mean((zone_closes <= resistance * 1.002) & (zone_closes >= support * 0.998))
                if inside_ratio < 0.72:
                    continue

                
                breakout_idx = None
                breakout_dir = None
                search_end = min(len(g), e + breakout_lookahead + 1)

                for j in range(e + 1, search_end):
                    if closes[j] > resistance * (1.0 + breakout_buffer):
                        breakout_idx = j
                        breakout_dir = "bullish"
                        break
                    if closes[j] < support * (1.0 - breakout_buffer):
                        breakout_idx = j
                        breakout_dir = "bearish"
                        break

                if breakout_idx is None:
                    continue

                if breakout_idx in used_breakouts:
                    continue
                used_breakouts.add(breakout_idx)

                score = 0
                details = []

                if len(highs_in) >= min_touches:
                    score += 1
                    details.append("multiple_resistance_touches")
                if len(lows_in) >= min_touches:
                    score += 1
                    details.append("multiple_support_touches")
                if rect_height_ratio <= max_height_ratio:
                    score += 1
                    details.append("tight_range")
                if inside_ratio >= 0.7:
                    score += 1
                    details.append("price_contained_in_range")
                if breakout_idx is not None:
                    score += 1
                    details.append(f"{breakout_dir}_breakout_confirmed")

                
                flatness_penalty = (high_dev + low_dev) / 2
                flatness_bonus = max(0.0, 1.0 - flatness_penalty / max(max_height_ratio / 2, 1e-9))
                confidence = round(min(1.0, (score / 5) * 0.8 + 0.2 * flatness_bonus), 4)

                results.append({
                    "ticker": ticker,
                    "pattern_name": "rectangle",
                    "pattern_type": "chart_pattern",
                    "direction": breakout_dir,
                    "pattern_start_time": g.at[s, "timestamp"],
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
                        + f"|resistance={round(resistance, 6)}"
                        + f"|support={round(support, 6)}"
                        + f"|height_ratio={round(rect_height_ratio, 6)}"
                        + f"|inside_ratio={round(float(inside_ratio), 6)}"
                    ),
                })

    if not results:
        return empty_result_df()
    



    
    dedup = []

    for r in sorted(results, key=lambda x: x["pattern_end_time"]):
        if not dedup:
            dedup.append(r)
            continue

        last = dedup[-1]

        # if same pattern and overlapping time, keep the one with longer duration
        if r["pattern_start_time"] <= last["pattern_end_time"]:
            prev_len = last["pattern_end_time"] - last["pattern_start_time"]
            curr_len = r["pattern_end_time"] - r["pattern_start_time"]

            if curr_len > prev_len:
                dedup[-1] = r
            continue

        dedup.append(r)

    results = dedup









    out = pd.DataFrame(results, columns=OUTPUT_COLUMNS)
    out = out.sort_values(["ticker", "signal_time"]).reset_index(drop=True)
    return out


if __name__ == "__main__":
    file_path = "market_data_financial.csv"
    df = pd.read_csv(file_path)
    out = detect(df)
    print(out.head(20))
    print(f"rectangle detections: {len(out)}")