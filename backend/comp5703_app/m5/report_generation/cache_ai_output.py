from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv


def _find_project_root() -> Path:
    current = Path(__file__).resolve()
    for path in current.parents:
        if (path / "backend" / "app" / "m5" / "report_generation" / "service.py").exists():
            return path
        if (path / "app" / "m5" / "report_generation" / "service.py").exists() and path.name == "backend":
            return path.parent
    raise RuntimeError("Could not locate the project root from cache_ai_output.py")


PROJECT_ROOT = _find_project_root()
BACKEND_DIR = PROJECT_ROOT / "backend"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")

from comp5703_app.m5.report_generation.enrichment_cache import (
    write_cached_domain_fragility_scan,
    write_cached_external_signals,
)
from comp5703_app.m5.report_generation.openai_search import fetch_domain_fragility_scan, fetch_external_signals
from comp5703_app.m5.report_generation.service import ReportGenerationError, resolve_company_request
from comp5703_app.repositories import db_repository as repository


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Cache report-generation AI enrichment for a tracked company.")
    parser.add_argument("ticker_name", help="Ticker or company search term, for example AAPL.")
    parser.add_argument("--fiscal-year", type=int, default=None, help="Fiscal year to cache. Defaults to latest available.")
    parser.add_argument("--lookback-days", type=int, default=365, help="External-signal lookback window.")
    parser.add_argument("--cache-dir", default=None, help="Optional cache directory override.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    resolved = resolve_company_request(args.ticker_name, fiscal_year=args.fiscal_year)
    detail = repository.get_company_detail(company_id=resolved.company_id, year=resolved.fiscal_year)
    insight = repository.get_company_insight(company_id=resolved.company_id, year=resolved.fiscal_year)

    if detail is None or insight is None:
        raise ReportGenerationError(
            f"Incomplete tracked data for {resolved.ticker_name} ({resolved.company_id}) in {resolved.fiscal_year}."
        )

    common_kwargs = {
        "ticker_name": resolved.ticker_name,
        "display_name": resolved.display_name,
        "country": resolved.country,
        "sector": resolved.sector,
        "fiscal_year": resolved.fiscal_year,
        "risk_state": str(detail.get("riskState") or insight.get("riskState") or ""),
        "summary": str(insight.get("summary") or ""),
        "top_risk_drivers": list(insight.get("topRiskDrivers") or []),
        "lookback_days": args.lookback_days,
    }
    with ThreadPoolExecutor(max_workers=2) as executor:
        external_future = executor.submit(fetch_external_signals, **common_kwargs)
        domain_future = executor.submit(fetch_domain_fragility_scan, **common_kwargs)
        signal_summary, events, similar_companies = external_future.result()
        domain_signals = domain_future.result()

    external_cache_path = write_cached_external_signals(
        company_id=resolved.company_id,
        ticker_name=resolved.ticker_name,
        display_name=resolved.display_name,
        fiscal_year=resolved.fiscal_year,
        lookback_days=args.lookback_days,
        signal_summary=signal_summary,
        events=events,
        similar_companies=similar_companies,
        cache_dir=args.cache_dir,
    )
    domain_cache_path = write_cached_domain_fragility_scan(
        company_id=resolved.company_id,
        ticker_name=resolved.ticker_name,
        display_name=resolved.display_name,
        fiscal_year=resolved.fiscal_year,
        lookback_days=args.lookback_days,
        domain_signals=domain_signals,
        cache_dir=args.cache_dir,
    )

    print(f"Cached AI enrichment for {resolved.ticker_name} ({resolved.fiscal_year})")
    print(f"Events: {len(events)}")
    print(f"Similar companies: {len(similar_companies)}")
    print(f"Domain rows: {len(domain_signals)}")
    print(f"Combined cache path: {external_cache_path}")
    if domain_cache_path != external_cache_path:
        print(f"Domain cache path: {domain_cache_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
