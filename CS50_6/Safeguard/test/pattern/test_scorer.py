"""
test/pattern/test_scorer.py — Three-family scoring system integration test
================================================================
Sources integrated:
  - test_scorer.py        (unit tests + three-family integration tests + threshold sensitivity + summary table)
  - talib_cross_validate.py (Candlestick TA-Lib cross-validation)

Test levels:
  1. Unit tests: verify three-family scoring function logic (local, no DB)
  2. Integration tests: full runner → scorer pipeline, three-family combined comparison
  3. Threshold sensitivity: retained count per family at different thresholds
  4. TA-Lib cross-validation: Candlestick pattern precision/recall (including non-matching samples)

Output:
    Terminal printout + test/pattern/scorer_test_report.txt + test/pattern/scorer_test_results.csv

Usage (from the CS50_6/ directory):
    python Safeguard/test/pattern/test_scorer.py
    python Safeguard/test/pattern/test_scorer.py --unit-only
    python Safeguard/test/pattern/test_scorer.py --ticker AAPL MSFT
    python Safeguard/test/pattern/test_scorer.py --no-talib
    python Safeguard/test/pattern/test_scorer.py --talib-csv path/to/data.csv
================================================================
"""
import sys
import os
import argparse
import importlib
import warnings
import datetime
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

SAFEGUARD = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEST_DIR  = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SAFEGUARD)

from db.connection import get_connection
from pipeline.scorer import (
    score_and_filter,
    SCORE_THRESHOLDS,
    _score_candlestick,
    _score_chart,
    _score_harmonic,
    _trend_matches,
    _SCORERS,
    _TREND_WINDOWS,
    _CANDLE_GROUP_A,
    _CANDLE_GROUP_B,
    _CANDLE_GROUP_C,
)
_TREND_WINDOW = _TREND_WINDOWS["1h"]  # tests target 1h behaviour
from pipeline.runner import run_all_patterns
from detect.utils import standardize_ohlc_columns

ALL_TICKERS = [
    "AAPL", "BA",    "BAC",   "BRK-B", "CAT",
    "CVX",  "GOOGL", "GS",    "JNJ",   "JPM",
    "MA",   "META",  "MS",    "MSFT",  "NVDA",
    "PG",   "UNH",   "V",     "WMT",   "XOM",
]
MONTHS_BACK   = 6
TIME_INTERVAL = "1h"
REPORT_PATH   = os.path.join(TEST_DIR, "scorer_test_report.txt")
CSV_PATH      = os.path.join(TEST_DIR, "scorer_test_results.csv")

SEP  = "=" * 68
SEP2 = "-" * 68

# TA-Lib pattern mapping
TALIB_SPECS = {
    "doji":             {"module": "patterns.candlestick.doji",             "talib": "CDLDOJI",        "sign": None,  "group": "C"},
    "hammer":           {"module": "patterns.candlestick.hammer",           "talib": "CDLHAMMER",      "sign": 1,     "group": "A"},
    "bullish_engulfing":{"module": "patterns.candlestick.bullish_engulfing","talib": "CDLENGULFING",   "sign": 1,     "group": "B"},
    "bearish_engulfing":{"module": "patterns.candlestick.bearish_engulfing","talib": "CDLENGULFING",   "sign": -1,    "group": "B"},
    "morning_star":     {"module": "patterns.candlestick.morning_star",     "talib": "CDLMORNINGSTAR", "sign": 1,     "group": "B"},
    "evening_star":     {"module": "patterns.candlestick.evening_star",     "talib": "CDLEVENINGSTAR", "sign": -1,    "group": "B"},
    "harami_bullish":   {"module": "patterns.candlestick.harami",           "talib": "CDLHARAMI",      "sign": 1,     "group": "B", "bias": "bullish"},
    "harami_bearish":   {"module": "patterns.candlestick.harami",           "talib": "CDLHARAMI",      "sign": -1,    "group": "B", "bias": "bearish"},
    "shooting_star":    {"module": "patterns.candlestick.shooting_star",    "talib": "CDLSHOOTINGSTAR","sign": -1,    "group": "A"},
    "spinning_top":     {"module": "patterns.candlestick.spinning_top",     "talib": "CDLSPINNINGTOP", "sign": None,  "group": "C"},
}

# ════════════════════════════════════════════════════════════════
#  Report writer
# ════════════════════════════════════════════════════════════════

