"""
test/pattern/test_chart.py — Chart pattern family integration test
================================================================
Sources integrated:
  - test_patterns_lingyi.py   (Double Top/Bottom, H&S, Inv H&S, Triple Top
                                custom detector + PARAMS + dedicated visualization)
  - tune_patterns.py           (Triple Bottom, Ascending/Descending/Symmetrical
                                Triangle, Flag — synthetic data recall/FPR benchmark)
  - classic_patterns_visual_test.py (Diamond Bottom, Megaphone, Rectangle,
                                Rising/Falling Wedge — data.csv + conflict resolution + visualization)

Note: XZON_1.py (Pennant, Cup&Handle, Channels, Diamond Top) depends on
    synthetic_ohlc_samples.csv which is not in the project; that section is not integrated here.

Output:
  Terminal printout + pattern_test_output/ (PNG)
    + test/pattern/test_chart_results.csv

Usage (from the CS50_6/ directory):
    python Safeguard/test/pattern/test_chart.py
    python Safeguard/test/pattern/test_chart.py --skip-lingyi
    python Safeguard/test/pattern/test_chart.py --skip-synthetic
    python Safeguard/test/pattern/test_chart.py --skip-classic
    python Safeguard/test/pattern/test_chart.py --ticker AAPL MSFT
================================================================
"""
import sys
import os
import argparse
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

warnings.filterwarnings("ignore")

SAFEGUARD = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEST_DIR  = os.path.dirname(os.path.abspath(__file__))
ROOT      = os.path.dirname(SAFEGUARD)
sys.path.insert(0, SAFEGUARD)

from dotenv import load_dotenv
load_dotenv(os.path.join(SAFEGUARD, ".env"))
from db.connection import get_connection
from detect.utils import standardize_ohlc_columns
import patterns.chart.triple_top as _triple_top_mod

OUTPUT_DIR = os.path.join(ROOT, "pattern_test_output")
os.makedirs(OUTPUT_DIR, exist_ok=True)
CSV_PATH = os.path.join(TEST_DIR, "test_chart_results.csv")

_csv_records: list[dict] = []

# ════════════════════════════════════════════════════════════════
#  PARAMS (fully preserved from test_patterns_lingyi.py original)
# ════════════════════════════════════════════════════════════════
PARAMS = {
    "double_top": {
        "pivot_left": 3, "pivot_right": 3,
        "top_diff_thresh": 0.06, "neckline_depth_thresh": 0.04,
        "width_balance_thresh": 0.30, "min_total_width": 12, "min_side_width": 4,
    },
    "double_bottom": {
        "pivot_left": 3, "pivot_right": 3,
        "bottom_diff_thresh": 0.06, "neckline_height_thresh": 0.04,
        "width_balance_thresh": 0.30, "min_total_width": 12, "min_side_width": 4,
    },
    "head_shoulders": {
        "pivot_left": 3, "pivot_right": 3, "prior_lookback": 12,
        "min_gain": 0.02, "shoulder_similarity": 0.08,
        "head_prominence": 0.015, "trough_similarity": 0.06,
        "leg_min": 2, "leg_max": 50, "rs_max_ratio": 1.06, "breakdown_lookahead": 10,
    },
    "inv_head_shoulders": {
        "pivot_left": 3, "pivot_right": 3, "prior_lookback": 12,
        "min_drop": 0.015, "shoulder_similarity": 0.08,
        "head_depth": 0.015, "peak_similarity": 0.06,
        "leg_min": 2, "leg_max": 50, "rs_min_ratio": 0.94, "breakout_lookahead": 10,
    },
    "triple_top": {
        "pivot_left": 3, "top_tolerance": 0.04, "support_tolerance": 0.03,
        "min_retracement": 0.02, "min_peak_bars": 3, "max_peak_bars": 60,
        "peak_symmetry_tolerance": 0.6, "breakout_tolerance": 0.005, "breakout_window": 10,
    },
}

# Tuning parameters from tune_patterns.py (final version)
TUNE_PARAMS = {
    "triple_bottom": {
        "pivot_left": 2, "pivot_right": 2, "price_tolerance": 0.05,
        "min_rebound": 0.03, "min_gap": 4, "max_gap": 80,
        "breakout_lookahead": 20, "breakout_buffer": 0.002, "breakout_confirm_bars": 2,
    },
    "ascending_triangle": {
        "pivot_left": 2, "pivot_right": 2, "min_bars": 24, "max_bars": 80,
        "min_high_points": 5, "min_low_points": 5,
        "resistance_flat_threshold": 0.009,
        "low_touch_tolerance": 0.01, "high_touch_tolerance": 0.01,
        "inside_ratio_threshold": 0.90, "breakout_ready_threshold": 0.02,
    },
    "descending_triangle": {
        "window": 30, "support_zone_ratio": 0.015,
        "max_support_slope_ratio": 0.15, "min_resistance_r2": 0.55, "min_support_touches": 3,
    },
    "flag": {
        "pole_window": 10, "flag_window": 15, "min_pole_return": 0.04,
        "max_flag_retrace": 0.45, "min_flag_r2": 0.50,
    },
}

# Synthetic data benchmark (from tune_patterns_tuning_report.md)
SYNTHETIC_BENCHMARKS = {
    "triple_bottom":        {"valid": 149, "total_valid": 150, "invalid": 0, "total_invalid": 50},
    "ascending_triangle":   {"valid": 150, "total_valid": 150, "invalid": 0, "total_invalid": 50},
    "descending_triangle":  {"valid": 150, "total_valid": 150, "invalid": 0, "total_invalid": 50},
    "symmetrical_triangle": {"valid": 150, "total_valid": 150, "invalid": 1, "total_invalid": 50},
    "flag":                 {"valid": 150, "total_valid": 150, "invalid": 0, "total_invalid": 50},
}


