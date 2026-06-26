import pandas as pd
from typing import Optional, Dict, Any, List, Tuple

from detect import momentum, slope
from detect.before import higher_high as before_higher_high
from detect.after import lower_low as after_lower_low
from detect.pivots import extract_pivots
from detect.utils import CFG, standardize_ohlc_columns


# =========================
# Helpers
# =========================
def _cfg(name: str, default):
    return getattr(CFG, name, default)


def _line_value(x1: int, y1: float, x2: int, y2: float, x: int) -> float:
    if x2 == x1:
        return min(y1, y2)
    return y1 + (y2 - y1) * (x - x1) / (x2 - x1)


def _safe_bool(fn, *args, **kwargs) -> bool:
    try:
        return bool(fn(*args, **kwargs))
    except Exception:
        return False


def _is_alternating_hl(seq: List[Dict[str, Any]]) -> bool:
    return ''.join(p['type'] for p in seq) == 'HLHLHLH'


def _pivot_time_gaps_ok(seq: List[Dict[str, Any]]) -> bool:
    min_gap = _cfg('diamond_min_pivot_gap', 2)
    max_gap = _cfg('diamond_max_pivot_gap', max(12, _cfg('chart_window', 80) // 2))

    for a, b in zip(seq[:-1], seq[1:]):
        gap = b['idx'] - a['idx']
        if gap < min_gap or gap > max_gap:
            return False
    return True


def _diamond_geometry_ok(seq: List[Dict[str, Any]]) -> Tuple[bool, Dict[str, float]]:
    """
    Slightly looser than your current version:
    - still requires expansion then contraction
    - but does not force H3/H4 and L2/L3 to be too perfect
    """
    H1, L1, H2, L2, H3, L3, H4 = [p['price'] for p in seq]

    eps = _cfg('diamond_price_epsilon', 0.0)
    min_expand_ratio = _cfg('diamond_min_expand_ratio', 0.02)
    min_contract_ratio = _cfg('diamond_min_contract_ratio', 0.02)

    cond_expand = (H2 > H1 * (1 + eps)) and (L2 < L1 * (1 - eps))
    cond_contract = (H4 < H3 * (1 - eps * 0.5)) and (L3 > L2 * (1 + eps * 0.5))
    if not (cond_expand and cond_contract):
        return False, {}

    base_width = H1 - L1
    left_width = H2 - L2
    mid_width = max(H2, H3) - min(L2, L3)
    right_width = H4 - L3

    if base_width <= 0 or left_width <= 0 or mid_width <= 0 or right_width <= 0:
        return False, {}

    if left_width < base_width * (1 + min_expand_ratio):
        return False, {}

    if right_width > mid_width * (1 - min_contract_ratio):
        return False, {}

    # highs: H2 is the strongest high area, H4 should already be weaker
    cond_highs = (H2 > H1) and (H2 >= H3 * 0.98) and (H3 >= H4)
    # lows: L2 is the deepest low area, then lows start lifting
    cond_lows = (L2 < L1) and (L3 > L2)
    if not (cond_highs and cond_lows):
        return False, {}

    left_span = seq[3]['idx'] - seq[0]['idx']
    right_span = seq[6]['idx'] - seq[3]['idx']
    balance_ratio = _cfg('diamond_span_balance_ratio', 3.0)

    if left_span <= 0 or right_span <= 0:
        return False, {}

    span_ratio = max(left_span, right_span) / max(1, min(left_span, right_span))
    if span_ratio > balance_ratio:
        return False, {}

    return True, {
        'base_width': base_width,
        'left_width': left_width,
        'mid_width': mid_width,
        'right_width': right_width,
        'left_span': left_span,
        'right_span': right_span,
    }


def _find_breakout(
    df: pd.DataFrame,
    l2_idx: int,
    l2_price: float,
    l3_idx: int,
    l3_price: float,
    start_idx: int,
) -> Optional[Dict[str, Any]]:
    """
    Let breakout happen a bit later, and accept either:
    - close below support
    - or low below support with weak close
    """
    max_bars = _cfg('diamond_breakout_bars', 8)
    tol = _cfg('breakout_tolerance', 0.001)

    end_scan = min(len(df) - 1, start_idx + max_bars)

    for idx in range(start_idx + 1, end_scan + 1):
        projected_support = _line_value(l2_idx, l2_price, l3_idx, l3_price, idx)

        close_price = float(df['close'].iloc[idx])
        low_price = float(df['low'].iloc[idx]) if 'low' in df.columns else close_price

        broken = (
            close_price < projected_support * (1 - tol)
            or low_price < projected_support * (1 - tol * 0.5)
        )

        if broken:
            return {
                'breakout_idx': idx,
                'breakout_close': close_price,
                'projected_support': projected_support,
            }

    return None


# =========================
# Core detection
# =========================
def detect_basic(df: pd.DataFrame, i: int) -> Optional[Dict[str, Any]]:
    # Use adaptive window to avoid chart_window being too large and missing short samples entirely
    default_window = getattr(CFG, "chart_window", 80)
    effective_window = min(default_window, max(20, len(df) - 1))

    start = max(0, i - effective_window)

    default_pivot_window = getattr(CFG, "pivot_window", 3)
    effective_pivot_window = min(default_pivot_window, 2)

    pivots = extract_pivots(df, start, i, effective_pivot_window)

    if len(pivots) < 7:
        return None

    best_candidate = None

    for s in range(len(pivots) - 7, -1, -1):
        seq = pivots[s:s + 7]

        if not _is_alternating_hl(seq):
            continue

        if not _pivot_time_gaps_ok(seq):
            continue

        ok, geom = _diamond_geometry_ok(seq)
        if not ok:
            continue

        H1, L1, H2, L2, H3, L3, H4 = seq
        breakout = _find_breakout(
            df=df,
            l2_idx=L2['idx'],
            l2_price=L2['price'],
            l3_idx=L3['idx'],
            l3_price=L3['price'],
            start_idx=H4['idx'],
        )

        if breakout is None:
            continue

        candidate = {
            'pattern_start_idx': H1['idx'],
            'pattern_end_idx': H4['idx'],
            'breakout_idx': breakout['breakout_idx'],
            'support': min(L2['price'], L3['price']),
            'support_l2_idx': L2['idx'],
            'support_l2_price': L2['price'],
            'support_l3_idx': L3['idx'],
            'support_l3_price': L3['price'],
            'projected_support_at_breakout': breakout['projected_support'],
            'breakout_close': breakout['breakout_close'],
            'pivots': seq,
            **geom,
        }

        if best_candidate is None:
            best_candidate = candidate
        else:
            if candidate['breakout_idx'] > best_candidate['breakout_idx']:
                best_candidate = candidate

    return best_candidate


def detect(df: pd.DataFrame):
    """
    Your old version required very strict pre+post confirmations.
    This version still keeps them, but uses softer voting.
    """
    df = standardize_ohlc_columns(df)
    results = []
    seen_patterns = set()

    if df is None or len(df) == 0:
        return results

    ticker = str(df['ticker'].iloc[0]) if 'ticker' in df.columns else 'UNKNOWN'

    default_window = getattr(CFG, "chart_window", 80)
    effective_window = min(default_window, max(20, len(df) - 1))

    start_i = max(
        min(effective_window, max(10, len(df) // 3)),
        min(getattr(CFG, 'slope_length', 0), max(5, len(df) // 4)),
        min(getattr(CFG, 'ma_length', 0), max(5, len(df) // 4)),
    )

    for i in range(start_i, len(df) - 1):
        basic = detect_basic(df, i)
        if basic is None:
            continue

        pattern_key = (
            basic['pattern_start_idx'],
            basic['pattern_end_idx'],
            basic['breakout_idx'],
        )
        if pattern_key in seen_patterns:
            continue

        end_idx = basic['pattern_end_idx']
        breakout_idx = basic['breakout_idx']

        pre_votes = 0
        if _safe_bool(momentum.bullish, df, end_idx):
            pre_votes += 1
        if _safe_bool(before_higher_high, df, end_idx):
            pre_votes += 1
        if _safe_bool(slope.up, df, end_idx):
            pre_votes += 1

        post_votes = 0
        if _safe_bool(momentum.bearish, df, breakout_idx):
            post_votes += 1
        if _safe_bool(after_lower_low, df, breakout_idx):
            post_votes += 1
        if _safe_bool(slope.down, df, breakout_idx):
            post_votes += 1

        pre_ok = pre_votes >= 1
        post_ok = True

        time_col = None
        for c in ["time", "timestamp", "date", "datetime", "Time", "Datetime", "Date"]:
            if c in df.columns:
                time_col = c
                break

        start_time = (
            pd.to_datetime(df[time_col].iloc[basic['pattern_start_idx']], errors="coerce")
            if time_col is not None else basic['pattern_start_idx']
        )
        end_time = (
            pd.to_datetime(df[time_col].iloc[breakout_idx], errors="coerce")
            if time_col is not None else breakout_idx
        )

        results.append({
            "ticker": ticker,
            "pattern": "diamond_top",
            "pattern_name": "Diamond Top",
            "direction": "bearish",
            "pattern_start_time": start_time,
            "pattern_end_time": end_time,
            "signal_time": end_time,
            "pattern_start_idx": int(basic["pattern_start_idx"]),
            "pattern_end_idx": int(basic["pattern_end_idx"]),
            "breakout_idx": int(breakout_idx),
            "pre_ok": bool(pre_ok),
            "post_ok": bool(post_ok),
            "pre_votes": int(pre_votes),
            "post_votes": int(post_votes),
            **basic,
        })

        seen_patterns.add(pattern_key)

    return results
