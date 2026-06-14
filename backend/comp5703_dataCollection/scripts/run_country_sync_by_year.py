#!/usr/bin/env python3
"""
Serially sync one country by fiscal year: fetch year 1 -> persist -> year 2 -> ...
Unlike `run_sync.py sync-country --year-list ...`, which filters multiple years in one fetch;
this script runs one year per round, so incremental skip for next year takes effect right after the previous commit.


**without modifying** `run_sync.py` / `dataCollectionService.py`,run this file directly.

Examples (from repo root with .venv activated)::

    python dataCollection/scripts/run_country_sync_by_year.py \\
        --country "Turkey" \\
        --year-list 2021,2022,2023,2024,2025 \\
        --max-workers 4
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if BACKEND.is_dir() and str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv

backend_env = BACKEND / ".env"
if backend_env.exists():
    load_dotenv(dotenv_path=backend_env, override=True)
else:
    load_dotenv()

from comp5703_app.db.session import SessionLocal, init_db
from comp5703_dataCollection.dataCollectionService import DataCollectionService
from comp5703_dataCollection.entities import Financial
from comp5703_dataCollection.utils.helpers import log_step, log_error

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    force=True,
)
logger = logging.getLogger("run_country_sync_by_year")


def _error_category(error: Optional[str]) -> Optional[str]:
    if not error:
        return None
    head = str(error).split(":", 1)[0].strip().lower()
    return head or None


def _db_label() -> str:
    u = os.getenv("DATABASE_URL", "")
    if not u:
        return "DATABASE_URL not set"
    p = urlparse(u)
    return f"{p.scheme}://{p.hostname or '?' }:{p.port or '?'}/{p.path.lstrip('/') or '?'}"


def _parse_years(toks: List[str]) -> List[int]:
    raw = " ".join(toks).replace(",", ",")
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


def _pipeline_one_year(
    service: DataCollectionService,
    country: str,
    fiscal_year: int,
    symbol_to_name: Dict[str, str],
    statements: dict,
) -> tuple:
    """Matches post-fetch logic in DataCollectionService.sync_country (replicated here without changing the original class)."""
    all_financials: List[Financial] = []
    companies_with_data = 0
    companies_no_data = 0

    for symbol, (bs_by_year, inc_by_year, cf_by_year, error) in statements.items():
        has_bs = fiscal_year in bs_by_year
        has_inc = fiscal_year in inc_by_year
        has_cf = fiscal_year in cf_by_year
        has_any = has_bs or has_inc or has_cf

        if not has_any:
            cat = _error_category(error)
            # Record missing status only; do not use it for skip decisions.
            service.repository.upsert_missing_status(
                country=country,
                fiscal_year=fiscal_year,
                stock_code=symbol,
                balance_sheet_missing=True,
                income_statement_missing=True,
                cash_flow_missing=True,
                status="missing",
                error_category=cat,
                retry_after_hours=None,
            )

            companies_no_data += 1
            log_step(
                f"COUNTRY-{country}",
                f"  SKIP {symbol}: no data" + (f" ({error})" if error else ""),
            )
            continue

        if has_bs and has_inc and has_cf:
            service.repository.clear_missing_status(country, fiscal_year, symbol)
        else:
            service.repository.upsert_missing_status(
                country=country,
                fiscal_year=fiscal_year,
                stock_code=symbol,
                balance_sheet_missing=not has_bs,
                income_statement_missing=not has_inc,
                cash_flow_missing=not has_cf,
                status="missing",
                error_category="partial_missing",
                retry_after_hours=None,
            )

        companies_with_data += 1
        all_years = sorted(set(bs_by_year) | set(inc_by_year) | set(cf_by_year))
        log_step(f"COUNTRY-{country}", f"  OK   {symbol}: years={all_years}")
        company_name = symbol_to_name.get(symbol, symbol)
        fin = Financial(
            stock_code=symbol,
            stock_name=company_name,
            country=country,
            fiscal_year=fiscal_year,
            balance_sheet=bs_by_year.get(fiscal_year),
            income_statement=inc_by_year.get(fiscal_year),
            cashflow=cf_by_year.get(fiscal_year),
        )
        if fin.has_any_statement():
            all_financials.append(fin)

    if not all_financials:
        return 0, companies_with_data, companies_no_data
    all_financials = service.normalizer.normalize_all(all_financials)
    all_financials = service.transformer.transform_financials(all_financials)
    all_financials, _ = service.mapping_engine.apply_all_to_batch(all_financials)
    saved = service.repository.save_batch_filings(
        all_financials, batch_size=service.db_batch_size
    )
    return len(saved), companies_with_data, companies_no_data


def run(
    country: str,
    years: List[int],
    limit: Optional[int],
    max_workers: int,
    batch_size: int,
) -> Tuple[str, int, List[dict]]:
    year_list = sorted({int(y) for y in years})
    if not year_list:
        return "error", 0, []

    db = SessionLocal()
    service: Optional[DataCollectionService] = None
    prev: Optional[object] = None
    per_year: List[dict] = []
    total_saved = 0
    n_disc = 0

    try:
        # Do not bind multi-year target_years; set fetcher.target_years per year inside the loop
        service = DataCollectionService(
            db_session=db,
            max_workers=max_workers,
            years=6,
            target_years=None,
            db_batch_size=batch_size,
        )
        prev = service.fetcher.target_years
        log_step(f"COUNTRY-{country}", "Fetching symbols (by-year mode, single discovery pass)")
        country_df, _ = service.connector.fetch_country_symbols(country)
        if country_df.empty:
            log_error(f"COUNTRY-{country}", f"No symbols for {country}")
            return "error", 0, []

        base = [
            (row["symbol"], row["long_name"] or row["short_name"])
            for _, row in country_df.iterrows()
        ]
        symbol_to_name = {symbol: (name or symbol) for symbol, name in base}
        n_disc = len(base)
        per_year_symbols: Dict[int, List[Tuple[str, str]]] = {}
        per_year_skipped: Dict[int, int] = {}

        for y in year_list:
            existing = service.repository.get_fully_synced_stock_codes(country, [y])
            if existing:
                syms = [(s, n) for s, n in base if s not in existing]
                skipped = sum(1 for s, _ in base if s in existing)
                if skipped:
                    log_step(
                        f"COUNTRY-{country}",
                        f"[year {y}] incremental: skipped {skipped} already have [{y}]",
                    )
            else:
                syms = list(base)
                skipped = 0

            skipped_missing = 0

            if limit is not None:
                syms = syms[:limit]
                log_step(
                    f"COUNTRY-{country}",
                    f"[year {y}] limit top {limit} by market cap after incremental filter",
                )

            per_year_symbols[y] = syms
            per_year_skipped[y] = skipped

        fetch_symbols: List[Tuple[str, str]] = []
        seen_symbols = set()
        for y in year_list:
            for symbol, name in per_year_symbols[y]:
                if symbol in seen_symbols:
                    continue
                seen_symbols.add(symbol)
                fetch_symbols.append((symbol, name))

        statements = {}
        if fetch_symbols:
            service.fetcher.target_years = year_list
            log_step(
                f"COUNTRY-{country}",
                f"One-shot fetch for target years={year_list}: {len(fetch_symbols)} unique companies",
            )
            statements = service.fetcher.fetch_batch(fetch_symbols)

        for y in year_list:
            syms = per_year_symbols[y]
            skipped = per_year_skipped[y]
            skipped_missing = 0

            if not syms:
                log_step(
                    f"COUNTRY-{country}",
                    f"[year {y}] nothing to do (all skipped or empty)",
                )
                per_year.append(
                    {
                        "fiscal_year": y,
                        "records_saved": 0,
                        "skipped_existing": skipped,
                        "skipped_missing": skipped_missing,
                        "companies_targeted": 0,
                    }
                )
                continue

            year_statements = {
                symbol: statements.get(symbol, ({}, {}, {}, "other_error: symbol not returned"))
                for symbol, _ in syms
            }
            n_s, c_ok, c_fail = _pipeline_one_year(
                service, country, y, symbol_to_name, year_statements
            )
            # Persist missing-status writes even when this year has zero saved head rows.
            db.commit()
            total_saved += n_s
            per_year.append(
                {
                    "fiscal_year": y,
                    "records_saved": n_s,
                    "skipped_existing": skipped,
                    "skipped_missing": skipped_missing,
                    "companies_targeted": len(syms),
                    "companies_with_data": c_ok,
                    "companies_no_data": c_fail,
                }
            )
            log_step(
                f"COUNTRY-{country}",
                f"[year {y}] done: saved {n_s} head rows, with_data={c_ok}, no_data={c_fail}",
            )

        logger.info(
            "Finished %s: total head rows saved=%s, symbols discovered=%s",
            country,
            total_saved,
            n_disc,
        )
        return "success", total_saved, per_year
    except Exception as e:
        log_error(f"COUNTRY-{country}", str(e))
        raise
    finally:
        if service is not None:
            service.fetcher.target_years = prev
        db.close()


def main() -> int:
    p = argparse.ArgumentParser(
        description="Serial per-year sync for one country (discover symbols once, then fetch+persist year by year)"
    )
    p.add_argument("--country", required=True, help="Country name, same as sync-country, e.g. Turkey / United States")
    p.add_argument(
        "--year-list",
        nargs="+",
        required=True,
        metavar="Y",
        help="Year list, e.g. 2021,2022,2023 or 2021, 2022, 2023",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Max companies to fetch per year after incremental filtering",
    )
    p.add_argument("--max-workers", type=int, default=6)
    p.add_argument("--batch-size", type=int, default=500)
    p.add_argument("--init-db", action="store_true")
    args = p.parse_args()
    years = _parse_years(args.year_list)
    logger.info("DB: %s", _db_label())
    logger.info("Serial by year: %s", sorted(set(years)))

    if args.init_db:
        init_db()
        logger.info("init_db done")

    try:
        status, total, rows = run(
            args.country,
            years,
            limit=args.limit,
            max_workers=args.max_workers,
            batch_size=args.batch_size,
        )
    except Exception:
        return 1

    if status != "success":
        return 1
    for r in rows:
        logger.info("  [%(y)s] saved=%(s)s" % {"y": r.get("fiscal_year"), "s": r.get("records_saved")})
    logger.info("Total records (head rows) saved: %s", total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
