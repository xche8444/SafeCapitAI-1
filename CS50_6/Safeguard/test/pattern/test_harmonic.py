"""
test/pattern/test_harmonic.py — Harmonic pattern family integration test
================================================================
Sources integrated:
  - test_synthetic.py  (synthetic data unit tests, Fibonacci ratio precision ±1.2%,
                         including False Positive tests, fully preserved original logic)

Patterns covered (6): Gartley, Bat, Butterfly, Crab, Cypher, Shark

Testing method:
  1. Construct synthetic OHLC sequences with exact Fibonacci ratios, embedding X-A-B-C-D points
  2. Call detect() and verify: whether detected, ratio precision ±1.2%, whether direction is correct
  3. Construct sequences that intentionally violate constraints and verify no false positives

Output:
    Terminal colored results + test/pattern/test_harmonic_results.csv

Usage (from the CS50_6/ directory):
    python Safeguard/test/pattern/test_harmonic.py
    python Safeguard/test/pattern/test_harmonic.py --pattern gartley
================================================================
"""
import sys
import os
import argparse
import warnings
from dataclasses import dataclass
from typing import List, Tuple
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# Locate the Safeguard root from the Safeguard/test/pattern/ directory
SAFEGUARD = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEST_DIR  = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SAFEGUARD)

from patterns.harmonic import gartley, bat, butterfly, crab, cypher, shark

GREEN  = "\033[92m"
RED    = "\033[91m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"

RATIO_TOL = 0.012   # Fibonacci ratio precision tolerance ±1.2%
CSV_PATH  = os.path.join(TEST_DIR, "test_harmonic_results.csv")


# ════════════════════════════════════════════════════════════════
#  Synthetic OHLC construction utilities (fully preserved from test_synthetic.py original)
# ════════════════════════════════════════════════════════════════

def _spike_rows(price: float, is_high: bool, neighbor: float, pad: int = 3) -> List[dict]:
    gap = max(abs(price - neighbor) * 0.25, abs(price) * 0.005)
    rows = []

    def transition():
        p = (neighbor + price) / 2; s = gap * 0.15
        return {"open": p, "high": p + s, "low": p - s, "close": p}

    for _ in range(pad): rows.append(transition())

    if is_high:
        low_val = max(price - gap * 2, neighbor - gap * 0.5)
        rows.append({"open": price - gap*0.3, "high": price, "low": low_val, "close": price - gap*0.1})
    else:
        high_val = min(price + gap * 2, neighbor + gap * 0.5)
        rows.append({"open": price + gap*0.3, "high": high_val, "low": price, "close": price + gap*0.1})

    for _ in range(pad): rows.append(transition())
    return rows


def build_ohlc(pivot_prices: List[Tuple[float, bool]], ticker: str = "TEST") -> pd.DataFrame:
    rows = []; n = len(pivot_prices)
    for i, (price, is_high) in enumerate(pivot_prices):
        neighbors = []
        if i > 0:   neighbors.append(pivot_prices[i-1][0])
        if i < n-1: neighbors.append(pivot_prices[i+1][0])
        neighbor = float(np.mean(neighbors)) if neighbors else price * 0.97
        rows.extend(_spike_rows(price, is_high, neighbor))
    df = pd.DataFrame(rows)
    df["time"]   = pd.date_range("2024-01-01", periods=len(df), freq="1h")
    df["ticker"] = ticker; df["volume"] = 1000.0
    return df.reset_index(drop=True)


# ════════════════════════════════════════════════════════════════
#  Config (relaxed window to ensure synthetic sequences are detected)
# ════════════════════════════════════════════════════════════════

def _cfg_gartley():
    c = gartley.GartleyConfig()
    c.pivot_left = c.pivot_right = 1; c.min_swing_pct = 0.0
    c.ab_xa_tol = 0.06; c.ad_xa_tol = 0.06; return c

def _cfg_bat():
    c = bat.BatConfig()
    c.pivot_left = c.pivot_right = 1; c.min_swing_pct = 0.0
    c.ad_xa_tol = 0.06; return c

def _cfg_butterfly():
    c = butterfly.ButterflyConfig()
    c.pivot_left = c.pivot_right = 1; c.min_swing_pct = 0.0
    c.ab_xa_tol = 0.09; return c