class Reporter:
    def __init__(self, path: str):
        self._path   = path
        self._buffer = []

    def log(self, line: str = ""):
        print(line)
        self._buffer.append(line)

    def save(self):
        with open(self._path, "w", encoding="utf-8") as f:
            f.write("\n".join(self._buffer))
        print(f"\nReport saved → {self._path}")


R = Reporter(REPORT_PATH)
_csv_records: list[dict] = []


# ════════════════════════════════════════════════════════════════
#  DB data fetch
# ════════════════════════════════════════════════════════════════

def fetch_from_db(ticker: str) -> pd.DataFrame:
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30 * MONTHS_BACK)
    sql = """
        SELECT timestamp, open_price, high_price, low_price, close_price, volume
        FROM market_data
        WHERE ticker = %s AND time_interval = %s AND timestamp >= %s
        ORDER BY timestamp ASC
    """
    try:
        conn = get_connection()
        df   = pd.read_sql(sql, conn, params=(ticker, TIME_INTERVAL, cutoff))
        conn.close()
    except Exception as e:
        R.log(f"  [DB ERROR] {ticker}: {e}")
        return pd.DataFrame()

    if df.empty:
        return df

    df = df.rename(columns={
        "open_price": "Open", "high_price": "High",
        "low_price":  "Low",  "close_price": "Close", "volume": "Volume",
    })
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["ticker"]    = ticker
    return df.reset_index(drop=True)


def fetch_available_tickers() -> list[str]:
    sql = "SELECT DISTINCT ticker FROM market_data WHERE time_interval = %s ORDER BY ticker"
    try:
        conn = get_connection()
        df   = pd.read_sql(sql, conn, params=(TIME_INTERVAL,))
        conn.close()
        return df["ticker"].tolist()
    except Exception as e:
        R.log(f"[DB ERROR] Cannot query ticker list: {e}")
        return ALL_TICKERS


# ════════════════════════════════════════════════════════════════
#  1. Unit tests (fully preserved from test_scorer.py original)
# ════════════════════════════════════════════════════════════════

def _make_close(n=60, trend="up") -> np.ndarray:
    base = 100.0
    if trend == "up":   return np.linspace(base, base * 1.10, n)
    if trend == "down": return np.linspace(base, base * 0.90, n)
    return np.full(n, base)


def _unit(desc: str, ok: bool):
    R.log(f"  {'✓' if ok else '✗'}  {desc}")
    _csv_records.append({"section": "unit", "test": desc,
                         "result": "PASS" if ok else "FAIL"})
    return ok


def test_trend_matches() -> bool:
    R.log("\n[Unit] _trend_matches")
    cases = [
        ("bullish", "down", "before", True,  "bullish prior downtrend → True"),
        ("bullish", "up",   "before", False,  "bullish prior uptrend → False"),
        ("bearish", "up",   "before", True,   "bearish prior uptrend → True"),
        ("bullish", "up",   "after",  True,   "bullish subsequent uptrend → True"),
        ("bullish", "down", "after",  False,  "bullish subsequent downtrend → False"),
        ("neutral", "up",   "before", False,  "neutral always → False"),
    ]
    results = [_unit(desc, _trend_matches(t, d, s) == exp) for d, t, s, exp, desc in cases]
    return all(results)


def test_candlestick_scoring() -> bool:
    R.log("\n[Unit] candlestick scoring")
    R.log(f"  Params: trend_window={_TREND_WINDOW['candlestick']}  "
          f"thr_A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"thr_B={SCORE_THRESHOLDS['candlestick_B']}  "
          f"thr_C={SCORE_THRESHOLDS['candlestick_C']}")
    n = 60
    rec = {"direction": "bullish", "raw_confidence": 0.70,
           "pattern_family": "candlestick", "pattern_name": "Bullish Engulfing"}
    s_down, _, tb_down, _ = _score_candlestick(rec, _make_close(n, "down"), n, _TREND_WINDOW)
    s_up,   _, tb_up,   _ = _score_candlestick(rec, _make_close(n, "up"),   n, _TREND_WINDOW)
    R.log(f"  Prior downtrend (trend={tb_down}): score={s_down:.4f}  expected ≈0.80")
    R.log(f"  Prior uptrend   (trend={tb_up}):  score={s_up:.4f}  expected ≈0.70")
    ok = s_down > s_up and abs(s_down - 0.80) < 0.02 and abs(s_up - 0.70) < 0.02
    R.log(f"  → {'✓ passed' if ok else '✗ FAILED'}")
    _csv_records.append({"section": "unit", "test": "candlestick_scoring",
                         "score_pre_down": s_down, "score_pre_up": s_up,
                         "result": "PASS" if ok else "FAIL",
                         "param_trend_window": _TREND_WINDOW["candlestick"]})
    return ok