# ════════════════════════════════════════════════════════════════
#  DB data fetch
# ════════════════════════════════════════════════════════════════

def fetch_market_data(ticker: str, time_interval: str = "1h", limit: int = 800) -> pd.DataFrame:
    sql = """
        SELECT ticker, timestamp, open_price, high_price, low_price, close_price, volume
        FROM market_data
        WHERE ticker = %s AND time_interval = %s
        ORDER BY timestamp ASC LIMIT %s
    """
    conn = get_connection()
    try:
        df = pd.read_sql(sql, conn, params=(ticker, time_interval, limit))
    finally:
        conn.close()
    if df.empty:
        return df
    df = df.rename(columns={
        "open_price": "open", "high_price": "high",
        "low_price":  "low",  "close_price": "close",
    })
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df.sort_values("timestamp").reset_index(drop=True)


def fetch_all_tickers(time_interval: str = "1h") -> list:
    sql = "SELECT DISTINCT ticker FROM market_data WHERE time_interval = %s ORDER BY ticker"
    conn = get_connection()
    try:
        df = pd.read_sql(sql, conn, params=(time_interval,))
    finally:
        conn.close()
    return df["ticker"].tolist()


# ════════════════════════════════════════════════════════════════
#  Lingyi detector (fully preserved from test_patterns_lingyi.py original implementation)
# ════════════════════════════════════════════════════════════════

def _detect_pivots(df: pd.DataFrame, left: int, right: int) -> pd.DataFrame:
    highs = df["high"].values; lows = df["low"].values; times = df["timestamp"].values
    raw = []
    for i in range(left, len(df) - right):
        window = list(range(i - left, i + right + 1))
        is_high = all(highs[j] < highs[i] for j in window if j != i)
        is_low  = all(lows[j]  > lows[i]  for j in window if j != i)
        if is_high:
            raw.append({"idx": i, "time": times[i], "price": float(highs[i]), "type": "H"})
        elif is_low:
            raw.append({"idx": i, "time": times[i], "price": float(lows[i]),  "type": "L"})
    if not raw:
        return pd.DataFrame(columns=["idx", "time", "price", "type"])
    cleaned = []
    for p in raw:
        if not cleaned:
            cleaned.append(p)
        elif p["type"] == cleaned[-1]["type"]:
            if p["type"] == "H" and p["price"] > cleaned[-1]["price"]: cleaned[-1] = p
            elif p["type"] == "L" and p["price"] < cleaned[-1]["price"]: cleaned[-1] = p
        else:
            cleaned.append(p)
    return pd.DataFrame(cleaned)


def detect_double_top(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    P = params["double_top"]; pivots = _detect_pivots(df, P["pivot_left"], P["pivot_right"])
    if len(pivots) < 4: return pd.DataFrame()
    rows = []
    for i in range(len(pivots) - 3):
        seq = pivots.iloc[i:i+4].reset_index(drop=True)
        if "".join(seq["type"].tolist()) != "HLHL": continue
        top1, neck, top2, bkdn = seq.iloc[0], seq.iloc[1], seq.iloc[2], seq.iloc[3]
        if not (neck["price"] < top1["price"] and neck["price"] < top2["price"]): continue
        if bkdn["price"] > neck["price"]: continue
        top_diff = abs(top1["price"] - top2["price"]) / max(top1["price"], 1e-9)
        if top_diff > P["top_diff_thresh"]: continue
        depth = (max(top1["price"], top2["price"]) - neck["price"]) / max(neck["price"], 1e-9)
        if depth < P["neckline_depth_thresh"]: continue
        lw = neck["idx"] - top1["idx"]; rw = top2["idx"] - neck["idx"]
        tw = bkdn["idx"] - top1["idx"]
        if lw < P["min_side_width"] or rw < P["min_side_width"] or tw < P["min_total_width"]: continue
        if min(lw, rw) / max(lw, rw) < P["width_balance_thresh"]: continue
        top_sim  = 1.0 - min(top_diff, 1.0)
        pullback = min(depth * 5.0, 1.0)
        bkdn_str = min((neck["price"] - bkdn["price"]) / max(neck["price"], 1e-9) * 20.0, 1.0)
        confidence = round(float(np.mean([top_sim, pullback, bkdn_str])), 4)
        rows.append({
            "ticker": df["ticker"].iloc[0], "pattern": "double_top", "direction": "bearish",
            "pattern_start_time": top1["time"], "pattern_end_time": bkdn["time"],
            "confidence": confidence,
            "top1_idx": top1["idx"], "top1_time": top1["time"], "top1_price": top1["price"],
            "neckline_idx": neck["idx"], "neckline_time": neck["time"], "neckline_price": neck["price"],
            "top2_idx": top2["idx"], "top2_time": top2["time"], "top2_price": top2["price"],
            "breakdown_idx": bkdn["idx"], "breakdown_time": bkdn["time"], "breakdown_price": bkdn["price"],
            "top_diff_ratio": round(top_diff, 4), "neckline_depth_ratio": round(depth, 4),
        })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["pattern_end_time"], keep="first").reset_index(drop=True)