def _cfg_crab():
    c = crab.CrabConfig()
    c.pivot_left = c.pivot_right = 1; c.min_swing_pct = 0.0
    c.xd_xa_tol = 0.11; return c

def _cfg_cypher():
    c = cypher.CypherConfig()
    c.pivot_left = c.pivot_right = 1; c.min_swing_pct = 0.0
    c.cd_xc_tol = 0.06; return c

def _cfg_shark():
    c = shark.SharkConfig()
    c.pivot_left = c.pivot_right = 1; c.min_swing_pct = 0.0
    c.oc_ox_tol = 0.07; c.reversal_lookahead = 30; c.reversal_buffer = 0.0001; return c


# ════════════════════════════════════════════════════════════════
#  Test cases (fully preserved from test_synthetic.py original)
# ════════════════════════════════════════════════════════════════

@dataclass
class TestCase:
    name: str
    direction: str
    pivot_prices: List[Tuple[float, bool]]
    expected_ratios: dict
    should_detect: bool = True


# ── Gartley (ab/xa=0.618, bc/ab=0.440, cd/bc=1.618 → ad/xa=0.786) ──────────
def _gartley_bullish():
    X=100.0; XA=60.0; A=X+XA
    ab_xa=0.618; bc_ab=0.440; cd_bc=1.618
    B=A-ab_xa*XA; AB=A-B; C=B+bc_ab*AB; BC=C-B; D=C-cd_bc*BC; AD=A-D
    return TestCase("Gartley Bullish","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)],
        {"ab_xa": AB/XA, "ad_xa": AD/XA})

def _gartley_bearish():
    X=200.0; XA=60.0; A=X-XA
    ab_xa=0.618; bc_ab=0.440; cd_bc=1.618
    B=A+ab_xa*XA; AB=B-A; C=B-bc_ab*AB; BC=B-C; D=C+cd_bc*BC; AD=D-A
    return TestCase("Gartley Bearish","bearish",
        [(X,True),(A,False),(B,True),(C,False),(D,True)],
        {"ab_xa": AB/XA, "ad_xa": AD/XA})


# ── Bat (ab/xa=0.45, bc/ab=0.599, cd/bc=2.618 → ad/xa=0.886) ────────────────
def _bat_bullish():
    X=100.0; XA=60.0; A=X+XA
    ab_xa=0.45; bc_ab=0.599; cd_bc=2.618
    B=A-ab_xa*XA; AB=A-B; C=B+bc_ab*AB; BC=C-B; D=C-cd_bc*BC; AD=A-D
    return TestCase("Bat Bullish","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)],
        {"ab_xa": AB/XA, "ad_xa": AD/XA})

def _bat_bearish():
    X=200.0; XA=60.0; A=X-XA
    ab_xa=0.45; bc_ab=0.599; cd_bc=2.618
    B=A+ab_xa*XA; AB=B-A; C=B-bc_ab*AB; BC=B-C; D=C+cd_bc*BC; AD=D-A
    return TestCase("Bat Bearish","bearish",
        [(X,True),(A,False),(B,True),(C,False),(D,True)],
        {"ab_xa": AB/XA, "ad_xa": AD/XA})


# ── Butterfly (ab/xa=0.786, bc/ab=0.618, cd/bc=4.0 → xd/xa=1.243) ──────────
def _butterfly_bullish():
    X=100.0; XA=65.0; A=X+XA
    ab_xa=0.786; bc_ab=0.618; cd_bc=4.0
    B=A-ab_xa*XA; AB=A-B; C=B+bc_ab*AB; BC=C-B; D=C-cd_bc*BC; XD=X-D
    return TestCase("Butterfly Bullish","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)],
        {"ab_xa": AB/XA, "xd_xa": XD/XA})

def _butterfly_bearish():
    X=200.0; XA=65.0; A=X-XA
    ab_xa=0.786; bc_ab=0.618; cd_bc=4.0
    B=A+ab_xa*XA; AB=B-A; C=B-bc_ab*AB; BC=B-C; D=C+cd_bc*BC; XD=D-X
    return TestCase("Butterfly Bearish","bearish",
        [(X,True),(A,False),(B,True),(C,False),(D,True)],
        {"ab_xa": AB/XA, "xd_xa": XD/XA})


