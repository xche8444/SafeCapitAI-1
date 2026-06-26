"""
test/pattern/test_candlestick.py — Candlestick Pattern Family Specific Test

= ... + shape_bonus(≤0.30) + pre_trend(0.25) + post_trend(0.10) Threshold 0.60

Group B: 0.40 + shape_bonus(≤0.25) + pre_trend(0.25) + post_trend(0.10) Threshold 0.55

Group C: 0.40 + shape_bonus(≤0.20) + trend_clarity(0.20) Threshold 0.65

Output:

Terminal prints + test/pattern/test_candlestick_report.txt + test/pattern/test_candlestick_results.csv

Running method (in CS50_6/ directory):

python Safeguard/test/pattern/test_candlestick.py

python Safeguard/test/pattern/test_candlestick.py --unit-only

python Safeguard/test/pattern/test_candlestick.py --no-talib

python Safeguard/test/pattern/test_candlestick.py --talib-csv path/to/data.csv 
python Safeguard/test/pattern/test_candlestick.py --ticker AAPL MSFT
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
REPORT_PATH   = os.path.join(TEST_DIR, "test_candlestick_report.txt")
CSV_PATH      = os.path.join(TEST_DIR, "test_candlestick_results.csv")

SEP  = "=" * 68
SEP2 = "-" * 68

# TA-Lib mapping (10 patterns)
TALIB_SPECS = {
    "doji":             {"module": "patterns.candlestick.doji",             "talib": "CDLDOJI",        "sign": None,  "group": "C"},
    "hammer":           {"module": "patterns.candlestick.hammer",           "talib": "CDLHAMMER",      "sign": 1,     "group": "A"},
    "shooting_star":    {"module": "patterns.candlestick.shooting_star",    "talib": "CDLSHOOTINGSTAR","sign": -1,    "group": "A"},
    "spinning_top":     {"module": "patterns.candlestick.spinning_top",     "talib": "CDLSPINNINGTOP", "sign": None,  "group": "C"},
    "bullish_engulfing":{"module": "patterns.candlestick.bullish_engulfing","talib": "CDLENGULFING",   "sign": 1,     "group": "B"},
    "bearish_engulfing":{"module": "patterns.candlestick.bearish_engulfing","talib": "CDLENGULFING",   "sign": -1,    "group": "B"},
    "morning_star":     {"module": "patterns.candlestick.morning_star",     "talib": "CDLMORNINGSTAR", "sign": 1,     "group": "B"},
    "evening_star":     {"module": "patterns.candlestick.evening_star",     "talib": "CDLEVENINGSTAR", "sign": -1,    "group": "B"},
    "harami_bullish":   {"module": "patterns.candlestick.harami",           "talib": "CDLHARAMI",      "sign": 1,     "group": "C", "bias": "bullish"},
    "harami_bearish":   {"module": "patterns.candlestick.harami",           "talib": "CDLHARAMI",      "sign": -1,    "group": "C", "bias": "bearish"},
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
        R.log(f"[DB ERROR] {e}")
        return ALL_TICKERS


# ════════════════════════════════════════════════════════════════
#  1. Unit tests — Candlestick three-group scoring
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
    R.log("\n[Unit-1] _trend_matches direction check")
    cases = [
        ("bullish", "down", "before", True,  "bullish + prior downtrend → True"),
        ("bullish", "up",   "before", False,  "bullish + prior uptrend → False"),
        ("bearish", "up",   "before", True,   "bearish + prior uptrend → True"),
        ("bullish", "up",   "after",  True,   "bullish + subsequent uptrend → True"),
        ("bullish", "down", "after",  False,  "bullish + subsequent downtrend → False"),
        ("neutral", "up",   "before", False,  "neutral always → False"),
    ]
    results = [_unit(desc, _trend_matches(t, d, s) == exp) for d, t, s, exp, desc in cases]
    return all(results)


def test_group_a_scoring() -> bool:
    """Group A (Hammer / Inverted Hammer / Shooting Star): strongly depends on prior trend"""
    R.log(f"\n[Unit-2] Group A scoring (Hammer etc., threshold={SCORE_THRESHOLDS['candlestick_A']}, "
          f"trend_window={_TREND_WINDOW['candlestick']})")
    R.log(f"  Formula: 0.35 + shape_bonus(<=0.30) + pre_trend(0.25) + post_trend(0.10)")
    n = 60
    results = []
    for name, direction, trend, lo, hi, desc in [
        ("Hammer",          "bullish", "down", 0.60, 1.00, "prior downtrend → high score (above threshold)"),
        ("Hammer",          "bullish", "up",   0.35, 0.65, "prior uptrend → low score (may be below threshold)"),
        ("Shooting Star",   "bearish", "up",   0.60, 1.00, "prior uptrend → high score (above threshold)"),
        ("Inverted Hammer", "bullish", "down", 0.60, 1.00, "prior downtrend → high score"),
    ]:
        rec = {"direction": direction, "raw_confidence": 0.75,
               "pattern_family": "candlestick", "pattern_name": name}
        score, _, _, _ = _score_candlestick(rec, _make_close(n, trend), n, _TREND_WINDOW)
        ok = lo <= score <= hi
        results.append(_unit(f"{name} / {trend}: score={score:.4f}  expected[{lo},{hi}]  {desc}", ok))
        _csv_records[-1].update({"score": score, "group": "A",
                                  "param_trend_window": _TREND_WINDOW["candlestick"],
                                  "param_threshold": SCORE_THRESHOLDS["candlestick_A"]})
    return all(results)


def test_group_b_scoring() -> bool:
    """Group B (Engulfing / Morning Star / Evening Star): internal structure already contains information"""
    R.log(f"\n[Unit-3] Group B scoring (Engulfing etc., threshold={SCORE_THRESHOLDS['candlestick_B']}, "
          f"trend_window={_TREND_WINDOW['candlestick']})")
    R.log(f"  Formula: 0.40 + shape_bonus(<=0.25) + pre_trend(0.25) + post_trend(0.10)")
    n = 60
    results = []
    for name, direction, trend, lo, hi, desc in [
        ("Bullish Engulfing", "bullish", "down", 0.60, 1.00, "prior downtrend → high score"),
        ("Bullish Engulfing", "bullish", "up",   0.40, 0.75, "prior uptrend → lower score"),
        ("Bearish Engulfing", "bearish", "up",   0.60, 1.00, "prior uptrend → high score"),
        ("Morning Star",      "bullish", "down", 0.60, 1.00, "prior downtrend → high score"),
        ("Evening Star",      "bearish", "up",   0.60, 1.00, "prior uptrend → high score"),
    ]:
        rec = {"direction": direction, "raw_confidence": 0.75,
               "pattern_family": "candlestick", "pattern_name": name}
        score, _, _, _ = _score_candlestick(rec, _make_close(n, trend), n, _TREND_WINDOW)
        ok = lo <= score <= hi
        results.append(_unit(f"{name} / {trend}: score={score:.4f}  expected[{lo},{hi}]  {desc}", ok))
        _csv_records[-1].update({"score": score, "group": "B",
                                  "param_trend_window": _TREND_WINDOW["candlestick"],
                                  "param_threshold": SCORE_THRESHOLDS["candlestick_B"]})
    return all(results)


def test_group_c_scoring() -> bool:
    """Group C (Doji / Spinning Top / Harami): only checks whether it appears at the end of a clear trend"""
    R.log(f"\n[Unit-4] Group C scoring (Doji etc., threshold={SCORE_THRESHOLDS['candlestick_C']}, "
          f"trend_window={_TREND_WINDOW['candlestick']})")
    R.log(f"  Formula: 0.40 + shape_bonus(<=0.20) + trend_clarity(0.20)")
    n = 60
    results = []
    for name, trend, lo, hi, desc in [
        ("Doji",         "up",   0.55, 0.90, "clear uptrend → add clarity bonus"),
        ("Doji",         "down", 0.55, 0.90, "clear downtrend → add clarity bonus"),
        ("Doji",         "flat", 0.40, 0.65, "flat / no trend → no clarity bonus"),
        ("Spinning Top", "up",   0.55, 0.90, "clear trend → add bonus"),
        ("Harami",       "flat", 0.40, 0.65, "flat → no bonus"),
    ]:
        rec = {"direction": "neutral", "raw_confidence": 0.75,
               "pattern_family": "candlestick", "pattern_name": name}
        score, _, _, _ = _score_candlestick(rec, _make_close(n, trend), n, _TREND_WINDOW)
        ok = lo <= score <= hi
        results.append(_unit(f"{name} / {trend}: score={score:.4f}  expected[{lo},{hi}]  {desc}", ok))
        _csv_records[-1].update({"score": score, "group": "C",
                                  "param_trend_window": _TREND_WINDOW["candlestick"],
                                  "param_threshold": SCORE_THRESHOLDS["candlestick_C"]})
    return all(results)


def test_filter_threshold() -> bool:
    R.log(f"\n[Unit-5] Filter threshold verification")
    R.log(f"  Thresholds: Group A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"Group B={SCORE_THRESHOLDS['candlestick_B']}  "
          f"Group C={SCORE_THRESHOLDS['candlestick_C']}")
    n = 30
    df_dummy = pd.DataFrame({"Close": _make_close(n, "down")})
    raw = [
        {"ticker": "TEST", "pattern_name": "Hammer", "pattern_family": "candlestick",
         "direction": "bullish", "raw_confidence": 0.80,
         "pattern_start_time": None, "pattern_end_time": None,
         "duration_bars": 1, "duration_hours": 1.0,
         "reference_time": None, "context_label": "Positive"},
        {"ticker": "TEST", "pattern_name": "Doji", "pattern_family": "candlestick",
         "direction": "neutral", "raw_confidence": 0.20,
         "pattern_start_time": None, "pattern_end_time": None,
         "duration_bars": 1, "duration_hours": 1.0,
         "reference_time": None, "context_label": "Neutral"},
    ]
    filtered   = score_and_filter(raw, df_dummy)
    kept_names = [r["pattern_name"] for r in filtered]
    leaked     = [f for r in filtered for f in ("raw_confidence", "x_idx", "d_idx") if f in r]
    R.log(f"  Input 2 records → filtered to {len(filtered)} records")
    results = [
        _unit("Hammer (raw_confidence=0.80, prior downtrend) kept", "Hammer" in kept_names),
        _unit("Doji   (raw_confidence=0.20, no trend) discarded",    "Doji"   not in kept_names),
        _unit("Temporary fields cleared (not written to DB)",         not leaked),
    ]
    return all(results)


def run_unit_tests() -> bool:
    R.log(SEP)
    R.log("  Part 1: Unit tests — Candlestick three-group scoring logic verification")
    R.log(SEP)
    results = [
        test_trend_matches(),
        test_group_a_scoring(),
        test_group_b_scoring(),
        test_group_c_scoring(),
        test_filter_threshold(),
    ]
    passed = sum(results)
    R.log(f"\n  Unit tests: {passed}/{len(results)} passed")
    return all(results)


# ════════════════════════════════════════════════════════════════
#  2. DB integration test — candlestick family only
# ════════════════════════════════════════════════════════════════

def run_integration_test(ticker: str, df: pd.DataFrame) -> dict:
    R.log(f"\n{SEP}")
    R.log(f"  {ticker}  ({len(df)} bars, "
          f"{str(df['timestamp'].iloc[0])[:10]} → {str(df['timestamp'].iloc[-1])[:10]})")
    R.log(SEP)

    # Filter to candlestick family only
    raw      = run_all_patterns(ticker, df)
    raw_c    = [r for r in raw if r.get("pattern_family") == "candlestick"]
    filtered = score_and_filter(raw_c, df)

    R.log(f"\n  {'Pattern name':<28} {'Group':<4} {'Direction':<9} {'score':>6}  quality_note")
    R.log(f"  {SEP2}")

    # Count per group
    group_raw  = {"A": 0, "B": 0, "C": 0}
    group_kept = {"A": 0, "B": 0, "C": 0}
    for r in raw_c:
        n = r.get("pattern_name", "")
        if n in _CANDLE_GROUP_A: group_raw["A"] += 1
        elif n in _CANDLE_GROUP_C: group_raw["C"] += 1
        else: group_raw["B"] += 1
    for r in sorted(filtered, key=lambda x: -x.get("score", 0)):
        n = r.get("pattern_name", "")
        grp = "A" if n in _CANDLE_GROUP_A else ("C" if n in _CANDLE_GROUP_C else "B")
        group_kept[grp] += 1
        R.log(f"  {n:<28} {grp:<4} {r.get('direction',''):<9} "
              f"{r.get('score', 0):>6.4f}  {r.get('quality_note','')}")

    R.log(f"  {SEP2}")
    rate = (1 - len(filtered) / len(raw_c)) * 100 if raw_c else 0.0
    R.log(f"  Detected: {len(raw_c)}  →  Kept: {len(filtered)}  (filter rate {rate:.0f}%)")
    R.log(f"  Group A: {group_raw['A']}→{group_kept['A']}  "
          f"Group B: {group_raw['B']}→{group_kept['B']}  "
          f"Group C: {group_raw['C']}→{group_kept['C']}")

    summary = {
        "ticker": ticker, "bars": len(df),
        "raw_total": len(raw_c), "kept_total": len(filtered),
        "filter_rate": rate,
        "raw_A": group_raw["A"], "kept_A": group_kept["A"],
        "raw_B": group_raw["B"], "kept_B": group_kept["B"],
        "raw_C": group_raw["C"], "kept_C": group_kept["C"],
    }
    _csv_records.append({
        "section": "integration", **summary,
        "param_thr_A": SCORE_THRESHOLDS["candlestick_A"],
        "param_thr_B": SCORE_THRESHOLDS["candlestick_B"],
        "param_thr_C": SCORE_THRESHOLDS["candlestick_C"],
        "param_trend_window": _TREND_WINDOW["candlestick"],
    })
    return summary


# ════════════════════════════════════════════════════════════════
#  3. Threshold sensitivity — Candlestick three groups side by side
# ════════════════════════════════════════════════════════════════

def run_threshold_sensitivity(ticker: str, df: pd.DataFrame):
    R.log(f"\n  [Threshold sensitivity] {ticker}")
    raw   = run_all_patterns(ticker, df)
    raw_c = [r for r in raw if r.get("pattern_family") == "candlestick"]
    if not raw_c:
        R.log("  (no candlestick detection results)"); return

    close_arr = df["Close"].to_numpy(dtype=float) if "Close" in df.columns else np.array([])
    n = len(close_arr)

    group_scores = {"A": [], "B": [], "C": []}
    for record in raw_c:
        score, _, _, _ = _score_candlestick(record, close_arr, n, _TREND_WINDOW)
        name = record.get("pattern_name", "")
        grp  = "A" if name in _CANDLE_GROUP_A else ("C" if name in _CANDLE_GROUP_C else "B")
        group_scores[grp].append(score)

    thresholds = [0.40, 0.50, 0.55, 0.60, 0.65, 0.70, 0.80]
    R.log(f"  {'Thresh':>5}  {'Group A (Hammer etc.)':>21}  {'Group B (Engulfing etc.)':>24}  {'Group C (Doji etc.)':>20}")
    R.log(f"  {'─'*58}")
    for thr in thresholds:
        row = f"  {thr:.2f}  "
        for grp, thr_key in [("A","candlestick_A"), ("B","candlestick_B"), ("C","candlestick_C")]:
            scores = group_scores[grp]
            kept   = sum(1 for s in scores if s >= thr)
            total  = len(scores)
            cur    = SCORE_THRESHOLDS[thr_key]
            tag    = " ←" if abs(thr - cur) < 0.01 else "  "
            row   += f"  {kept:>3}/{total:<3}{tag}       "
            _csv_records.append({
                "section": "threshold_sensitivity", "ticker": ticker,
                "group": grp, "threshold": thr, "kept": kept, "total": total,
                "is_current": abs(thr - cur) < 0.01,
            })
        R.log(row)


# ════════════════════════════════════════════════════════════════
#  4. Summary table
# ════════════════════════════════════════════════════════════════

def print_summary(summaries: list[dict]):
    R.log(f"\n{SEP}")
    R.log("  SUMMARY — Candlestick integration test (all tickers)")
    R.log(SEP)
    R.log(f"  {'Ticker':<8} {'Bars':>5} {'Raw':>6} {'Kept':>6} {'Filter':>7}  "
          f"{'A raw':>5}{'A kpt':>5}  {'B raw':>5}{'B kpt':>5}  {'C raw':>5}{'C kpt':>5}")
    R.log(f"  {SEP2}")

    total_raw = total_kept = 0
    for s in summaries:
        total_raw  += s["raw_total"]
        total_kept += s["kept_total"]
        R.log(f"  {s['ticker']:<8} {s['bars']:>5} {s['raw_total']:>6} "
              f"{s['kept_total']:>6} {s['filter_rate']:>6.0f}%  "
              f"{s['raw_A']:>5}{s['kept_A']:>4}  "
              f"{s['raw_B']:>5}{s['kept_B']:>4}  "
              f"{s['raw_C']:>5}{s['kept_C']:>4}")

    R.log(f"  {SEP2}")
    overall = (1 - total_kept / total_raw) * 100 if total_raw > 0 else 0
    R.log(f"  {'TOTAL':<8} {'':>5} {total_raw:>6} {total_kept:>6} {overall:>6.0f}%")
    R.log(f"\n  Thresholds: Group A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"Group B={SCORE_THRESHOLDS['candlestick_B']}  "
          f"Group C={SCORE_THRESHOLDS['candlestick_C']}  "
          f"trend_window={_TREND_WINDOW['candlestick']}")


# ════════════════════════════════════════════════════════════════
#  5. TA-Lib cross-validation
# ════════════════════════════════════════════════════════════════

def _extract_python_hits(result, direction_bias=None) -> set:
    if result is None: return set()
    frame = pd.DataFrame(result) if isinstance(result, list) else result.copy()
    if frame.empty: return set()
    if direction_bias:
        for col in ("direction_bias", "direction", "pattern_direction"):
            if col in frame.columns:
                frame = frame.loc[frame[col] == direction_bias]; break
    time_col = next((c for c in ("signal_time","pattern_end_time","timestamp","time")
                     if c in frame.columns), None)
    if time_col is None: return set()
    if "ticker" not in frame.columns: frame["ticker"] = "UNKNOWN"
    ts = pd.to_datetime(frame[time_col], errors="coerce", utc=True).dt.tz_localize(None)
    frame = frame.assign(_mt=ts).dropna(subset=["_mt"])
    return {(str(r["ticker"]), pd.Timestamp(r["_mt"]))
            for _, r in frame[["ticker", "_mt"]].iterrows()}


def _extract_talib_hits(data: pd.DataFrame, talib_name: str, sign) -> set:
    import talib as tl
    fn = getattr(tl, talib_name); hits: set = set()
    for ticker, group in data.groupby("ticker", sort=False):
        group = group.sort_values("timestamp").reset_index(drop=True)
        output = fn(group["open"].to_numpy(float), group["high"].to_numpy(float),
                    group["low"].to_numpy(float),  group["close"].to_numpy(float))
        mask = (output != 0) if sign is None else (output > 0 if sign > 0 else output < 0)
        for ts in pd.to_datetime(group.loc[mask,"timestamp"],
                                  errors="coerce", utc=True).dt.tz_localize(None).dropna():
            hits.add((str(ticker), pd.Timestamp(ts)))
    return hits


def run_talib_validation(csv_path: str):
    R.log(f"\n{SEP}")
    R.log("  Part 4: TA-Lib cross-validation")
    R.log(SEP)
    R.log(f"  Data: {csv_path}")
    R.log(f"  trend_window={_TREND_WINDOW['candlestick']}\n")

    try:
        import talib  # noqa
    except ImportError:
        R.log("  [SKIP] TA-Lib not installed. Please run: pip install TA-Lib"); return

    raw_data   = pd.read_csv(csv_path)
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

        overlap   = py_hits & tl_hits
        py_only   = py_hits - tl_hits
        tl_only   = tl_hits - py_hits
        py_count  = len(py_hits); tl_count = len(tl_hits); ov_count = len(overlap)
        precision = round(ov_count / py_count, 4) if py_count else None
        recall    = round(ov_count / tl_count, 4) if tl_count else None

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
        if py_only_ex: R.log(f"    python-only: {', '.join(py_only_ex)}")
        if tl_only_ex: R.log(f"    talib-only:  {', '.join(tl_only_ex)}")

        _csv_records.append({
            "section": "talib", "pattern": name, "group": grp,
            "python_hits": py_count, "talib_hits": tl_count, "overlap_hits": ov_count,
            "precision_vs_talib": precision, "recall_vs_talib": recall,
            "python_only_examples": "; ".join(py_only_ex),
            "talib_only_examples":  "; ".join(tl_only_ex),
            "param_threshold": thr,
            "param_trend_window": _TREND_WINDOW["candlestick"],
        })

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
    parser.add_argument("--ticker",    nargs="+", default=None)
    parser.add_argument("--unit-only", action="store_true")
    parser.add_argument("--no-talib",  action="store_true")
    parser.add_argument("--talib-csv", default=None)
    args = parser.parse_args()

    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    R.log(SEP)
    R.log("  Candlestick pattern family dedicated test report")
    R.log(f"  Generated at: {now}")
    R.log(f"  Patterns covered: Group A={sorted(_CANDLE_GROUP_A)}  "
          f"Group B={sorted(_CANDLE_GROUP_B)}  Group C={sorted(_CANDLE_GROUP_C)}")
    R.log(f"  Thresholds: Group A={SCORE_THRESHOLDS['candlestick_A']}  "
          f"Group B={SCORE_THRESHOLDS['candlestick_B']}  "
          f"Group C={SCORE_THRESHOLDS['candlestick_C']}")
    R.log(f"  trend_window={_TREND_WINDOW['candlestick']}  "
          f"Data source: DB market_data (last {MONTHS_BACK} months, {TIME_INTERVAL})")
    R.log(SEP)

    # Part 1: unit tests
    unit_ok = run_unit_tests()
    if args.unit_only:
        pd.DataFrame(_csv_records).to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
        R.save()
        print(f"CSV saved → {CSV_PATH}")
        sys.exit(0 if unit_ok else 1)

    # Parts 2 + 3: DB integration test
    R.log(f"\n{SEP}")
    R.log("  Part 2: DB integration test (candlestick family)")
    R.log(f"  Part 3: Threshold sensitivity (three groups side by side)")
    R.log(SEP)
    R.log("Connecting to DB ...")
    available = fetch_available_tickers()
    tickers   = args.ticker if args.ticker else [t for t in ALL_TICKERS if t in available]
    R.log(f"Test tickers ({len(tickers)}): {tickers}")

    summaries = []
    for ticker in tickers:
        df = fetch_from_db(ticker)
        if df.empty:
            R.log(f"\n[SKIP] {ticker}: no data in DB"); continue
        summary = run_integration_test(ticker, df)
        run_threshold_sensitivity(ticker, df)
        summaries.append(summary)

    if summaries:
        print_summary(summaries)

    # Part 4: TA-Lib cross-validation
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
