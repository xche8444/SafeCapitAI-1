"""
generate_report.py

Run from Safeguard/ directory:
    python generate_report.py

Reads models/ensemble/{1h,1d,1wk}/performance.json and generates
a client-facing HTML report: reports/ensemble_test_report.html
"""
import json
import math
from datetime import datetime
from pathlib import Path

ROOT       = Path(__file__).parent
MODELS_DIR = ROOT / "models" / "ensemble"
OUT_DIR    = ROOT / "reports"
OUT_FILE   = OUT_DIR / "ensemble_test_report.html"

INTERVALS = [
    ("1h",  "Short-term (1H)",  "5-bar forward return, ±0.5% neutral zone"),
    ("1d",  "Mid-term  (1D)",   "5-bar forward return, ±1.5% neutral zone"),
    ("1wk", "Long-term (1W)",   "3-bar forward return, ±4.0% neutral zone"),
]

IC_THRESHOLD   = 0.05
ICIR_THRESHOLD = 0.5


# ── helpers ───────────────────────────────────────────────────────────────────

def load(interval: str) -> dict | None:
    p = MODELS_DIR / interval / "performance.json"
    if not p.exists():
        return None
    with open(p) as f:
        return json.load(f)


def fmt_pct(v, decimals=2):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v * 100:.{decimals}f}%"


def fmt_f(v, decimals=3):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    return f"{v:.{decimals}f}"


def ic_badge(ic, sig):
    if ic is None:
        return '<span class="badge neutral">n/a</span>'
    if sig:
        return f'<span class="badge positive">IC={ic:.3f} ✓</span>'
    if abs(ic) >= 0.03:
        return f'<span class="badge marginal">IC={ic:.3f} ~</span>'
    return f'<span class="badge negative">IC={ic:.3f}</span>'


def signal_bar(value, max_value=0.5):
    """Horizontal bar as % of max_value, clamped to [0,100]."""
    if value is None:
        return ""
    pct = min(100, max(0, abs(value) / max_value * 100))
    color = "#4ade80" if value >= 0 else "#f87171"
    return (
        f'<div class="bar-wrap">'
        f'<div class="bar" style="width:{pct:.1f}%;background:{color}"></div>'
        f'<span class="bar-label">{value:.4f}</span>'
        f'</div>'
    )


# ── HTML template ─────────────────────────────────────────────────────────────

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: 'Segoe UI', Arial, sans-serif; background: #0f1117;
       color: #e2e8f0; padding: 32px; }