# ── Crab (ab/xa=0.50, bc/ab=0.582, cd/bc=8.4 → xd/xa=1.653) ────────────────
def _crab_bullish():
    X=100.0; XA=60.0; A=X+XA
    ab_xa=0.50; bc_ab=0.582; cd_bc=8.4
    B=A-ab_xa*XA; AB=A-B; C=B+bc_ab*AB; BC=C-B; D=C-cd_bc*BC; XD=X-D
    return TestCase("Crab Bullish","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)],
        {"ab_xa": AB/XA, "xd_xa": XD/XA})

def _crab_bearish():
    X=200.0; XA=60.0; A=X-XA
    ab_xa=0.50; bc_ab=0.582; cd_bc=8.4
    B=A+ab_xa*XA; AB=B-A; C=B-bc_ab*AB; BC=B-C; D=C+cd_bc*BC; XD=D-X
    return TestCase("Crab Bearish","bearish",
        [(X,True),(A,False),(B,True),(C,False),(D,True)],
        {"ab_xa": AB/XA, "xd_xa": XD/XA})


# ── Cypher (ab/xa=0.50, xc/xa=1.35, cd/xc=0.786) ────────────────────────────
def _cypher_bullish():
    X=100.0; XA=60.0; A=X+XA
    ab_xa=0.50; xc_xa=1.35; cd_xc=0.786
    B=A-ab_xa*XA; AB=A-B; C=X+xc_xa*XA; XC=C-X; D=C-cd_xc*XC; CD=C-D
    return TestCase("Cypher Bullish","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)],
        {"ab_xa": AB/XA, "xc_xa": XC/XA, "cd_xc": CD/XC})

def _cypher_bearish():
    X=200.0; XA=60.0; A=X-XA
    ab_xa=0.50; xc_xa=1.35; cd_xc=0.786
    B=A+ab_xa*XA; AB=B-A; C=X-xc_xa*XA; XC=X-C; D=C+cd_xc*XC; CD=D-C
    return TestCase("Cypher Bearish","bearish",
        [(X,True),(A,False),(B,True),(C,False),(D,True)],
        {"ab_xa": AB/XA, "xc_xa": XC/XA, "cd_xc": CD/XC})


# ── Shark (with reversal confirmation bar) ───────────────────────────────────────────────
def _build_shark_ohlc(pivot_prices, reversal_direction: str) -> pd.DataFrame:
    df = build_ohlc(pivot_prices)
    c_price = pivot_prices[-1][0]; extra_rows = []
    for k in range(15):
        if reversal_direction == "up":
            p = c_price * (1.005 + k * 0.003)
        else:
            p = c_price * (0.995 - k * 0.003)
        extra_rows.append({"open": p*0.999, "high": p*1.002, "low": p*0.997, "close": p})
    extra = pd.DataFrame(extra_rows)
    last_time = df["time"].iloc[-1]
    extra["time"]   = pd.date_range(last_time + pd.Timedelta("1h"), periods=len(extra), freq="1h")
    extra["ticker"] = "TEST"; extra["volume"] = 1000.0
    return pd.concat([df, extra], ignore_index=True)

def _shark_bullish():
    O=200.0; X=130.0; OX=O-X; XA=OX*0.50; A=X+XA
    XB=1.30*XA; B=X-XB; C=O-OX*0.886; OC=O-C
    pivots = [(O,True),(X,False),(A,True),(B,False),(C,True)]
    tc = TestCase("Shark Bullish","bullish", pivots, {"xb_xa": XB/XA, "oc_ox": OC/OX})
    tc._rev = "up"; return tc

def _shark_bearish():
    O=100.0; X=170.0; OX=X-O; XA=OX*0.50; A=X-XA
    XB=1.30*XA; B=X+XB; C=O+OX*0.886; OC=C-O
    pivots = [(O,False),(X,True),(A,False),(B,True),(C,False)]
    tc = TestCase("Shark Bearish","bearish", pivots, {"xb_xa": XB/XA, "oc_ox": OC/OX})
    tc._rev = "down"; return tc