def test_chart_scoring() -> bool:
    R.log("\n[Unit] chart scoring")
    R.log(f"  Params: trend_window={_TREND_WINDOW['chart']}  threshold={SCORE_THRESHOLDS['chart']}")
    n = 80
    rec = {"direction": "bearish", "raw_confidence": 0.80, "pattern_family": "chart"}
    s_up,   _, tb_up,   _ = _score_chart(rec, _make_close(n, "up"),   n, _TREND_WINDOW)
    s_down, _, tb_down, _ = _score_chart(rec, _make_close(n, "down"), n, _TREND_WINDOW)
    R.log(f"  Prior uptrend   (trend={tb_up}):  score={s_up:.4f}  (expected to include 0.35 bonus)")
    R.log(f"  Prior downtrend (trend={tb_down}): score={s_down:.4f}  (expected no bonus)")
    ok = s_up > s_down
    R.log(f"  → {'✓ passed' if ok else '✗ FAILED'}")
    _csv_records.append({"section": "unit", "test": "chart_scoring",
                         "score_pre_up": s_up, "score_pre_down": s_down,
                         "result": "PASS" if ok else "FAIL",
                         "param_trend_window": _TREND_WINDOW["chart"]})
    return ok


def test_harmonic_scoring() -> bool:
    R.log("\n[Unit] harmonic scoring")
    R.log(f"  Params: trend_window={_TREND_WINDOW['harmonic']}  threshold={SCORE_THRESHOLDS['harmonic']}")
    n = 100
    valid = {0.40, 0.70, 1.00}
    scores = []
    for direction, close_arr, x_idx, d_idx, desc in [
        ("bullish", _make_close(n, "down"), 20, n - 1, "fully aligned → expected 1.00"),
        ("bullish", _make_close(n, "up"),   20, n - 1, "fully misaligned → expected 0.40"),
    ]:
        rec = {"direction": direction, "x_idx": x_idx, "d_idx": d_idx, "pattern_family": "harmonic"}
        score, note, tb, ta = _score_harmonic(rec, close_arr, n, _TREND_WINDOW)
        scores.append(score)
        R.log(f"  {desc}: score={score}  tb={tb} ta={ta}  note='{note}'")
        _unit(f"score ∈ {{0.40,0.70,1.00}}", score in valid)
    ok = scores[0] >= scores[1] and all(s in valid for s in scores)
    R.log(f"  → {'✓ passed' if ok else '✗ FAILED'}")
    return ok