def detect_double_bottom(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    P = params["double_bottom"]; pivots = _detect_pivots(df, P["pivot_left"], P["pivot_right"])
    if len(pivots) < 4: return pd.DataFrame()
    rows = []
    for i in range(len(pivots) - 3):
        seq = pivots.iloc[i:i+4].reset_index(drop=True)
        if "".join(seq["type"].tolist()) != "LHLH": continue
        bot1, neck, bot2, bkout = seq.iloc[0], seq.iloc[1], seq.iloc[2], seq.iloc[3]
        if not (neck["price"] > bot1["price"] and neck["price"] > bot2["price"]): continue
        if bkout["price"] < neck["price"]: continue
        bot_diff = abs(bot1["price"] - bot2["price"]) / max(bot1["price"], 1e-9)
        if bot_diff > P["bottom_diff_thresh"]: continue
        height = (neck["price"] - min(bot1["price"], bot2["price"])) / max(neck["price"], 1e-9)
        if height < P["neckline_height_thresh"]: continue
        lw = neck["idx"] - bot1["idx"]; rw = bot2["idx"] - neck["idx"]
        tw = bkout["idx"] - bot1["idx"]
        if lw < P["min_side_width"] or rw < P["min_side_width"] or tw < P["min_total_width"]: continue
        if min(lw, rw) / max(lw, rw) < P["width_balance_thresh"]: continue
        bot_sim   = 1.0 - min(bot_diff, 1.0)
        bounce    = min(height * 5.0, 1.0)
        bkout_str = min((bkout["price"] - neck["price"]) / max(neck["price"], 1e-9) * 20.0, 1.0)
        confidence = round(float(np.mean([bot_sim, bounce, bkout_str])), 4)
        rows.append({
            "ticker": df["ticker"].iloc[0], "pattern": "double_bottom", "direction": "bullish",
            "pattern_start_time": bot1["time"], "pattern_end_time": bkout["time"],
            "confidence": confidence,
            "bot1_idx": bot1["idx"], "bot1_time": bot1["time"], "bot1_price": bot1["price"],
            "neckline_idx": neck["idx"], "neckline_time": neck["time"], "neckline_price": neck["price"],
            "bot2_idx": bot2["idx"], "bot2_time": bot2["time"], "bot2_price": bot2["price"],
            "breakout_idx": bkout["idx"], "breakout_time": bkout["time"], "breakout_price": bkout["price"],
            "bottom_diff_ratio": round(bot_diff, 4), "neckline_height_ratio": round(height, 4),
        })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["pattern_end_time"], keep="first").reset_index(drop=True)


def _neckline_at(idx, p1_idx, p1_price, p2_idx, p2_price):
    if p2_idx == p1_idx: return p1_price
    slope = (p2_price - p1_price) / (p2_idx - p1_idx)
    return p1_price + slope * (idx - p1_idx)


def detect_head_shoulders(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    P = params["head_shoulders"]; pivots = _detect_pivots(df, P["pivot_left"], P["pivot_right"])
    if len(pivots) < 5: return pd.DataFrame()
    closes = df["close"].values; rows = []; used = set()
    for i in range(len(pivots) - 4):
        ls, l1, head, l2, rs = [pivots.iloc[i+k] for k in range(5)]
        if [p["type"] for p in [ls, l1, head, l2, rs]] != ["H","L","H","L","H"]: continue
        lb_start = max(0, ls["idx"] - P["prior_lookback"])
        if ls["idx"] - lb_start < 5: continue
        gain = (closes[ls["idx"]] - closes[lb_start]) / max(closes[lb_start], 1e-9)
        if gain < P["min_gain"]: continue
        if not (head["price"] > ls["price"] and head["price"] > rs["price"]): continue
        sh_avg = (ls["price"] + rs["price"]) / 2.0
        if abs(ls["price"] - rs["price"]) / sh_avg > P["shoulder_similarity"]: continue
        if (head["price"] - sh_avg) / sh_avg < P["head_prominence"]: continue
        tr_avg = (l1["price"] + l2["price"]) / 2.0
        if abs(l1["price"] - l2["price"]) / tr_avg > P["trough_similarity"]: continue
        legs = [l1["idx"]-ls["idx"], head["idx"]-l1["idx"], l2["idx"]-head["idx"], rs["idx"]-l2["idx"]]
        if min(legs) < P["leg_min"] or max(legs) > P["leg_max"]: continue
        if rs["price"] >= head["price"] or rs["price"] > ls["price"] * P["rs_max_ratio"]: continue
        bdi = None
        for bi in range(rs["idx"]+1, min(len(df), rs["idx"]+1+P["breakdown_lookahead"])):
            if closes[bi] < _neckline_at(bi, l1["idx"], l1["price"], l2["idx"], l2["price"]):
                bdi = bi; break
        if bdi is None or bdi in used: continue
        used.add(bdi)
        neck_at_break = _neckline_at(bdi, l1["idx"], l1["price"], l2["idx"], l2["price"])
        target = neck_at_break - (head["price"] - (l1["price"] + l2["price"]) / 2.0)
        confidence = round(max(0.0, 1.0 - abs(ls["price"] - rs["price"]) / sh_avg), 4)
        rows.append({
            "ticker": df["ticker"].iloc[0], "pattern": "head_shoulders", "direction": "bearish",
            "pattern_start_time": df["timestamp"].iloc[ls["idx"]],
            "pattern_end_time": df["timestamp"].iloc[rs["idx"]],
            "signal_time": df["timestamp"].iloc[bdi],
            "confidence": confidence,
            "ls_idx": ls["idx"], "ls_price": ls["price"], "ls_time": df["timestamp"].iloc[ls["idx"]],
            "l1_idx": l1["idx"], "l1_price": l1["price"],
            "head_idx": head["idx"], "head_price": head["price"], "head_time": df["timestamp"].iloc[head["idx"]],
            "l2_idx": l2["idx"], "l2_price": l2["price"],
            "rs_idx": rs["idx"], "rs_price": rs["price"], "rs_time": df["timestamp"].iloc[rs["idx"]],
            "breakdown_idx": bdi, "entry_price": float(closes[bdi]),
            "stop_loss": float(rs["price"]), "target_price": float(target),
        })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["signal_time"], keep="first").reset_index(drop=True)