h1 { font-size: 1.8rem; color: #f8fafc; margin-bottom: 4px; }
.subtitle { color: #94a3b8; font-size: 0.9rem; margin-bottom: 32px; }
h2 { font-size: 1.15rem; color: #cbd5e1; margin: 28px 0 12px; border-bottom: 1px solid #1e293b; padding-bottom: 6px; }
h3 { font-size: 1rem; color: #94a3b8; margin-bottom: 12px; }

.grid3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; margin-bottom: 32px; }
.card  { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 20px; }
.card-title { font-size: 0.75rem; text-transform: uppercase; letter-spacing: .06em;
              color: #64748b; margin-bottom: 6px; }
.card-label { font-size: 0.78rem; color: #64748b; margin-top: 10px; }
.card-interval { font-size: 0.8rem; color: #38bdf8; margin-bottom: 14px; font-weight: 600; }
.big  { font-size: 2rem; font-weight: 700; color: #f8fafc; line-height: 1; }
.good { color: #4ade80; }
.warn { color: #facc15; }
.dim  { color: #94a3b8; font-size: 0.85rem; }

table { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
th { text-align: left; padding: 8px 12px; background: #1e293b;
     color: #94a3b8; font-weight: 600; border-bottom: 1px solid #334155; }
td { padding: 8px 12px; border-bottom: 1px solid #1e293b; }
tr:last-child td { border-bottom: none; }
tr:hover td { background: #1e293b55; }

.badge { display: inline-block; padding: 2px 8px; border-radius: 9999px;
         font-size: 0.75rem; font-weight: 600; }
.badge.positive { background: #14532d; color: #4ade80; }
.badge.marginal { background: #713f12; color: #fde68a; }
.badge.negative { background: #450a0a; color: #f87171; }
.badge.neutral  { background: #1e293b; color: #64748b; }

.bar-wrap  { display: flex; align-items: center; gap: 8px; }
.bar       { height: 8px; border-radius: 4px; min-width: 2px; transition: width .3s; }
.bar-label { font-size: 0.8rem; color: #cbd5e1; white-space: nowrap; }

.metrics-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 16px; }
.metric-box   { background: #0f172a; border-radius: 8px; padding: 12px 16px; }
.metric-val   { font-size: 1.4rem; font-weight: 700; }
.metric-label { font-size: 0.72rem; color: #64748b; margin-top: 2px; }

.note { background: #1e293b; border-left: 3px solid #334155;
        padding: 10px 14px; border-radius: 4px; font-size: 0.78rem;
        color: #94a3b8; margin-top: 20px; line-height: 1.6; }
footer { margin-top: 40px; text-align: center; font-size: 0.75rem; color: #334155; }
"""


def interval_section(iv: str, label: str, desc: str, d: dict) -> str:
    n_flat = d["n_trades"] and (d["n_test_samples"] - d["n_trades"])
    outperform = None
    if d.get("avg_return_trade") and d.get("bh_avg_return") and d["bh_avg_return"] > 0:
        outperform = d["avg_return_trade"] / d["bh_avg_return"]

    factor_ic   = d.get("factor_ic", {})
    factor_icir = d.get("factor_icir", {})
    factor_sig  = d.get("factor_significant", {})

    rows = ""
    for factor in ["ensemble", "context", "fundamentals", "news", "social", "sentiment"]:
        ic   = factor_ic.get(factor)
        icir = factor_icir.get(factor)
        sig  = factor_sig.get(factor, False)
        rows += f"""
        <tr>
          <td><b>{factor.capitalize()}</b></td>
          <td>{signal_bar(ic)}</td>
          <td>{fmt_f(icir)}</td>
          <td>{ic_badge(ic, sig)}</td>
        </tr>"""

    f1_color   = "good" if d["holdout_f1"] >= 0.5 else "warn"
    wr_color   = "good" if (d["win_rate"] or 0) >= 0.55 else "warn"
    sh_color   = "good" if (d["sharpe"] or 0) >= 2.0 else "warn"

    out_str = f"{outperform:.1f}×" if outperform else "—"

    return f"""
    <div class="card">
      <div class="card-interval">{label}</div>
      <div class="dim" style="margin-bottom:14px">{desc}</div>

      <h3>Classification (Hold-out Test)</h3>
      <div class="metrics-grid">
        <div class="metric-box">
          <div class="metric-val {f1_color}">{fmt_f(d['holdout_f1'])}</div>
          <div class="metric-label">Macro F1</div>
        </div>
        <div class="metric-box">
          <div class="metric-val">{d['n_test_samples']:,}</div>
          <div class="metric-label">Test Samples</div>
        </div>
        <div class="metric-box">
          <div class="metric-val">{d['n_trades']:,}</div>
          <div class="metric-label">Active Trades</div>
        </div>
        <div class="metric-box">
          <div class="metric-val">{n_flat:,}</div>
          <div class="metric-label">Flat (Neutral)</div>
        </div>
      </div>

      <h3>Strategy Backtest (Test Set)</h3>
      <div class="metrics-grid">
        <div class="metric-box">
          <div class="metric-val {wr_color}">{fmt_pct(d['win_rate'], 1)}</div>
          <div class="metric-label">Win Rate</div>
        </div>
        <div class="metric-box">
          <div class="metric-val {sh_color}">{fmt_f(d['sharpe'], 2)}</div>
          <div class="metric-label">Sharpe (annualised)</div>
        </div>
        <div class="metric-box">
          <div class="metric-val good">{fmt_pct(d['avg_return_trade'], 3)}</div>
          <div class="metric-label">Avg Return / Trade</div>
        </div>
        <div class="metric-box">
          <div class="metric-val">{out_str}</div>
          <div class="metric-label">vs B&H Benchmark</div>
        </div>
      </div>
      <div class="dim">Long {d['n_long']:,} / Short {d['n_short']:,} &nbsp;|&nbsp;
           B&H avg return {fmt_pct(d['bh_avg_return'], 3)}</div>

      <h3 style="margin-top:18px">Factor Predictive Power (IC)</h3>
      <table>
        <tr><th>Factor</th><th>IC (Spearman)</th><th>ICIR</th><th>Significance</th></tr>
        {rows}
      </table>
    </div>"""


def build_html(data: dict) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    cards = ""
    summary_rows = ""

    for iv, label, desc in INTERVALS:
        d = data.get(iv)
        if d is None:
            cards += f'<div class="card"><div class="card-interval">{label}</div><p class="dim">Not trained yet.</p></div>'
            continue
        cards += interval_section(iv, label, desc, d)

        ens_ic  = (d.get("factor_ic") or {}).get("ensemble")
        ens_sig = (d.get("factor_significant") or {}).get("ensemble", False)
        summary_rows += f"""
        <tr>
          <td><b>{label}</b></td>
          <td>{d['n_test_samples']:,}</td>
          <td class="{'good' if d['holdout_f1']>=0.5 else 'warn'}">{fmt_f(d['holdout_f1'])}</td>
          <td class="{'good' if (d['win_rate'] or 0)>=0.55 else 'warn'}">{fmt_pct(d['win_rate'],1)}</td>
          <td class="{'good' if (d['sharpe'] or 0)>=2 else 'warn'}">{fmt_f(d['sharpe'],2)}</td>
          <td>{fmt_pct(d['avg_return_trade'],3)}</td>
          <td>{ic_badge(ens_ic, ens_sig)}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Safeguard AI — Ensemble Model Test Report</title>
  <style>{CSS}</style>
</head>
<body>

<h1>Safeguard AI &mdash; Ensemble Model Test Report</h1>
<p class="subtitle">Generated: {now} &nbsp;|&nbsp; Hold-out test: last 20% of samples by time &nbsp;|&nbsp;
   Classifier: LightGBM meta-learner (3-class: Positive / Neutral / Negative)</p>

<h2>Summary</h2>
<table>
  <tr>
    <th>Horizon</th>
    <th>Test Samples</th>
    <th>Macro F1</th>
    <th>Win Rate</th>
    <th>Sharpe</th>
    <th>Avg Return/Trade</th>
    <th>Ensemble IC</th>
  </tr>
  {summary_rows}
</table>

<h2>Detailed Results by Horizon</h2>
<div class="grid3">
  {cards}
</div>

<div class="note">
  <b>Methodology notes</b><br>
  &bull; <b>Train / Test split</b>: global chronological 80 / 20 split across all tickers — no future data leaks into training.<br>
  &bull; <b>FundamentalsModel</b>: trained with 5-fold TimeSeriesSplit OOF to generate unbiased meta-features.<br>
  &bull; <b>Backtest</b>: cross-sectional signal &mdash; arithmetic P&amp;L ($1 per trade), not compounded. Positive prediction → long, Negative → short, Neutral → flat.<br>
  &bull; <b>IC (Information Coefficient)</b>: Spearman rank correlation between factor score and actual forward return. IC &gt; 0.05 + p &lt; 0.05 = significant.<br>
  &bull; <b>Sharpe</b>: annualised, computed on active-trade returns only (flat periods excluded).<br>
  &bull; <b>Benchmark</b>: average long return across all test samples (Buy &amp; Hold).
</div>

<footer>Safeguard AI &mdash; Ensemble Model &mdash; {now}</footer>
</body>
</html>"""


# ── main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    data = {}
    for iv, _, _ in INTERVALS:
        d = load(iv)
        if d:
            data[iv] = d
            print(f"  [{iv}] loaded — F1={d['holdout_f1']:.3f}  Sharpe={d['sharpe']:.2f}  WinRate={d['win_rate']*100:.1f}%")
        else:
            print(f"  [{iv}] NOT FOUND — skipping")

    if not data:
        print("No performance.json found. Run training first.")
        raise SystemExit(1)

    html = build_html(data)
    OUT_FILE.write_text(html, encoding="utf-8")
    print(f"\nReport saved: {OUT_FILE}")
    print("Open in any browser to view.")