def test_filter_threshold() -> bool:
    R.log("\n[Unit] filter threshold")
    R.log(f"  Thresholds: candlestick_A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"candlestick_C={SCORE_THRESHOLDS['candlestick_C']}")
    n = 30
    df_dummy = pd.DataFrame({"Close": _make_close(n, "flat")})
    raw = [
        {"ticker": "TEST", "pattern_name": "Hammer", "pattern_family": "candlestick",
         "direction": "bullish", "raw_confidence": 0.70,
         "pattern_start_time": None, "pattern_end_time": None,
         "duration_bars": 1, "duration_hours": 1.0,
         "reference_time": None, "context_label": "Positive"},
        {"ticker": "TEST", "pattern_name": "Doji", "pattern_family": "candlestick",
         "direction": "neutral", "raw_confidence": 0.40,
         "pattern_start_time": None, "pattern_end_time": None,
         "duration_bars": 1, "duration_hours": 1.0,
         "reference_time": None, "context_label": "Neutral"},
    ]
    filtered   = score_and_filter(raw, df_dummy)
    kept_names = [r["pattern_name"] for r in filtered]
    ok = "Hammer" in kept_names and "Doji" not in kept_names
    R.log(f"  Input 2 records → filtered to {len(filtered)} records")
    _unit("Hammer (score>=0.60) kept", "Hammer" in kept_names)
    _unit("Doji   (score<0.65) discarded", "Doji" not in kept_names)
    leaked = [f for r in filtered for f in ("raw_confidence", "x_idx", "d_idx") if f in r]
    _unit("Temporary fields cleared", not leaked)
    R.log(f"  → {'✓ passed' if ok else '✗ FAILED'}")
    return ok


def run_unit_tests() -> bool:
    R.log(SEP)
    R.log("  UNIT TESTS — three-family scoring logic verification")
    R.log(SEP)
    results = [
        test_trend_matches(),
        test_candlestick_scoring(),
        test_chart_scoring(),
        test_harmonic_scoring(),
        test_filter_threshold(),
    ]
    passed = sum(results)
    R.log(f"\n  Unit Tests: {passed}/{len(results)} passed")
    return all(results)


# ════════════════════════════════════════════════════════════════
#  2. Integration tests (three families combined, fully preserved from test_scorer.py original)
# ════════════════════════════════════════════════════════════════

def run_integration_test(ticker: str, df: pd.DataFrame) -> dict:
    R.log(f"\n{SEP}")
    R.log(f"  {ticker}  ({len(df)} bars, "
          f"{str(df['timestamp'].iloc[0])[:10]} → {str(df['timestamp'].iloc[-1])[:10]})")
    R.log(SEP)

    raw = run_all_patterns(ticker, df)
    R.log(f"  Raw patterns detected: {len(raw)}")

    family_raw: dict[str, int] = {}
    for r in raw:
        f = r.get("pattern_family", "unknown")
        family_raw[f] = family_raw.get(f, 0) + 1

    filtered = score_and_filter(raw, df)

    family_kept: dict[str, int] = {}
    for r in filtered:
        f = r.get("pattern_family", "unknown")
        family_kept[f] = family_kept.get(f, 0) + 1

    # Three-family comparison table
    R.log(f"\n  {'Family':<14} {'Raw':>6} {'Kept':>6} {'Filter%':>7}  {'Thresh':>6}")
    R.log(f"  {SEP2}")
    families = sorted(set(list(family_raw) + list(family_kept)))
    for f in families:
        before = family_raw.get(f, 0)
        after  = family_kept.get(f, 0)
        rate   = (1 - after / before) * 100 if before > 0 else 0.0
        thr    = SCORE_THRESHOLDS.get(f, "?")
        R.log(f"  {f:<14} {before:>6} {after:>6} {rate:>6.0f}%   {thr:>4}")
    R.log(f"  {SEP2}")
    total_b = len(raw)
    total_a = len(filtered)
    total_r = (1 - total_a / total_b) * 100 if total_b > 0 else 0.0
    R.log(f"  {'TOTAL':<14} {total_b:>6} {total_a:>6} {total_r:>6.0f}%")

    # Kept pattern details
    if filtered:
        R.log(f"\n  Kept pattern details:")
        R.log(f"  {'Family':<14} {'Pattern name':<28} {'Direction':<9} {'score':>6}  quality_note")
        R.log(f"  {SEP2}")
        for r in sorted(filtered, key=lambda x: -x.get("score", 0)):
            R.log(f"  {r.get('pattern_family',''):<14} "
                  f"{r.get('pattern_name',''):<28} "
                  f"{r.get('direction',''):<9} "
                  f"{r.get('score', 0):>6.4f}  "
                  f"{r.get('quality_note','')}")

    summary = {
        "ticker":         ticker,
        "bars":           len(df),
        "raw_total":      total_b,
        "kept_total":     total_a,
        "filter_rate":    total_r,
        "by_family_raw":  family_raw,
        "by_family_kept": family_kept,
    }

    # CSV records (expanded to three families)
    _csv_records.append({
        "section": "integration", "ticker": ticker, "bars": len(df),
        "raw_total": total_b, "kept_total": total_a, "filter_rate_pct": round(total_r, 1),
        "raw_candlestick": family_raw.get("candlestick", 0),
        "kept_candlestick": family_kept.get("candlestick", 0),
        "raw_chart": family_raw.get("chart", 0),
        "kept_chart": family_kept.get("chart", 0),
        "raw_harmonic": family_raw.get("harmonic", 0),
        "kept_harmonic": family_kept.get("harmonic", 0),
        "param_thr_candlestick_A": SCORE_THRESHOLDS["candlestick_A"],
        "param_thr_candlestick_B": SCORE_THRESHOLDS["candlestick_B"],
        "param_thr_candlestick_C": SCORE_THRESHOLDS["candlestick_C"],
        "param_thr_chart": SCORE_THRESHOLDS["chart"],
        "param_thr_harmonic": SCORE_THRESHOLDS["harmonic"],
        "param_window_candlestick": _TREND_WINDOW["candlestick"],
        "param_window_chart": _TREND_WINDOW["chart"],
        "param_window_harmonic": _TREND_WINDOW["harmonic"],
    })

    return summary


# ════════════════════════════════════════════════════════════════
#  3. Threshold sensitivity (fully preserved from test_scorer.py original, three families side by side)
# ════════════════════════════════════════════════════════════════

def run_threshold_sensitivity(ticker: str, df: pd.DataFrame):
    R.log(f"\n  [Threshold sensitivity] {ticker}")
    raw = run_all_patterns(ticker, df)
    if not raw:
        R.log("  (no detection results)")
        return

    close_col = "Close" if "Close" in df.columns else "close"
    close_arr = df[close_col].to_numpy(dtype=float)
    n = len(close_arr)

    family_scores: dict[str, list] = {}
    for record in raw:
        family    = record.get("pattern_family", "candlestick")
        scorer_fn = _SCORERS.get(family)
        if scorer_fn is None:
            continue
        score, _, _, _ = scorer_fn(record, close_arr, n, _TREND_WINDOW)
        family_scores.setdefault(family, []).append(score)

    thresholds = [0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.80]
    families   = sorted(family_scores.keys())

    header = f"  {'Thresh':>6}  " + "  ".join(f"{f:<16}" for f in families)
    R.log(header)
    R.log(f"  {'-' * (len(header) - 2)}")
    for thr in thresholds:
        row = f"  {thr:.2f}   "
        for f in families:
            scores = family_scores.get(f, [])
            kept   = sum(1 for s in scores if s >= thr)
            total  = len(scores)
            cur    = SCORE_THRESHOLDS.get(f, 0)
            tag    = " ←" if abs(thr - cur) < 0.01 else "  "
            row   += f"{kept:>3}/{total:<3}{tag}          "
            _csv_records.append({
                "section": "threshold_sensitivity", "ticker": ticker,
                "family": f, "threshold": thr,
                "kept": kept, "total": total,
                "is_current": abs(thr - cur) < 0.01,
            })
        R.log(row)


# ════════════════════════════════════════════════════════════════
#  4. Summary table (fully preserved from test_scorer.py original, three families side by side)
# ════════════════════════════════════════════════════════════════

def print_summary(summaries: list[dict]):
    R.log(f"\n{SEP}")
    R.log("  SUMMARY — all tickers (three families side by side)")
    R.log(SEP)
    R.log(f"  {'Ticker':<8} {'Bars':>5} {'Raw':>6} {'Kept':>6} {'Filter%':>7}  "
          f"{'C raw':>5} {'C kpt':>5}  {'CH raw':>6} {'CH kpt':>6}  {'H raw':>5} {'H kpt':>5}")
    R.log(f"  {SEP2}")

    total_raw = total_kept = 0
    for s in summaries:
        raw_c  = s["by_family_raw"].get("candlestick", 0)
        kept_c = s["by_family_kept"].get("candlestick", 0)
        raw_ch = s["by_family_raw"].get("chart", 0)
        kept_ch= s["by_family_kept"].get("chart", 0)
        raw_h  = s["by_family_raw"].get("harmonic", 0)
        kept_h = s["by_family_kept"].get("harmonic", 0)
        total_raw  += s["raw_total"]
        total_kept += s["kept_total"]
        R.log(f"  {s['ticker']:<8} {s['bars']:>5} {s['raw_total']:>6} "
              f"{s['kept_total']:>6} {s['filter_rate']:>6.0f}%  "
              f"{raw_c:>5} {kept_c:>4}  "
              f"{raw_ch:>6} {kept_ch:>5}  "
              f"{raw_h:>5} {kept_h:>4}")

    R.log(f"  {SEP2}")
    overall_rate = (1 - total_kept / total_raw) * 100 if total_raw > 0 else 0
    R.log(f"  {'TOTAL':<8} {'':>5} {total_raw:>6} {total_kept:>6} {overall_rate:>6.0f}%")
    R.log(f"\n  Column key: C=candlestick, CH=chart, H=harmonic")
    R.log(f"  Thresholds: candlestick_A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"candlestick_B={SCORE_THRESHOLDS['candlestick_B']}  "
          f"candlestick_C={SCORE_THRESHOLDS['candlestick_C']}  "
          f"chart={SCORE_THRESHOLDS['chart']}  "
          f"harmonic={SCORE_THRESHOLDS['harmonic']}")
    R.log(f"  trend_window: candlestick={_TREND_WINDOW['candlestick']}  "
          f"chart={_TREND_WINDOW['chart']}  harmonic={_TREND_WINDOW['harmonic']}")


# ════════════════════════════════════════════════════════════════
#  5. TA-Lib cross-validation (fully preserved from talib_cross_validate.py logic)
# ════════════════════════════════════════════════════════════════

def _extract_python_hits(result, direction_bias=None) -> set:
    if result is None:
        return set()
    frame = pd.DataFrame(result) if isinstance(result, list) else result.copy()
    if frame.empty:
        return set()

    if direction_bias:
        for col in ("direction_bias", "direction", "pattern_direction"):
            if col in frame.columns:
                frame = frame.loc[frame[col] == direction_bias]
                break

    time_col = next((c for c in ("signal_time", "pattern_end_time", "timestamp", "time")
                     if c in frame.columns), None)
    if time_col is None:
        return set()

    if "ticker" not in frame.columns:
        frame["ticker"] = "UNKNOWN"

    timestamps = pd.to_datetime(frame[time_col], errors="coerce", utc=True).dt.tz_localize(None)
    frame = frame.assign(_mt=timestamps).dropna(subset=["_mt"])
    return {(str(r["ticker"]), pd.Timestamp(r["_mt"]))
            for _, r in frame[["ticker", "_mt"]].iterrows()}


def _extract_talib_hits(data: pd.DataFrame, talib_name: str, sign) -> set:
    import talib as tl
    talib_func = getattr(tl, talib_name)
    hits: set = set()
    for ticker, group in data.groupby("ticker", sort=False):
        group = group.sort_values("timestamp").reset_index(drop=True)
        output = talib_func(
            group["open"].to_numpy(dtype=float),
            group["high"].to_numpy(dtype=float),
            group["low"].to_numpy(dtype=float),
            group["close"].to_numpy(dtype=float),
        )
        mask = (output != 0) if sign is None else (output > 0 if sign > 0 else output < 0)
        for ts in pd.to_datetime(group.loc[mask, "timestamp"],
                                  errors="coerce", utc=True).dt.tz_localize(None).dropna():
            hits.add((str(ticker), pd.Timestamp(ts)))
    return hits


def run_talib_validation(csv_path: str):
    R.log(f"\n{SEP}")
    R.log("  TA-Lib cross-validation — Candlestick pattern precision / recall")
    R.log(SEP)
    R.log(f"  Data: {csv_path}")
    R.log(f"  Params: trend_window={_TREND_WINDOW['candlestick']}\n")

    try:
        import talib  # noqa
    except ImportError:
        R.log("  [SKIP] TA-Lib not installed. Please run: pip install TA-Lib")
        return

    raw_data  = pd.read_csv(csv_path)
    talib_data = standardize_ohlc_columns(raw_data)

    R.log(f"  {'Pattern':<22} {'Group':<4} {'Thresh':>6} "
          f"{'Python':>8} {'TA-Lib':>8} {'Overlap':>8} "
          f"{'Precision':>10} {'Recall':>8}")
    R.log(f"  {SEP2}")

    for name, spec in TALIB_SPECS.items():
        mod    = importlib.import_module(spec["module"])
        result = mod.detect(raw_data.copy())

        py_hits = _extract_python_hits(result, spec.get("bias"))
        tl_hits = _extract_talib_hits(talib_data, spec["talib"], spec["sign"])

        overlap    = py_hits & tl_hits
        py_only    = py_hits - tl_hits
        tl_only    = tl_hits - py_hits
        py_count   = len(py_hits)
        tl_count   = len(tl_hits)
        ov_count   = len(overlap)
        precision  = round(ov_count / py_count, 4) if py_count else None
        recall     = round(ov_count / tl_count, 4) if tl_count else None

        grp = spec["group"]
        thr = SCORE_THRESHOLDS[f"candlestick_{grp}"]
        ps  = f"{precision:.4f}" if precision is not None else "    N/A"
        rs  = f"{recall:.4f}"    if recall    is not None else "    N/A"

        R.log(f"  {name:<22} {grp:<4} {thr:>6} "
              f"{py_count:>8} {tl_count:>8} {ov_count:>8} "
              f"{ps:>10} {rs:>8}")

        # Non-matching samples (from talib_cross_validate.py _compute_summary)
        py_only_ex = [f"{t}@{ts.isoformat()}" for t, ts in sorted(py_only)[:5]]
        tl_only_ex = [f"{t}@{ts.isoformat()}" for t, ts in sorted(tl_only)[:5]]
        if py_only_ex:
            R.log(f"    python-only: {', '.join(py_only_ex)}")
        if tl_only_ex:
            R.log(f"    talib-only:  {', '.join(tl_only_ex)}")

        _csv_records.append({
            "section": "talib", "pattern": name, "group": grp,
            "python_hits": py_count, "talib_hits": tl_count, "overlap_hits": ov_count,
            "precision_vs_talib": precision, "recall_vs_talib": recall,
            "python_only_examples": "; ".join(py_only_ex),
            "talib_only_examples":  "; ".join(tl_only_ex),
            "param_threshold": thr,
            "param_trend_window": _TREND_WINDOW["candlestick"],
        })

    # Averages
    precs = [r["precision_vs_talib"] for r in _csv_records
             if r.get("section") == "talib" and r["precision_vs_talib"] is not None]
    recs  = [r["recall_vs_talib"]    for r in _csv_records
             if r.get("section") == "talib" and r["recall_vs_talib"]    is not None]
    R.log(f"  {SEP2}")
    R.log(f"  {'AVERAGE':<22} {'':>4} {'':>6} {'':>8} {'':>8} {'':>8} "
          f"{np.mean(precs):>10.4f} {np.mean(recs):>8.4f}")


# ════════════════════════════════════════════════════════════════
#  main
# ════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker",    nargs="+", default=None,
                        help="Specify test tickers (default: all 20)")
    parser.add_argument("--unit-only", action="store_true",
                        help="Run unit tests only, no DB access")
    parser.add_argument("--no-talib",  action="store_true",
                        help="Skip TA-Lib cross-validation")
    parser.add_argument("--talib-csv", default=None,
                        help="CSV path for TA-Lib validation (default: Safeguard/data/data.csv)")
    args = parser.parse_args()

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    R.log(SEP)
    R.log("  scorer.py integration test report")
    R.log(f"  Generated at: {now}")
    R.log(f"  Data source: DB market_data (last {MONTHS_BACK} months, {TIME_INTERVAL})")
    R.log(f"  Thresholds: candlestick_A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"candlestick_B={SCORE_THRESHOLDS['candlestick_B']}  "
          f"candlestick_C={SCORE_THRESHOLDS['candlestick_C']}  "
          f"chart={SCORE_THRESHOLDS['chart']}  "
          f"harmonic={SCORE_THRESHOLDS['harmonic']}")
    R.log(f"  trend_window: candlestick={_TREND_WINDOW['candlestick']}  "
          f"chart={_TREND_WINDOW['chart']}  harmonic={_TREND_WINDOW['harmonic']}")
    R.log(SEP)

    # Unit tests
    unit_ok = run_unit_tests()

    if args.unit_only:
        pd.DataFrame(_csv_records).to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
        R.save()
        print(f"CSV saved → {CSV_PATH}")
        sys.exit(0 if unit_ok else 1)

    # Integration tests
    R.log(f"\nConnecting to DB ...")
    available = fetch_available_tickers()
    tickers   = args.ticker if args.ticker else [t for t in ALL_TICKERS if t in available]
    R.log(f"Test tickers ({len(tickers)}): {tickers}")

    summaries = []
    for ticker in tickers:
        df = fetch_from_db(ticker)
        if df.empty:
            R.log(f"\n[SKIP] {ticker}: no data in DB")
            continue
        summary = run_integration_test(ticker, df)
        run_threshold_sensitivity(ticker, df)
        summaries.append(summary)

    if summaries:
        print_summary(summaries)

    # TA-Lib cross-validation
    if not args.no_talib:
        csv_path = args.talib_csv or os.path.join(SAFEGUARD, "data", "data.csv")
        if os.path.exists(csv_path):
            run_talib_validation(csv_path)
        else:
            R.log(f"\n[SKIP] TA-Lib CSV does not exist: {csv_path}  Use --talib-csv to specify a path")

    R.log(f"\n{SEP}")
    R.log("  Tests complete")
    R.log(SEP)

    pd.DataFrame(_csv_records).to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
    R.save()
    print(f"CSV saved → {CSV_PATH}")


if __name__ == "__main__":
    main()