def detect_inv_head_shoulders(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    P = params["inv_head_shoulders"]; pivots = _detect_pivots(df, P["pivot_left"], P["pivot_right"])
    if len(pivots) < 5: return pd.DataFrame()
    closes = df["close"].values; rows = []; used = set()
    for i in range(len(pivots) - 4):
        ls, h1, head, h2, rs = [pivots.iloc[i+k] for k in range(5)]
        if [p["type"] for p in [ls, h1, head, h2, rs]] != ["L","H","L","H","L"]: continue
        lb_start = max(0, ls["idx"] - P["prior_lookback"])
        if ls["idx"] - lb_start < 5: continue
        drop = (closes[lb_start] - closes[ls["idx"]]) / max(closes[lb_start], 1e-9)
        if drop < P["min_drop"]: continue
        if not (head["price"] < ls["price"] and head["price"] < rs["price"]): continue
        sh_avg = (ls["price"] + rs["price"]) / 2.0
        if abs(ls["price"] - rs["price"]) / sh_avg > P["shoulder_similarity"]: continue
        if (sh_avg - head["price"]) / sh_avg < P["head_depth"]: continue
        pk_avg = (h1["price"] + h2["price"]) / 2.0
        if abs(h1["price"] - h2["price"]) / pk_avg > P["peak_similarity"]: continue
        legs = [h1["idx"]-ls["idx"], head["idx"]-h1["idx"], h2["idx"]-head["idx"], rs["idx"]-h2["idx"]]
        if min(legs) < P["leg_min"] or max(legs) > P["leg_max"]: continue
        if rs["price"] <= head["price"] or rs["price"] < ls["price"] * P["rs_min_ratio"]: continue
        boi = None
        for bi in range(rs["idx"]+1, min(len(df), rs["idx"]+1+P["breakout_lookahead"])):
            if closes[bi] > _neckline_at(bi, h1["idx"], h1["price"], h2["idx"], h2["price"]):
                boi = bi; break
        if boi is None or boi in used: continue
        used.add(boi)
        neck_at_break = _neckline_at(boi, h1["idx"], h1["price"], h2["idx"], h2["price"])
        target = neck_at_break + ((h1["price"] + h2["price"]) / 2.0 - head["price"])
        confidence = round(max(0.0, 1.0 - abs(ls["price"] - rs["price"]) / sh_avg), 4)
        rows.append({
            "ticker": df["ticker"].iloc[0], "pattern": "inv_head_shoulders", "direction": "bullish",
            "pattern_start_time": df["timestamp"].iloc[ls["idx"]],
            "pattern_end_time": df["timestamp"].iloc[rs["idx"]],
            "signal_time": df["timestamp"].iloc[boi],
            "confidence": confidence,
            "ls_idx": ls["idx"], "ls_price": ls["price"], "ls_time": df["timestamp"].iloc[ls["idx"]],
            "h1_idx": h1["idx"], "h1_price": h1["price"],
            "head_idx": head["idx"], "head_price": head["price"], "head_time": df["timestamp"].iloc[head["idx"]],
            "h2_idx": h2["idx"], "h2_price": h2["price"],
            "rs_idx": rs["idx"], "rs_price": rs["price"], "rs_time": df["timestamp"].iloc[rs["idx"]],
            "breakout_idx": boi, "entry_price": float(closes[boi]),
            "stop_loss": float(rs["price"]), "target_price": float(target),
        })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(subset=["signal_time"], keep="first").reset_index(drop=True)


def detect_triple_top(df: pd.DataFrame, params: dict) -> pd.DataFrame:
    P = params["triple_top"]
    _mod_patch = {
        "_TT_PIVOT_LEFT": P["pivot_left"], "_TT_TOP_TOLERANCE": P["top_tolerance"],
        "_TT_SUPPORT_TOLERANCE": P["support_tolerance"],
        "_TT_BREAKOUT_TOLERANCE": P["breakout_tolerance"],
        "_TT_MIN_RETRACEMENT": P["min_retracement"],
        "_TT_MIN_PEAK_BARS": P["min_peak_bars"], "_TT_MAX_PEAK_BARS": P["max_peak_bars"],
        "_TT_PEAK_SYMMETRY_TOLERANCE": P["peak_symmetry_tolerance"],
        "_TT_BREAKOUT_WINDOW": P["breakout_window"],
    }
    _saved = {k: getattr(_triple_top_mod, k) for k in _mod_patch if hasattr(_triple_top_mod, k)}
    for k, v in _mod_patch.items():
        if hasattr(_triple_top_mod, k): setattr(_triple_top_mod, k, v)
    try:
        result = _triple_top_mod.detect(standardize_ohlc_columns(df))
    finally:
        for k, v in _saved.items(): setattr(_triple_top_mod, k, v)
    return result if isinstance(result, pd.DataFrame) else pd.DataFrame()


# ════════════════════════════════════════════════════════════════
#  Lingyi visualization (fully preserved from original)
# ════════════════════════════════════════════════════════════════

_COLORS = {
    "bearish": "#d62728", "bullish": "#2ca02c",
    "accent": "#1f77b4", "neck": "#9467bd", "signal": "#e377c2",
}

def _price_window(ax, df, start_idx, end_idx, context=20):
    lo = max(0, start_idx - context); hi = min(len(df)-1, end_idx + context)
    sub = df.iloc[lo:hi+1].copy(); xs = np.arange(len(sub))
    ax.plot(xs, sub["close"].values, color="#444444", linewidth=0.9)
    ax.fill_between(xs, sub["low"].values, sub["high"].values, alpha=0.08, color="#444444")
    step = max(1, len(xs) // 8)
    ax.set_xticks(xs[::step])
    ax.set_xticklabels([str(t)[:16] for t in sub["timestamp"].values[::step]], rotation=28, ha="right", fontsize=7)
    ax.grid(True, alpha=0.25); ax.set_ylabel("Price", fontsize=8)
    return lo, hi, sub, xs

def _xi(idx, lo): return idx - lo

def _mark(ax, xi, price, label, color, offset_y=10):
    ax.scatter(xi, price, s=75, zorder=5, color=color)
    ax.annotate(label, (xi, price), textcoords="offset points",
                xytext=(0, offset_y), ha="center", fontsize=8, color=color, fontweight="bold")

def _save_fig(fig, out_dir, fname):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, fname)
    fig.tight_layout(); fig.savefig(path, dpi=130); plt.close(fig)
    print(f"      saved: {fname}")

def _viz_double_top(df, result, out_dir):
    for _, r in result.iterrows():
        fig, ax = plt.subplots(figsize=(12, 5))
        lo, _, _, _ = _price_window(ax, df, int(r["top1_idx"]), int(r["breakdown_idx"]))
        c = _COLORS["bearish"]
        _mark(ax, _xi(int(r["top1_idx"]), lo),     r["top1_price"],     "Top 1", c, +10)
        _mark(ax, _xi(int(r["neckline_idx"]), lo),  r["neckline_price"], "Neck",  _COLORS["accent"], -14)
        _mark(ax, _xi(int(r["top2_idx"]), lo),      r["top2_price"],     "Top 2", c, +10)
        _mark(ax, _xi(int(r["breakdown_idx"]), lo), r["breakdown_price"],"Bkdn",  _COLORS["accent"], -14)
        ax.axhline(r["neckline_price"], color=_COLORS["accent"], linestyle="--", linewidth=0.8, alpha=0.7)
        ax.set_title(f"Double Top (bearish) │ {r['ticker']} │ conf={r['confidence']:.3f}\n"
                     f"{str(r['pattern_start_time'])[:16]} → {str(r['pattern_end_time'])[:16]}", fontsize=8)
        _save_fig(fig, out_dir, f"{r['ticker']}_double_top_{str(r['pattern_start_time'])[:10]}.png")

def _viz_double_bottom(df, result, out_dir):
    for _, r in result.iterrows():
        fig, ax = plt.subplots(figsize=(12, 5))
        lo, _, _, _ = _price_window(ax, df, int(r["bot1_idx"]), int(r["breakout_idx"]))
        c = _COLORS["bullish"]
        _mark(ax, _xi(int(r["bot1_idx"]), lo),    r["bot1_price"],    "Bot 1", c, -14)
        _mark(ax, _xi(int(r["neckline_idx"]), lo), r["neckline_price"],"Neck",  _COLORS["accent"], +10)
        _mark(ax, _xi(int(r["bot2_idx"]), lo),    r["bot2_price"],    "Bot 2", c, -14)
        _mark(ax, _xi(int(r["breakout_idx"]), lo), r["breakout_price"],"Bkout", _COLORS["accent"], +10)
        ax.axhline(r["neckline_price"], color=_COLORS["accent"], linestyle="--", linewidth=0.8, alpha=0.7)
        ax.set_title(f"Double Bottom (bullish) │ {r['ticker']} │ conf={r['confidence']:.3f}\n"
                     f"{str(r['pattern_start_time'])[:16]} → {str(r['pattern_end_time'])[:16]}", fontsize=8)
        _save_fig(fig, out_dir, f"{r['ticker']}_double_bottom_{str(r['pattern_start_time'])[:10]}.png")

def _viz_hs(df, result, out_dir, inverted=False):
    pk = "inv_head_shoulders" if inverted else "head_shoulders"
    title_pfx = "Inv H&S (bullish)" if inverted else "H&S (bearish)"
    sig_col = "breakout_idx" if inverted else "breakdown_idx"
    nk1 = "h1" if inverted else "l1"; nk2 = "h2" if inverted else "l2"
    c_main = _COLORS["bullish"] if inverted else _COLORS["bearish"]
    sh_off = -14 if inverted else +10
    for _, r in result.iterrows():
        sig_idx = int(r[sig_col]); start_idx = int(r["ls_idx"])
        fig, ax = plt.subplots(figsize=(13, 5))
        lo, _, _, _ = _price_window(ax, df, start_idx, sig_idx)
        _mark(ax, _xi(int(r["ls_idx"]),   lo), r["ls_price"],   "L.Sh",  c_main, sh_off)
        _mark(ax, _xi(int(r["head_idx"]), lo), r["head_price"], "Head",   c_main, sh_off)
        _mark(ax, _xi(int(r["rs_idx"]),   lo), r["rs_price"],   "R.Sh",  c_main, sh_off)
        nk1_xi = _xi(int(r[f"{nk1}_idx"]), lo); nk2_xi = _xi(int(r[f"{nk2}_idx"]), lo)
        ax.scatter([nk1_xi, nk2_xi], [r[f"{nk1}_price"], r[f"{nk2}_price"]], s=55, zorder=5,
                   color=_COLORS["neck"], marker="D")
        ax.plot([nk1_xi, nk2_xi], [r[f"{nk1}_price"], r[f"{nk2}_price"]],
                color=_COLORS["neck"], linestyle="--", linewidth=1.0)
        ax.axvline(_xi(sig_idx, lo), color=_COLORS["signal"], linestyle=":", linewidth=1.2)
        ax.set_title(f"{title_pfx} │ {r['ticker']} │ conf={r['confidence']:.3f}\n"
                     f"{str(r['pattern_start_time'])[:16]} → {str(r['pattern_end_time'])[:16]}", fontsize=8)
        _save_fig(fig, out_dir, f"{r['ticker']}_{pk}_{str(r['pattern_start_time'])[:10]}.png")

def _viz_triple_top(df, result, out_dir):
    for _, r in result.iterrows():
        fig, ax = plt.subplots(figsize=(13, 5))
        lo, _, _, _ = _price_window(ax, df, int(r["p1_idx"]), int(r["breakout_idx"]))
        for ik, pk, lb in [("p1_idx","p1_price","P1"),("t1_idx","t1_price","T1"),
                            ("p2_idx","p2_price","P2"),("t2_idx","t2_price","T2"),
                            ("p3_idx","p3_price","P3")]:
            col = _COLORS["bearish"] if lb.startswith("P") else _COLORS["accent"]
            off = +10 if lb.startswith("P") else -14
            _mark(ax, _xi(int(r[ik]), lo), r[pk], lb, col, off)
        ax.axhline(r["support"], color=_COLORS["accent"], linestyle="--", linewidth=0.9, alpha=0.75)
        ax.axvline(_xi(int(r["breakout_idx"]), lo), color=_COLORS["signal"], linestyle=":", linewidth=1.2)
        ax.set_title(f"Triple Top (bearish) │ {r['ticker']} │ conf={r['confidence']:.3f}\n"
                     f"{str(r['pattern_start_time'])[:16]} → {str(r['pattern_end_time'])[:16]}", fontsize=8)
        _save_fig(fig, out_dir, f"{r['ticker']}_triple_top_{str(r['pattern_start_time'])[:10]}.png")

DETECTORS = [
    ("double_top",       detect_double_top,        _viz_double_top),
    ("double_bottom",    detect_double_bottom,      _viz_double_bottom),
    ("head_shoulders",   detect_head_shoulders,     lambda df, r, od: _viz_hs(df, r, od, False)),
    ("inv_head_shoulders", detect_inv_head_shoulders, lambda df, r, od: _viz_hs(df, r, od, True)),
    ("triple_top",       detect_triple_top,         _viz_triple_top),
]


# ════════════════════════════════════════════════════════════════
#  Part 1: Lingyi pattern DB detection (fully preserved original logic)
# ════════════════════════════════════════════════════════════════

def run_lingyi_detection(tickers: list):
    print(f"\n{'='*60}")
    print("  Part 1: Lingyi pattern DB detection")
    print(f"  Patterns: {[d[0] for d in DETECTORS]}")
    print(f"  PARAMS: {list(PARAMS.keys())}")
    print(f"{'='*60}")

    for ticker in tickers:
        print(f"\n{'='*60}")
        print(f"  Ticker: {ticker}")
        print(f"{'='*60}")
        df = fetch_market_data(ticker)
        if df.empty:
            print("  [SKIP] no data in DB"); continue
        print(f"  Bars: {len(df)}  [{df['timestamp'].iloc[0]}  →  {df['timestamp'].iloc[-1]}]")

        for name, detect_fn, viz_fn in DETECTORS:
            print(f"\n  [{name}]")
            params_used = {k: v for k, v in PARAMS[name].items()}
            print(f"  params: {params_used}")
            try:
                result = detect_fn(df, PARAMS)
            except Exception as exc:
                print(f"    ERROR: {exc}"); continue
            if result.empty:
                print("    no patterns found"); continue

            print(f"    {len(result)} pattern(s) detected:")
            for _, r in result.iterrows():
                print(f"      {r.get('direction','?'):7s}  "
                      f"{str(r.get('pattern_start_time',''))[:16]} → "
                      f"{str(r.get('pattern_end_time',''))[:16]}"
                      f"  conf={r.get('confidence','?'):.3f}")
                _csv_records.append({
                    "section": "lingyi", "pattern": name, "ticker": ticker,
                    "direction": r.get("direction"), "confidence": r.get("confidence"),
                    "pattern_start_time": r.get("pattern_start_time"),
                    "pattern_end_time": r.get("pattern_end_time"),
                    **{f"param_{k}": v for k, v in params_used.items()},
                })

            try:
                viz_fn(df, result, OUTPUT_DIR)
            except Exception as exc:
                print(f"    VIZ ERROR: {exc}")


# ════════════════════════════════════════════════════════════════
#  Part 2: Synthetic data benchmark (core logic from tune_patterns.py)
# ════════════════════════════════════════════════════════════════

def _run_triple_bottom(df, params):
    from patterns.chart.triple_bottom import detect
    return detect(df, **params)

def _run_ascending_triangle(df, params):
    from patterns.chart.ascending_triangle import standardize_ohlc_columns as sc, _detect_one_ticker, results_to_df
    data = sc(df); needed = ["time","open","high","low","close","ticker"]
    data = data[needed].dropna(subset=["open","high","low","close"])
    rows = []
    for _, g in data.groupby("ticker", dropna=False):
        g = g.sort_values("time").reset_index(drop=True)
        rows.extend(_detect_one_ticker(g, **params))
    return results_to_df(rows)

def _run_descending_triangle(df, params):
    from patterns.chart.descending_triangle import standardize_ohlc_columns as sc, _detect_descending_triangle_on_group, results_to_df
    data = sc(df); data["timestamp"] = pd.to_datetime(data.get("timestamp", data.get("time")), errors="coerce")
    data = data.dropna(subset=["open","high","low","close"])
    rows = []
    for _, g in data.groupby("ticker", dropna=False):
        rows.extend(_detect_descending_triangle_on_group(g, **params))
    return results_to_df(rows)

def _run_flag(df, params):
    from patterns.chart.flag import standardize_ohlc_columns as sc, _detect_flag_on_group, results_to_df
    data = sc(df); data["timestamp"] = pd.to_datetime(data.get("timestamp", data.get("time")), errors="coerce")
    data = data.dropna(subset=["open","high","low","close"])
    rows = []
    for _, g in data.groupby("ticker", dropna=False):
        rows.extend(_detect_flag_on_group(g, **params))
    return results_to_df(rows)

def _is_detected(result) -> bool:
    if result is None: return False
    if isinstance(result, pd.DataFrame): return not result.empty
    if isinstance(result, list): return len(result) > 0
    try: return len(result) > 0
    except: return bool(result)

TUNE_RUNNERS = {
    "triple_bottom":      _run_triple_bottom,
    "ascending_triangle": _run_ascending_triangle,
    "descending_triangle":_run_descending_triangle,
    "flag":               _run_flag,
}

def run_synthetic_benchmark():
    print(f"\n{'='*76}")
    print("  Part 2: Synthetic data benchmark (compare against tune_patterns.py tuning results)")
    print(f"{'='*76}")

    csv_path = os.path.join(TEST_DIR, "synthetic_all_patterns.csv")
    if not os.path.exists(csv_path):
        print(f"  [SKIP] {csv_path} does not exist")
        print("  Generation method: tune_patterns.py → RUN_MODE='generate', SYNTHETIC_COMBINE_ALL_PATTERNS=True")
        return

    df_all = pd.read_csv(csv_path)
    print(f"\n  Loaded: {len(df_all)} rows  {df_all['ticker'].nunique()} samples\n")
    print(f"  {'Pattern':<24} {'Key params':<48} {'Valid':>12} {'Invalid':>12} {'Recall':>8} {'FPR':>8} {'vs bench':>8}")
    print("  " + "─"*118)

    for pname, bench in SYNTHETIC_BENCHMARKS.items():
        runner = TUNE_RUNNERS.get(pname)
        params = TUNE_PARAMS.get(pname, {})
        params_s = ", ".join(f"{k}={v}" for k, v in list(params.items())[:3])
        if len(params) > 3: params_s += "..."

        if "source_pattern" in df_all.columns:
            df_pat = df_all[df_all["source_pattern"] == pname].copy()
        else:
            df_pat = df_all.copy()

        valid_df   = df_pat[df_pat["ticker"].astype(str).str.contains("VALID", regex=False) &
                            ~df_pat["ticker"].astype(str).str.contains("INVALID", regex=False)]
        invalid_df = df_pat[df_pat["ticker"].astype(str).str.contains("INVALID", regex=False)]

        def count_hits(sub):
            if sub.empty or runner is None: return 0
            hit = 0
            for _, grp in sub.groupby("ticker", sort=False):
                try:
                    if _is_detected(runner(grp.copy(), params)): hit += 1
                except: pass
            return hit

        vh = count_hits(valid_df); ih = count_hits(invalid_df)
        tv = bench["total_valid"]; ti = bench["total_invalid"]
        recall = vh / tv * 100 if tv else 0; fpr = ih / ti * 100 if ti else 0
        ok = (vh >= bench["valid"] - 5) and (ih <= bench["invalid"] + 2)
        status = "✓ PASS" if ok else "✗ FAIL"
        print(f"  {pname:<24} {params_s:<48} {vh}/{tv:>3}        {ih}/{ti:>3}       "
              f"{recall:>6.1f}%  {fpr:>6.1f}%   {status}")
        _csv_records.append({
            "section": "synthetic", "pattern": pname,
            "valid_hits": vh, "total_valid": tv,
            "invalid_hits": ih, "total_invalid": ti,
            "recall_pct": round(recall, 1), "fpr_pct": round(fpr, 1),
            "benchmark_valid": bench["valid"], "benchmark_invalid": bench["invalid"],
            "vs_benchmark": "PASS" if ok else "FAIL",
            **{f"param_{k}": v for k, v in params.items()},
        })


# ════════════════════════════════════════════════════════════════
#  Part 3: Classic patterns (fully preserved from classic_patterns_visual_test.py logic)
# ════════════════════════════════════════════════════════════════

def run_classic_detection():
    print(f"\n{'='*60}")
    print("  Part 3: Classic pattern detection (data.csv + conflict resolution + visualization)")
    print(f"{'='*60}")

    data_csv = os.path.join(SAFEGUARD, "data", "data.csv")
    if not os.path.exists(data_csv):
        print(f"  [SKIP] {data_csv} does not exist"); return

    from patterns.chart.diamond_bottom import detect as det_db
    from patterns.chart.megaphone      import detect as det_mg
    from patterns.chart.rectangle      import detect as det_rect
    from patterns.chart.rising_wedge   import detect as det_rw
    from patterns.chart.falling_wedge  import detect as det_fw

    df = pd.read_csv(data_csv)
    df = df.rename(columns={"Time":"timestamp","Open":"open","High":"high","Low":"low","Close":"close"})
    df["timestamp"] = pd.to_datetime(df["timestamp"]); df["ticker"] = "TEST"

    def to_list(x):
        if x is None: return []
        if isinstance(x, list): return x
        if isinstance(x, pd.DataFrame): return x.to_dict("records")
        return []

    results = []
    for name, fn in [("diamond_bottom", det_db), ("megaphone", det_mg),
                      ("rectangle", det_rect), ("rising_wedge", det_rw),
                      ("falling_wedge", det_fw)]:
        r = to_list(fn(df))
        # Normalize pattern_name field
        for rec in r:
            if "pattern_name" not in rec and "pattern" in rec:
                rec["pattern_name"] = rec["pattern"]
            if "pattern_name" not in rec:
                rec["pattern_name"] = name
        results.extend(r)
        print(f"  {name}: {len(r)} detected")
        _csv_records.append({"section": "classic", "pattern": name, "count": len(r)})

    if not results:
        print("  No patterns detected."); return

    # Conflict resolution (fully preserved original logic)
    priority = {"rising_wedge":3, "falling_wedge":3, "megaphone":2, "rectangle":1, "diamond_bottom":2}
    results_sorted = sorted(results, key=lambda x: priority.get(x.get("pattern_name",""), 0), reverse=True)
    clean_results = []
    for r in results_sorted:
        overlap = False
        for existing in clean_results:
            if not (r.get("pattern_end_time") < existing.get("pattern_start_time") or
                    r.get("pattern_start_time") > existing.get("pattern_end_time")):
                overlap = True; break
        if not overlap:
            clean_results.append(r)

    results_df = pd.DataFrame(clean_results)
    print(f"\n  After conflict resolution: {len(clean_results)} pattern(s)")

    # Visualization (fully preserved original logic)
    color_map  = {"diamond_bottom":"blue","megaphone":"green","rectangle":"orange",
                  "rising_wedge":"red","falling_wedge":"purple"}
    zorder_map = {"rectangle":1,"megaphone":2,"diamond_bottom":2,"falling_wedge":3,"rising_wedge":4}

    plt.figure(figsize=(12, 6))
    plt.plot(df["timestamp"], df["close"], label="Close Price")

    for pattern_name, color in color_map.items():
        if results_df.empty or "pattern_name" not in results_df.columns: continue
        subset_patterns = results_df[results_df["pattern_name"] == pattern_name]
        for _, row in subset_patterns.iterrows():
            start = row.get("pattern_start_time"); end = row.get("pattern_end_time")
            if start is None or end is None: continue
            z = zorder_map.get(pattern_name, 2)
            plt.axvspan(start, end, alpha=0.3, color=color, zorder=z)
            subset = df[(df["timestamp"] >= start) & (df["timestamp"] <= end)]
            if len(subset) < 5: continue
            if pattern_name == "rectangle":
                plt.hlines(subset["high"].max(), xmin=start, xmax=end, colors="red", linestyles="dashed", linewidth=2, zorder=z+1)
                plt.hlines(subset["low"].min(),  xmin=start, xmax=end, colors="green",linestyles="dashed", linewidth=2, zorder=z+1)
            elif "wedge" in pattern_name:
                plt.plot(subset["timestamp"], subset["high"], color="red",    alpha=0.7, zorder=z+1)
                plt.plot(subset["timestamp"], subset["low"],  color="green",  alpha=0.7, zorder=z+1)
            elif pattern_name == "megaphone":
                plt.plot(subset["timestamp"], subset["high"], color="purple", alpha=0.7, zorder=z+1)
                plt.plot(subset["timestamp"], subset["low"],  color="purple", alpha=0.7, zorder=z+1)
            elif pattern_name == "diamond_bottom":
                mid = subset.iloc[len(subset)//2]["timestamp"]
                plt.axvline(mid, color="blue", linestyle="dotted", zorder=z+1)

    plt.title("Classic Pattern Detection Visualization")
    plt.legend()
    out_path = os.path.join(OUTPUT_DIR, "classic_patterns_visualization.png")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    plt.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close()
    print(f"  Visualization saved → {out_path}")


# ════════════════════════════════════════════════════════════════
#  main
# ════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker",         nargs="+", default=None)
    parser.add_argument("--skip-lingyi",    action="store_true")
    parser.add_argument("--skip-synthetic", action="store_true")
    parser.add_argument("--skip-classic",   action="store_true")
    args = parser.parse_args()

    print(f"\n{'='*76}")
    print(f"  Chart pattern family integration test  {__import__('datetime').datetime.now():%Y-%m-%d %H:%M}")
    print(f"{'='*76}")

    if not args.skip_lingyi:
        try:
            tickers = fetch_all_tickers() if not args.ticker else args.ticker
            if not tickers: raise ValueError("No tickers")
        except Exception as e:
            print(f"Could not fetch tickers ({e}). Using fallback.")
            tickers = args.ticker or ["AAPL", "MSFT", "GOOGL", "NVDA"]
        run_lingyi_detection(tickers)

    if not args.skip_synthetic:
        run_synthetic_benchmark()

    if not args.skip_classic:
        run_classic_detection()

    pd.DataFrame(_csv_records).to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
    print(f"\n  CSV saved → {CSV_PATH}")
    print(f"  PNG saved → {OUTPUT_DIR}/\n")


if __name__ == "__main__":
    main()
