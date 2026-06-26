"""
visualization.py  —  Full Pattern Candlestick Chart Visualization
================================================================
Read pattern records of all families from data/detected_patterns.csv
(candlestick / chart / harmonic), combine them with OHLC data from
data/market_data.csv, and generate a candlestick chart for each record.
Charts are automatically saved by family to:

    data/charts/candlestick/   ← candlestick patterns
    data/charts/chart/         ← chart patterns
    data/charts/harmonic/      ← harmonic patterns

Chart elements:
    - Dark background candlestick chart, with cyan green bullish candles and coral red bearish candles
    - Blue semi transparent rectangle = pattern window, pattern_start → pattern_end
    - Left/right vertical dashed lines = pattern start and end times
    - Labels at the bottom of dashed lines = trend_before / trend_after directions
    - Label at the top of the pattern = direction arrow + Bullish/Bearish
    - Information box in the upper right corner = Family / Direction / Bars / Before / After / Score

Usage, run from the project root Safeguard/:

    # Generate charts for all patterns, including all three families
    python -m pipeline.visualization

    # Generate charts for only one family
    python -m pipeline.visualization --family harmonic
    python -m pipeline.visualization --family candlestick
    python -m pipeline.visualization --family chart

    # Generate charts for specified pattern names only
    python -m pipeline.visualization --pattern Butterfly Gartley Hammer

    # Generate charts for specified tickers only
    python -m pipeline.visualization --ticker META NVDA

    # Specify the number of context K-lines, meaning how many bars to show before and after the pattern
    python -m pipeline.visualization --context 40

    # Specify the output root directory, subdirectories are still automatically created by family
    python -m pipeline.visualization --out data/charts

Adjustable parameters, see constants at the top of the file:
    CONTEXT_BARS : int, default 30
    CHART_W / CHART_H : float
    DPI : int
================================================================
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ── path ──────────────────────────────────────────────────────────
_HERE = os.path.dirname(os.path.abspath(__file__))   # pipeline/
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))   # Safeguard/

DEFAULT_PATTERNS_CSV = os.path.join(_ROOT, "data", "detected_patterns.csv")
DEFAULT_MARKET_CSV   = os.path.join(_ROOT, "data", "market_data.csv")
DEFAULT_OUT_ROOT     = os.path.join(_ROOT, "data", "charts")   # Output the root directory; subdirectories are created automatically by family.

# ── Subdirectory names for each race ──────────────────────────────────────────────
FAMILY_SUBDIR = {
    "candlestick": "candlestick",
    "chart":       "chart",
    "harmonic":    "harmonic",
}

# ── Adjustable parameters ──────────────────────────────────────────────────────
CONTEXT_BARS = 30
CHART_W      = 16.0
CHART_H      = 6.0
DPI          = 130

# ── Color scheme ─────────────────────────────────────────────────────────
BG_COLOR       = "#0d1117"
AXES_BG        = "#0d1117"
BULL_COLOR     = "#2ec4b6"
BEAR_COLOR     = "#e05c6a"
WICK_COLOR     = "#8888aa"
WINDOW_COLOR   = "#1e3a5f"
WINDOW_ALPHA   = 0.45
VLINE_COLOR    = "#4a8fcb"
VLINE_STYLE    = "--"
VLINE_ALPHA    = 0.85
LABEL_BOX_BULL = "#1e6b4f"
LABEL_BOX_BEAR = "#6b1e1e"
TREND_BOX_COLOR = "#1e3a3a"
TEXT_COLOR     = "#e0e0e0"
GRID_COLOR     = "#1e2530"
INFO_BG        = "#0d1117"
INFO_EDGE      = "#c0392b"
INFO_EDGE_BULL = "#27ae60"
TICK_COLOR     = "#888899"


# ─────────────────────────────────────────────────────────────────
# Data loading
# ─────────────────────────────────────────────────────────────────

def _load_market(csv_path: str) -> pd.DataFrame:
    """Load and normalize the OHLC data."""
    df = pd.read_csv(csv_path)
    df.columns = df.columns.str.strip().str.lower()

    col_map = {}
    for col in df.columns:
        c = col.strip().lower()
        if c in ("timestamp", "time", "datetime", "date"):
            col_map[col] = "time"
        elif c in ("open_price", "open", "o"):
            col_map[col] = "open"
        elif c in ("high_price", "high", "h"):
            col_map[col] = "high"
        elif c in ("low_price", "low", "l"):
            col_map[col] = "low"
        elif c in ("close_price", "close", "c"):
            col_map[col] = "close"
        elif c in ("ticker", "symbol"):
            col_map[col] = "ticker"
    df = df.rename(columns=col_map)

    df["time"] = pd.to_datetime(df["time"], utc=True)
    for c in ("open", "high", "low", "close"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["time", "open", "high", "low", "close"])
    df = df.sort_values(["ticker", "time"]).reset_index(drop=True)
    return df


def _load_patterns(csv_path: str, family: str | None = None) -> pd.DataFrame:
    """
    Load the detected_patterns.csv file.

    Parameters
    ----------
    family : None → Load all three families; otherwise, load only the specified family
    """
    df = pd.read_csv(csv_path)

    # ── Key modification: default to loading all, --family filters ──────────────────
    if family:
        df = df[df["pattern_family"] == family].copy()
    else:
        df = df.copy()

    for col in ("pattern_start_time", "pattern_end_time", "reference_time"):
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

    df = df.dropna(subset=["pattern_start_time", "pattern_end_time"])
    return df.reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────
# K-line drawing
# ─────────────────────────────────────────────────────────────────

def _draw_candles(ax: plt.Axes, ohlc: pd.DataFrame, x_positions: np.ndarray):
    candle_w = 0.6
    opens  = ohlc["open"].values
    highs  = ohlc["high"].values
    lows   = ohlc["low"].values
    closes = ohlc["close"].values

    for xi, o, h, l, c in zip(x_positions, opens, highs, lows, closes):
        is_bull = c >= o
        color   = BULL_COLOR if is_bull else BEAR_COLOR
        body_bot = min(o, c)
        body_top = max(o, c)
        body_h   = max(body_top - body_bot, (h - l) * 0.002)

        ax.plot([xi, xi], [l, body_bot], color=color, linewidth=0.9, zorder=2)
        ax.plot([xi, xi], [body_top, h], color=color, linewidth=0.9, zorder=2)

        rect = mpatches.FancyBboxPatch(
            (xi - candle_w / 2, body_bot),
            candle_w, body_h,
            boxstyle="square,pad=0",
            linewidth=0,
            facecolor=color,
            zorder=3,
        )
        ax.add_patch(rect)


# ─────────────────────────────────────────────────────────────────
# Single chart generation
# ─────────────────────────────────────────────────────────────────

def _safe_filename(s: str) -> str:
    return s.replace(":", "_").replace(" ", "_").replace("+", "").replace("/", "-")


def plot_pattern(
    row: pd.Series,
    market_df: pd.DataFrame,
    out_dir: str,
    context_bars: int = CONTEXT_BARS,
) -> str | None:
    """
    Generates a candlestick chart for each detected_patterns record and saves it to out_dir.
    Returns the save path; returns None on failure.
    """
    ticker         = str(row["ticker"])
    pattern_name   = str(row["pattern_name"])
    direction      = str(row["direction"])
    t_start        = row["pattern_start_time"]
    t_end          = row["pattern_end_time"]
    duration_bars  = int(row.get("duration_bars", 0))
    trend_before   = str(row.get("trend_before", "")) if pd.notna(row.get("trend_before")) else ""
    trend_after    = str(row.get("trend_after",  "")) if pd.notna(row.get("trend_after"))  else ""
    score          = float(row.get("score", 0.0))     if pd.notna(row.get("score"))         else 0.0
    pattern_family = str(row.get("pattern_family", "unknown"))

    # ── Remove the OHLC from the ticker ────────────────────────────────────
    tk_data = market_df[market_df["ticker"] == ticker].sort_values("time").reset_index(drop=True)
    if tk_data.empty:
        print(f"  [skip] {ticker} no OHLC data found")
        return None

    times = tk_data["time"].values

    def _to_dt64(ts):
        if hasattr(ts, "to_pydatetime"):
            return np.datetime64(ts.to_pydatetime().replace(tzinfo=None))
        return np.datetime64(str(ts)[:19])

    idx_start = int(np.searchsorted(times, _to_dt64(t_start), side="left"))
    idx_end   = int(np.searchsorted(times, _to_dt64(t_end),   side="right")) - 1
    idx_start = max(0, min(idx_start, len(tk_data) - 1))
    idx_end   = max(idx_start, min(idx_end, len(tk_data) - 1))

    win_left  = max(0, idx_start - context_bars)
    win_right = min(len(tk_data) - 1, idx_end + context_bars)
    ohlc = tk_data.iloc[win_left : win_right + 1].reset_index(drop=True)
    if len(ohlc) < 2:
        print(f"  [skip] {ticker} {pattern_name} data window too small")
        return None

    n     = len(ohlc)
    xs    = np.arange(n)
    pat_x0 = max(0, min(idx_start - win_left, n - 1))
    pat_x1 = max(pat_x0, min(idx_end - win_left, n - 1))

    # ── Create the figure and axis ─────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(CHART_W, CHART_H), dpi=DPI)
    fig.patch.set_facecolor(BG_COLOR)
    ax.set_facecolor(AXES_BG)

    ax.yaxis.grid(True, color=GRID_COLOR, linewidth=0.5, zorder=0)
    ax.set_axisbelow(True)
    ax.xaxis.grid(False)
    for spine in ax.spines.values():
        spine.set_visible(False)

    _draw_candles(ax, ohlc, xs)

    # Pattern window
    ax.axvspan(pat_x0, pat_x1, color=WINDOW_COLOR, alpha=WINDOW_ALPHA, zorder=1)

    # Start/end dashed lines + trend labels
    y_min, y_max = ohlc["low"].min(), ohlc["high"].max()
    y_rng = y_max - y_min or 1.0
    for px, trend_label in [(pat_x0, trend_before), (pat_x1, trend_after)]:
        ax.axvline(px, color=VLINE_COLOR, linestyle=VLINE_STYLE,
                   linewidth=1.2, alpha=VLINE_ALPHA, zorder=4)
        if trend_label and trend_label not in ("nan", ""):
            arrow = "↑" if trend_label == "up" else ("↓" if trend_label == "down" else "→")
            ax.text(
                px, y_min - y_rng * 0.03,
                f"{arrow} {trend_label.capitalize()}",
                color=TEXT_COLOR, fontsize=7.5, fontweight="bold",
                ha="center", va="top",
                bbox=dict(boxstyle="round,pad=0.3", facecolor=TREND_BOX_COLOR,
                          edgecolor=VLINE_COLOR, linewidth=0.8, alpha=0.9),
                zorder=6, clip_on=False,
            )

    # Direction label (at the top of the pattern)
    mid_x   = (pat_x0 + pat_x1) / 2
    pat_highs = ohlc["high"].iloc[pat_x0 : pat_x1 + 1]
    label_y = (pat_highs.max() if not pat_highs.empty else y_max) + y_rng * 0.04

    arrow_char = "▼" if direction == "bearish" else "▲"
    box_color  = LABEL_BOX_BEAR if direction == "bearish" else LABEL_BOX_BULL
    edge_color = BEAR_COLOR     if direction == "bearish" else BULL_COLOR

    ax.text(
        mid_x, label_y, f"{arrow_char} {direction.capitalize()}",
        color=TEXT_COLOR, fontsize=9, fontweight="bold",
        ha="center", va="bottom",
        bbox=dict(boxstyle="round,pad=0.4", facecolor=box_color,
                  edgecolor=edge_color, linewidth=1.2, alpha=0.95),
        zorder=7,
    )

    # Top right corner information box
    info_lines = [
        ("Family",    f": {pattern_family.capitalize()}"),
        ("Direction", f": {direction.capitalize()}"),
        ("Bars",      f": {duration_bars}h"),
        ("Before",    f": {trend_before.capitalize() if trend_before else 'N/A'}"),
        ("After",     f": {trend_after.capitalize()  if trend_after  else 'N/A'}"),
        ("Score",     f": {score:.2f}"),
    ]
    info_edge = INFO_EDGE if direction == "bearish" else INFO_EDGE_BULL
    ax.text(0.985, 0.97, "\n".join(k for k, _ in info_lines),
            transform=ax.transAxes,
            color=TICK_COLOR, fontsize=8, va="top", ha="right",
            fontfamily="monospace")
    ax.text(0.999, 0.97, "\n".join(v for _, v in info_lines),
            transform=ax.transAxes,
            color=TEXT_COLOR, fontsize=8, va="top", ha="right",
            fontfamily="monospace",
            bbox=dict(boxstyle="round,pad=0.5", facecolor=INFO_BG,
                      edgecolor=info_edge, linewidth=1.5, alpha=0.95))

    # Title
    ax.set_title(f"{ticker}  |  {pattern_name}",
                 color=TEXT_COLOR, fontsize=13, fontweight="bold",
                 loc="left", pad=10)

    # Legend
    ax.legend(
        handles=[
            mpatches.Patch(facecolor=BULL_COLOR,   label="Bullish candle", linewidth=0),
            mpatches.Patch(facecolor=BEAR_COLOR,   label="Bearish candle", linewidth=0),
            mpatches.Patch(facecolor=WINDOW_COLOR, alpha=0.8, label="Pattern window", linewidth=0),
        ],
        loc="upper left", framealpha=0.0,
        fontsize=8, labelcolor=TEXT_COLOR,
        handlelength=1.2, handleheight=0.9,
        borderpad=0.5, labelspacing=0.4,
    )

    # X-axis ticks
    step = max(1, n // 8)
    tick_pos = list(range(0, n, step))
    tick_lbl = [pd.Timestamp(ohlc["time"].iloc[ti]).strftime("%m/%d %Hh") for ti in tick_pos]
    ax.set_xticks(tick_pos)
    ax.set_xticklabels(tick_lbl, color=TICK_COLOR, fontsize=7.5, rotation=0)
    ax.tick_params(axis="x", colors=TICK_COLOR, length=3)

    # Y-axis
    ax.tick_params(axis="y", colors=TICK_COLOR, labelsize=7.5)
    ax.yaxis.set_major_formatter(mticker.FormatStrFormatter("%.2f"))
    ax.set_xlim(-0.8, n - 0.2)
    y_pad = y_rng * 0.12
    ax.set_ylim(y_min - y_pad, y_max + y_pad)

    # save
    os.makedirs(out_dir, exist_ok=True)
    ts_str = _safe_filename(str(t_end)[:19])
    fname  = f"{pattern_name}_{ticker}_{ts_str}.png"
    fpath  = os.path.join(out_dir, fname)

    plt.tight_layout(pad=0.8)
    fig.savefig(fpath, dpi=DPI, bbox_inches="tight", facecolor=BG_COLOR)
    plt.close(fig)
    return fpath


# ─────────────────────────────────────────────────────────────────
# Quantity generation (automatic directory organization by family)
# ─────────────────────────────────────────────────────────────────

def generate_all(
    patterns_csv:   str = DEFAULT_PATTERNS_CSV,
    market_csv:     str = DEFAULT_MARKET_CSV,
    out_root:       str = DEFAULT_OUT_ROOT,
    filter_family:  str | None = None,
    filter_pattern: list[str] | None = None,
    filter_ticker:  list[str] | None = None,
    context_bars:   int = CONTEXT_BARS,
) -> list[str]:
    """
    Generate all pattern charts in bulk, saving them to corresponding subdirectories by family.

    Parameters
    ----------
    out_root      : Output root directory, subdirectories candlestick/chart/harmonic are created automatically
    filter_family : Only process the specified family (None = all)
    filter_pattern: Only process the specified pattern name list (None = all)
    filter_ticker : Only process the specified ticker list (None = all)
    """
    print(f"Loading K-line data: {market_csv}")
    market_df = _load_market(market_csv)
    print(f"  {len(market_df)} rows of OHLC, {market_df['ticker'].nunique()} stocks")

    print(f"Loading pattern data: {patterns_csv}")
    patterns_df = _load_patterns(patterns_csv, family=filter_family)

    # ── score filtering: only generate charts for patterns with score >= 0.70 ─────────────────────────────────
    if "score" in patterns_df.columns:
        before_n    = len(patterns_df)
        patterns_df = patterns_df[patterns_df["score"].fillna(0.0) >= 0.70].copy()
        print(f"  [score filtering] score ≥ 0.70: {before_n} → {len(patterns_df)} 条")
    # ─────────────────────────────────────────────────────────────────────────

    # Statistics on the number of each ethnic group
    for fam in ["candlestick", "chart", "harmonic"]:
        cnt = (patterns_df["pattern_family"] == fam).sum()
        if cnt:
            print(f"  {fam} patterns: {cnt}条")
    print(f"  Total: {len(patterns_df)}条")

    # Filter by pattern name
    if filter_pattern:
        fp = [p.lower() for p in filter_pattern]
        patterns_df = patterns_df[patterns_df["pattern_name"].str.lower().isin(fp)]
        print(f"  Filtering pattern {filter_pattern} → {len(patterns_df)}条")

    # Filter by ticker
    if filter_ticker:
        ft = [t.upper() for t in filter_ticker]
        patterns_df = patterns_df[patterns_df["ticker"].str.upper().isin(ft)]
        print(f"  Filtering ticker {filter_ticker} → {len(patterns_df)}条")

    if patterns_df.empty:
        print("No matching patterns found, exiting.")
        return []

    saved      = []
    skip_cnt   = 0
    error_cnt  = 0
    family_cnt = {}

    for idx, row in patterns_df.iterrows():
        fam = str(row.get("pattern_family", "harmonic")).lower()
        # # ── Key Modification: Routing by family to the corresponding subdirectory ──────────────────────
        subdir  = FAMILY_SUBDIR.get(fam, fam)
        out_dir = os.path.join(out_root, subdir)

        label = (f"{row['ticker']} {row['pattern_name']} "
                 f"{row['direction']} {str(row['pattern_start_time'])[:10]}")
        try:
            fpath = plot_pattern(row, market_df, out_dir, context_bars=context_bars)
            if fpath:
                print(f"  ✓ [{fam}] {label} → {os.path.basename(fpath)}")
                saved.append(fpath)
                family_cnt[fam] = family_cnt.get(fam, 0) + 1
            else:
                skip_cnt += 1
        except Exception as e:
            print(f"  ✗ [{fam}] {label} error: {e}")
            error_cnt += 1

    # Summary
    print(f"\n{'='*60}")
    print(f"Total generated: {len(saved)} images (skipped: {skip_cnt}, errors: {error_cnt})")
    for fam, cnt in sorted(family_cnt.items()):
        subdir = FAMILY_SUBDIR.get(fam, fam)
        print(f"  {fam:15s}: {cnt} images → {os.path.join(out_root, subdir)}")
    print(f"{'='*60}")
    return saved


# ─────────────────────────────────────────────────────────────────
# Command line entry
# ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Full pattern candlestick visualization, candlestick / chart / harmonic",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--patterns-csv", default=DEFAULT_PATTERNS_CSV,
                        help="Path to detected_patterns.csv")
    parser.add_argument("--market-csv",   default=DEFAULT_MARKET_CSV,
                        help="Path to market_data.csv")
    parser.add_argument("--out",          default=DEFAULT_OUT_ROOT,
                        help="Root directory for image output, default is data/charts/, subdirectories are automatically created by family")
    parser.add_argument("--family",   choices=["candlestick", "chart", "harmonic"],
                        default=None,
                        help="Generate charts only for the specified family, default is all three families")
    parser.add_argument("--pattern",  nargs="*",
                        help="Generate charts only for specified pattern names, such as Butterfly Gartley Hammer")
    parser.add_argument("--ticker",   nargs="*",
                        help="Generate charts only for specified tickers, such as META NVDA")
    parser.add_argument("--context",  type=int, default=CONTEXT_BARS,
                        help=f"Number of context K-lines before and after the pattern, default is {CONTEXT_BARS}")
    args = parser.parse_args()

    generate_all(
        patterns_csv=args.patterns_csv,
        market_csv=args.market_csv,
        out_root=args.out,
        filter_family=args.family,
        filter_pattern=args.pattern,
        filter_ticker=args.ticker,
        context_bars=args.context,
    )


if __name__ == "__main__":
    main()
