"""
check_fundamentals_cache.py

Run from Safeguard/ directory:
    python check_fundamentals_cache.py

Checks three things for every ticker in detected_patterns:
  1. Does it have a row in fundamentals_metrics?
  2. Are the key financial ratio columns non-null?
  3. Does it have a qualitative_risk_score in report_summaries?
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from db.connection import get_connection

conn = get_connection()
cur  = conn.cursor()

# ── 1. All distinct tickers in detected_patterns ──────────────────────────────
cur.execute("""
    SELECT DISTINCT ticker
    FROM detected_patterns
    ORDER BY ticker
""")
all_tickers = [r[0] for r in cur.fetchall()]
print(f"\nTotal tickers in detected_patterns: {len(all_tickers)}")

# ── 2. Which tickers have a row in fundamentals_metrics ───────────────────────
cur.execute("""
    SELECT symbol,
           pe_ratio, roe, profit_margin, current_ratio,
           debt_to_equity, revenue_growth, analyst_target_price,
           updated_at
    FROM fundamentals_metrics
""")
fm_rows = cur.fetchall()
fm_map  = {r[0]: r for r in fm_rows}

# ── 3. Which tickers have a qualitative_risk_score ───────────────────────────
cur.execute("""
    SELECT cr.symbol, rs.qualitative_risk_score, rs.updated_at
    FROM report_summaries rs
    JOIN company_reports cr ON rs.report_id = cr.id
    WHERE rs.qualitative_risk_score IS NOT NULL
""")
rs_rows = cur.fetchall()
rs_map  = {r[0]: r for r in rs_rows}

cur.close()
conn.close()

# ── Report ────────────────────────────────────────────────────────────────────
RATIO_COLS = ["pe_ratio", "roe", "profit_margin", "current_ratio",
              "debt_to_equity", "revenue_growth", "analyst_target_price"]

no_fm       = []   # no row at all in fundamentals_metrics
partial_fm  = []   # has row but some ratio cols are NULL
full_fm     = []   # has row with all ratio cols non-null
no_risk     = []   # no qualitative_risk_score
has_risk    = []

for ticker in all_tickers:
    # fundamentals_metrics check
    if ticker not in fm_map:
        no_fm.append(ticker)
    else:
        row = fm_map[ticker]
        # row: (symbol, pe, roe, pm, cr, de, rg, atp, updated_at) → indices 1-7
        nulls = [RATIO_COLS[i] for i, v in enumerate(row[1:8]) if v is None]
        if nulls:
            partial_fm.append((ticker, nulls))
        else:
            full_fm.append(ticker)

    # report_summaries check
    if ticker in rs_map:
        has_risk.append(ticker)
    else:
        no_risk.append(ticker)

# ── Print results ─────────────────────────────────────────────────────────────
print("\n" + "=" * 60)
print("FUNDAMENTALS_METRICS coverage")
print("=" * 60)
print(f"  Full coverage (all 7 ratios non-null) : {len(full_fm)}")
print(f"  Partial (some ratios NULL)            : {len(partial_fm)}")
print(f"  Missing entirely                      : {len(no_fm)}")

if partial_fm:
    print("\n  --- Partial detail ---")
    for ticker, nulls in partial_fm:
        print(f"    {ticker:10s}  missing: {nulls}")

if no_fm:
    print("\n  --- Missing entirely ---")
    print("   ", ", ".join(no_fm))

print("\n" + "=" * 60)
print("QUALITATIVE_RISK_SCORE coverage")
print("=" * 60)
print(f"  Has risk score  : {len(has_risk)}")
print(f"  Missing         : {len(no_risk)}")

if no_risk:
    print("\n  --- No risk score ---")
    print("   ", ", ".join(no_risk))

print("\n" + "=" * 60)
print("ENSEMBLE MODEL IMPACT SUMMARY")
print("=" * 60)
n = len(all_tickers)
print(f"  Tickers in training set            : {n}")
print(f"  Will use default ratio features    : {len(no_fm)} tickers "
      f"({100*len(no_fm)/n:.0f}%)")
print(f"  Will use default risk score        : {len(no_risk)} tickers "
      f"({100*len(no_risk)/n:.0f}%)")
print(f"  Fully enriched (all 8 new features): {len(full_fm) if full_fm else 0} tickers")
print()
