#!/usr/bin/env python3
"""
Probe with yfinance"whether Yahoo annual statements include a given calendar year for symbols in a country list".

Consistent with statementFetcher: compare using `.year` from get_* yearly column timestamps
(same basis as `_df_to_long` where fiscal_year equals report_date year).

Full run is roughly"number of companies"HTTP calls(by default only balance_sheet is queried (1 request/company); add --all-statements
to query all three statements (slower)).

Usage (from repo root with .venv activated)::

    source .venv/bin/activate
    python dataCollection/scripts/probe_fiscal_year_yahoo.py --country "United States" --fiscal-year 2020 --limit 200

    # Full US run (may take hours + rate-limit risk; add sleep and run overnight)
    python dataCollection/scripts/probe_fiscal_year_yahoo.py --country "United States" --fiscal-year 2020 --sleep 0.2 \\
        --output /tmp/us_2020_probe.csv
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

# Repo root: .../dataCollection/scripts/ -> two levels up
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
BACKEND = REPO_ROOT / "backend"
if BACKEND.is_dir() and str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import yfinance as yf
import pandas as pd

from comp5703_dataCollection.services.dataSourceConnector import DataSourceConnector


def _years_from_bs_dict(d: Any) -> Set[int]:
    if not d or not isinstance(d, dict):
        return set()
    out: Set[int] = set()
    for k in d.keys():
        try:
            dt = pd.to_datetime(k, errors="coerce")
            if pd.isna(dt):
                continue
            out.add(int(dt.year))
        except Exception:
            continue
    return out


def _years_from_yearly_df(df: Any) -> Set[int]:
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return set()
    years: Set[int] = set()
    for c in df.columns:
        try:
            dt = pd.to_datetime(c, errors="coerce")
            if pd.isna(dt):
                continue
            years.add(int(dt.year))
        except Exception:
            continue
    return years


def _fetch_years_for_ticker(
    t: yf.Ticker, all_statements: bool
) -> Tuple[Set[int], List[str]]:
    """
    Returns (merged year set, per-step error messages).
    """
    errors: List[str] = []
    years: Set[int] = set()

    def one(kind: str) -> Set[int]:
        try:
            if kind == "balance_sheet":
                raw = t.get_balance_sheet(as_dict=True, freq="yearly")
                return _years_from_bs_dict(raw)
            if kind == "income":
                raw = t.get_income_stmt(as_dict=True, freq="yearly")
                return _years_from_bs_dict(raw)
            if kind == "cashflow":
                raw = t.get_cashflow(as_dict=True, freq="yearly")
                return _years_from_bs_dict(raw)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{kind}: {type(e).__name__}: {e}")
            return set()
        return set()

    # Use as_dict for consistency with statementFetcher
    years |= one("balance_sheet")
    if all_statements:
        years |= one("income")
        years |= one("cashflow")

    # Attribute path may include one extra column for comparison (optional when request overhead is acceptable)
    if not years and not all_statements:
        try:
            prop = t.balance_sheet
            years |= _years_from_yearly_df(prop)
        except Exception as e:  # noqa: BLE001
            errors.append(f"balance_sheet_prop: {type(e).__name__}: {e}")

    return years, errors


def _load_symbols_file(path: Path) -> List[str]:
    text = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: List[str] = []
    for line in text:
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        out.append(s.split()[0].strip().upper())
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="Probe whether Yahoo annual statement columns include a calendar year")
    p.add_argument("--country", default="United States", help="same country name format as sync-country")
    p.add_argument("--fiscal-year", type=int, default=2020, dest="fiscal_year", help="calendar year to probe, e.g. 2020")
    p.add_argument(
        "--symbols-file",
        type=Path,
        default=None,
        help="Optional: one symbol per line, skip full-table Yahoo screener discovery",
    )
    p.add_argument("--limit", type=int, default=None, help="process only first N companies (can be chunked with offset)")
    p.add_argument("--offset", type=int, default=0, help="skip first offset companies")
    p.add_argument(
        "--all-statements",
        action="store_true",
        help="query balance_sheet / income / cashflow together (3x requests, slower)",
    )
    p.add_argument(
        "--sleep",
        type=float,
        default=0.0,
        help="base pause seconds after each symbol request; for full runs, 0.15-0.3 helps reduce empty responses",
    )
    p.add_argument("--jitter", type=float, default=0.05, help="add random [0, jitter) seconds on top of sleep")
    p.add_argument(
        "--output",
        type=Path,
        default=None,
        help="output CSV path; if omitted, print summary stats to stdout",
    )
    args = p.parse_args()

    target = int(args.fiscal_year)
    if args.symbols_file:
        all_syms = _load_symbols_file(args.symbols_file)
        if not all_syms:
            print("symbols-file is empty", file=sys.stderr)
            return 1
    else:
        conn = DataSourceConnector()
        df, _ = conn.fetch_country_symbols(args.country)
        if df.empty:
            print(f"Failed to fetch {args.country} symbol list", file=sys.stderr)
            return 1
        all_syms = [str(s).strip() for s in df["symbol"].tolist()]

    n = len(all_syms)
    chunk = all_syms[args.offset :]
    if args.limit is not None:
        chunk = chunk[: args.limit]
    if not chunk:
        print("offset/limit no symbols to process after", file=sys.stderr)
        return 1

    has_target = 0
    no_data = 0
    has_year_not_target = 0
    err_count = 0

    fieldnames = (
        "symbol",
        f"has_{target}",
        "year_count",
        "year_min",
        "year_max",
        "error",
    )
    f_out: Optional[csv.DictWriter] = None
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        fp = args.output.open("w", encoding="utf-8", newline="")
        f_out = csv.DictWriter(fp, fieldnames=fieldnames)
        f_out.writeheader()
    else:
        fp = None

    t0 = time.time()
    for i, sym in enumerate(chunk, start=1):
        t = yf.Ticker(sym)
        years, errs = _fetch_years_for_ticker(t, all_statements=args.all_statements)
        if errs:
            err_count += 1
        err_s = " | ".join(errs) if errs else ""
        if not years:
            no_data += 1
            row = {
                "symbol": sym,
                f"has_{target}": "0",
                "year_count": 0,
                "year_min": "",
                "year_max": "",
                "error": err_s or "no_years_empty",
            }
        else:
            mn, mx = min(years), max(years)
            hit = target in years
            if hit:
                has_target += 1
            else:
                has_year_not_target += 1
            row = {
                "symbol": sym,
                f"has_{target}": "1" if hit else "0",
                "year_count": len(years),
                "year_min": mn,
                "year_max": mx,
                "error": err_s,
            }

        if f_out is not None:
            f_out.writerow(row)

        if i % 500 == 0:
            elapsed = time.time() - t0
            print(
                f"Progress {i}/{len(chunk)}  "
                f"has_{target}={has_target} no_columns={no_data} has_year_not_target={has_year_not_target} "
                f"error_rows={err_count}  elapsed {elapsed:.0f}s",
                file=sys.stderr,
            )

        if args.sleep > 0 or args.jitter > 0:
            time.sleep(args.sleep + random.random() * args.jitter)

    if fp is not None:
        fp.close()

    elapsed = time.time() - t0
    print(
        f"Done: total {len(chunk)} companies | contains {target} year: {has_target} | "
        f"has data but no {target} year: {has_year_not_target} | no annual report columns / empty: {no_data} | rows with error info: {err_count} | elapsed {elapsed:.1f}s"
    )
    if len(chunk) > 0:
        print(f"Ratio: contains{target}year = {100.0 * has_target / len(chunk):.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
