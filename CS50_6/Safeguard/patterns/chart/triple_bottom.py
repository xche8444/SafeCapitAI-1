import pandas as pd
import numpy as np

from detect.pivots import extract_pivots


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


def _to_pivot_ready(df: pd.DataFrame) -> pd.DataFrame:
    """Prepare standardized columns for pivot detection."""
    data = df.copy()
    data["high"] = data["high_price"]
    data["low"] = data["low_price"]
    data["open"] = data["open_price"]
    data["close"] = data["close_price"]
    data["time"] = data["timestamp"]
    return data


def _find_triple_bottom_segments(
    data: pd.DataFrame,
    pivot_left: int,
    pivot_right: int,
) -> list[tuple[dict, dict, dict, dict, dict]]:
    pivots = extract_pivots(data, 0, len(data) - 1, pivot_window=max(pivot_left, pivot_right))
    if len(pivots) < 5:
        return []

    segments = []
    for i in range(len(pivots) - 4):
        block = pivots[i:i + 5]
        seq = ''.join(p['type'] for p in block)
        if seq != 'LHLHL':
            continue
        segments.append(tuple(block))
    return segments


def _is_prior_downtrend(closes: np.ndarray, lookback: int = 8) -> bool:
    if len(closes) < lookback:
        return False

    window = closes[-lookback:]
    if window[-1] >= window[0]:
        return False

    downward_steps = np.sum(np.diff(window) < 0)
    return downward_steps >= max(2, lookback // 2)


def _confirm_breakout(
    closes: np.ndarray,
    start_idx: int,
    neckline: float,
    breakout_buffer: float,
    breakout_confirm_bars: int,
    breakout_lookahead: int,
) -> int | None:
    if start_idx + 1 >= len(closes):
        return None

    end_search = min(len(closes), start_idx + breakout_lookahead + 1)
    threshold = neckline * (1.0 + breakout_buffer)

    for j in range(start_idx + 1, end_search):
        if closes[j] <= threshold:
            continue
        confirm_end = j + breakout_confirm_bars
        if confirm_end > len(closes):
            break
        if all(closes[k] > threshold for k in range(j, confirm_end)):
            return j
    return None


def detect(
    df: pd.DataFrame,
    pivot_left: int = 2,
    pivot_right: int = 2,
    price_tolerance: float = 0.05,
    min_rebound: float = 0.03,
    min_gap: int = 4,
    max_gap: int = 80,
    breakout_lookahead: int = 20,
    breakout_buffer: float = 0.002,
    breakout_confirm_bars: int = 2,
) -> pd.DataFrame:
    data = _prepare_data(df)
    results = []

    for ticker, g in data.groupby("ticker", sort=False):
        g = g.sort_values("timestamp").reset_index(drop=True)
        if len(g) < 10:
            continue

        pivot_ready = _to_pivot_ready(g)
        triples = _find_triple_bottom_segments(pivot_ready, pivot_left, pivot_right)
        if not triples:
            continue

        closes = g["close_price"].to_numpy(dtype=float)
        used_breakouts = set()

        for b1, h1_pivot, b2, h2_pivot, b3 in triples:
            i1, i2, i3 = b1["idx"], b2["idx"], b3["idx"]
            if not (min_gap <= i2 - i1 <= max_gap and min_gap <= i3 - i2 <= max_gap):
                continue

            l1, l2, l3 = b1["price"], b2["price"], b3["price"]
            bottom_mean = np.mean([l1, l2, l3])
            if bottom_mean <= 0:
                continue

            bottoms_close = (
                abs(l1 - l2) / bottom_mean <= price_tolerance and
                abs(l2 - l3) / bottom_mean <= price_tolerance and
                abs(l1 - l3) / bottom_mean <= price_tolerance
            )
            if not bottoms_close:
                continue

            h1_idx, h2_idx = h1_pivot["idx"], h2_pivot["idx"]
            h1, h2 = h1_pivot["price"], h2_pivot["price"]
            if h1 <= 0 or h2 <= 0:
                continue

            neckline = (h1 + h2) / 2.0
            if abs(h1 - h2) / max(h1, h2) > price_tolerance * 1.5:
                continue

            rebound1 = (h1 - min(l1, l2)) / bottom_mean
            rebound2 = (h2 - min(l2, l3)) / bottom_mean
            if rebound1 < min_rebound or rebound2 < min_rebound:
                continue

            prior_window = g.loc[max(0, i1 - 8): i1 - 1, "close_price"].to_numpy(dtype=float)
            if not _is_prior_downtrend(prior_window, lookback=min(8, len(prior_window))):
                continue

            # Ensure there is no premature false breakout through the neckline within the pattern
            if any(
                closes[j] > neckline * (1.0 + breakout_buffer)
                for j in range(i2 + 1, min(i3 + 1, len(closes)))
            ):
                continue

            breakout_idx = _confirm_breakout(
                closes, i3, neckline, breakout_buffer,
                breakout_confirm_bars, breakout_lookahead
            )
            if breakout_idx is None or breakout_idx in used_breakouts:
                continue
            used_breakouts.add(breakout_idx)

            score = 0
            details = []

            score += 1
            details.append("three_bottoms_aligned")
            score += 1
            details.append("neckline_aligned")
            score += 1
            details.append("intermediate_rebounds_valid")
            score += 1
            details.append("prior_downtrend")
            score += 1
            details.append("neckline_breakout_confirmed")

            max_dev = max(
                abs(l1 - bottom_mean),
                abs(l2 - bottom_mean),
                abs(l3 - bottom_mean),
            ) / bottom_mean
            similarity_bonus = max(0.0, 1.0 - max_dev / max(price_tolerance, 1e-9))
            confidence = round(min(1.0, (score / 5) * 0.8 + 0.2 * similarity_bonus), 4)

            results.append({
                "ticker": ticker,
                "pattern_name": "triple_bottom",
                "pattern_type": "chart_pattern",
                "direction": "bullish",
                "pattern_start_time": g.at[i1, "timestamp"],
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
                    + f"|l1={round(l1, 6)}"
                    + f"|l2={round(l2, 6)}"
                    + f"|l3={round(l3, 6)}"
                    + f"|h1={round(h1, 6)}"
                    + f"|h2={round(h2, 6)}"
                    + f"|neckline={round(neckline, 6)}"
                    + f"|t_l1={g.at[i1, 'timestamp']}"
                    + f"|t_l2={g.at[i2, 'timestamp']}"
                    + f"|t_l3={g.at[i3, 'timestamp']}"
                    + f"|t_h1={g.at[h1_idx, 'timestamp']}"
                    + f"|t_h2={g.at[h2_idx, 'timestamp']}"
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
    print(f"triple_bottom detections: {len(out)}")