# ── False Positive tests (fully preserved from original) ────────────────────────────────────────
def _fp_gartley():
    """AB/XA=0.80, exceeds Gartley upper limit of 0.678"""
    X=100.0; XA=60.0; A=X+XA
    B=A-0.80*XA; AB=A-B; C=B+0.618*AB; BC=C-B; D=C-1.272*BC
    return TestCase("FP Gartley - AB out of range","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)], {}, should_detect=False)

def _fp_bat():
    """Uses Gartley ratio → ad/xa≈0.786, does not satisfy Bat's requirement of 0.886±0.05"""
    X=100.0; XA=60.0; A=X+XA
    B=A-0.618*XA; AB=A-B; C=B+0.440*AB; BC=C-B; D=C-1.618*BC
    return TestCase("FP Bat - AD does not satisfy 0.886","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)], {}, should_detect=False)

def _fp_butterfly():
    """cd/bc=2.0, D not low enough, XD/XA<1.2, should not be recognized as Butterfly"""
    X=100.0; XA=65.0; A=X+XA
    B=A-0.786*XA; AB=A-B; C=B+0.618*AB; BC=C-B; D=C-2.0*BC
    return TestCase("FP Butterfly - D does not break X","bullish",
        [(X,False),(A,True),(B,False),(C,True),(D,False)], {}, should_detect=False)


# ════════════════════════════════════════════════════════════════
#  Run a single test (fully preserved from test_synthetic.py original)
# ════════════════════════════════════════════════════════════════

def run_test(tc: TestCase, detect_fn, cfg) -> dict:
    record = {
        "test_name":      tc.name,
        "test_type":      "False Positive Test" if not tc.should_detect else "Recall Test",
        "direction":      tc.direction,
        "result":         "",
        "failure_reason": "",
        "confidence":     None,
    }
    all_ratio_keys = ["ab_xa","ad_xa","xd_xa","xb_xa","oc_ox","xc_xa","cd_xc"]
    for k in all_ratio_keys:
        record[f"{k}_expected"] = tc.expected_ratios.get(k)
        record[f"{k}_actual"]   = None
        record[f"{k}_deviation"]= None
    # Parameter recording
    record["param_ratio_tol"] = RATIO_TOL
    for attr in ("ab_xa_tol","ad_xa_tol","xd_xa_tol","oc_ox_tol","cd_xc_tol","ab_xa_hi","ad_xa_target"):
        if hasattr(cfg, attr):
            record[f"param_{attr}"] = getattr(cfg, attr)

    try:
        # Shark uses a dedicated OHLC construction function
        if hasattr(tc, "_rev"):
            df = _build_shark_ohlc(tc.pivot_prices, tc._rev)
        else:
            df = build_ohlc(tc.pivot_prices)

        result = detect_fn(df, cfg)
        detected     = not result.empty
        direction_ok = detected and (result.iloc[0]["direction"] == tc.direction)

        if not tc.should_detect:
            if detected:
                record["result"] = "FAIL"
                record["failure_reason"] = f"False positive: detected {len(result)} result(s)"
            else:
                record["result"] = "PASS"
                record["failure_reason"] = "Correct: not detected (as expected)"
            return record

        if not detected:
            record["result"] = "FAIL"
            record["failure_reason"] = "Missed detection"
            return record

        if not direction_ok:
            record["result"] = "FAIL"
            record["failure_reason"] = f"Wrong direction: expected {tc.direction}, got {result.iloc[0]['direction']}"
            return record

        row = result.iloc[0]
        record["confidence"] = round(float(row.get("confidence", 0)), 4)

        errors = []
        for rname, expected in tc.expected_ratios.items():
            if rname not in row:
                errors.append(f"{rname} field missing"); continue
            actual    = float(row[rname])
            deviation = round(abs(actual - expected), 6)
            record[f"{rname}_actual"]    = round(actual, 6)
            record[f"{rname}_deviation"] = deviation
            if deviation > RATIO_TOL:
                errors.append(f"{rname}: exp={expected:.4f} act={actual:.4f} dev={deviation:.4f}")

        if errors:
            record["result"] = "FAIL"
            record["failure_reason"] = "Ratio precision exceeded: " + " | ".join(errors)
        else:
            record["result"] = "PASS"

    except Exception as e:
        record["result"] = "FAIL"
        record["failure_reason"] = f"Exception: {e}"

    return record


# ════════════════════════════════════════════════════════════════
#  main (fully preserved from test_synthetic.py original output format)
# ════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pattern", default=None,
                        choices=["gartley","bat","butterfly","crab","cypher","shark"],
                        help="Only test this specific pattern")
    args = parser.parse_args()

    # Full test suite (identical to test_synthetic.py)
    full_suite = [
        (_gartley_bullish(),   gartley.detect,   _cfg_gartley()),
        (_gartley_bearish(),   gartley.detect,   _cfg_gartley()),
        (_bat_bullish(),       bat.detect,       _cfg_bat()),
        (_bat_bearish(),       bat.detect,       _cfg_bat()),
        (_butterfly_bullish(), butterfly.detect, _cfg_butterfly()),
        (_butterfly_bearish(), butterfly.detect, _cfg_butterfly()),
        (_crab_bullish(),      crab.detect,      _cfg_crab()),
        (_crab_bearish(),      crab.detect,      _cfg_crab()),
        (_cypher_bullish(),    cypher.detect,    _cfg_cypher()),
        (_cypher_bearish(),    cypher.detect,    _cfg_cypher()),
        (_shark_bullish(),     shark.detect,     _cfg_shark()),
        (_shark_bearish(),     shark.detect,     _cfg_shark()),
        (_fp_gartley(),        gartley.detect,   _cfg_gartley()),
        (_fp_bat(),            bat.detect,       _cfg_bat()),
        (_fp_butterfly(),      butterfly.detect, _cfg_butterfly()),
    ]

    # Filter by --pattern
    if args.pattern:
        suite = [(tc, fn, cfg) for tc, fn, cfg in full_suite
                 if args.pattern.lower() in tc.name.lower()]
    else:
        suite = full_suite

    records = []; passed = failed = 0

    print(f"\n{BOLD}{'='*64}{RESET}")
    print(f"{BOLD}  Harmonic Pattern Detector — Synthetic Data Unit Tests{RESET}")
    print(f"{BOLD}  Fibonacci ratio precision tolerance: ±{RATIO_TOL*100:.1f}%{RESET}")
    print(f"{BOLD}{'='*64}{RESET}\n")

    for tc, detect_fn, cfg in suite:
        rec    = run_test(tc, detect_fn, cfg)
        ok     = rec["result"] == "PASS"
        status = f"{GREEN}PASS{RESET}" if ok else f"{RED}FAIL{RESET}"
        tag    = f"  {CYAN}[False Positive]{RESET}" if not tc.should_detect else ""

        # Detail line
        if ok and tc.should_detect:
            detail = (f"confidence={rec['confidence']}  " +
                      "  ".join(f"{k}={rec[f'{k}_actual']:.4f}"
                                for k in tc.expected_ratios
                                if rec.get(f"{k}_actual") is not None))
        else:
            detail = rec["failure_reason"]

        print(f"  {status}  {tc.name}{tag}")
        print(f"         {detail}\n")

        records.append(rec)
        if ok: passed += 1
        else:  failed += 1

    # CSV output
    df_out = pd.DataFrame(records)
    df_out.insert(0, "id", range(1, len(df_out)+1))
    df_out.to_csv(CSV_PATH, index=False, encoding="utf-8-sig")
    print(f"  CSV saved → {CSV_PATH}\n")

    # Terminal summary (fully preserved original progress bar format)
    total = passed + failed
    print(f"{BOLD}{'─'*64}{RESET}")
    bar   = f"{GREEN}{'█'*passed}{RED}{'░'*failed}{RESET}"
    color = GREEN if failed == 0 else (YELLOW if failed <= 2 else RED)
    print(f"  Result  {bar}  {color}{passed}/{total} passed{RESET}")

    if failed == 0:
        verdict = f"{GREEN}{BOLD}All tests passed — Fibonacci ratio precision verified{RESET}"
    else:
        verdict = f"{RED}{BOLD}{failed} test(s) failed — check details above{RESET}"
    print(f"\n  {verdict}\n")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
