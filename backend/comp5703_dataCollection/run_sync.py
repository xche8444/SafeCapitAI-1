#!/usr/bin/env python
"""
Manual sync script for dataCollection service.

Usage:
    python dataCollection/run_sync.py --help
    python dataCollection/run_sync.py sync-all
    python dataCollection/run_sync.py sync-country "United States"
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv

# Setup paths for separated services:
# - backend/ for DB session module
# - repo root for dataCollection package imports
REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"

sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(BACKEND_DIR))

# Setup environment
backend_env = BACKEND_DIR / ".env"
if backend_env.exists():
    load_dotenv(dotenv_path=backend_env, override=True)
else:
    # Fallback for local runs where backend/.env is absent.
    load_dotenv()

# Import after path setup
from comp5703_app.db.session import SessionLocal, init_db
from comp5703_dataCollection.dataCollectionService import DataCollectionService

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    force=True,
)
logger = logging.getLogger(__name__)


def _db_target_label() -> str:
    db_url = os.getenv("DATABASE_URL", "")
    if not db_url:
        return "DATABASE_URL not set"
    parsed = urlparse(db_url)
    host = parsed.hostname or "?"
    port = parsed.port or "?"
    db_name = parsed.path.lstrip("/") or "?"
    return f"{parsed.scheme}://{host}:{port}/{db_name}"


async def sync_all(service: DataCollectionService) -> dict:
    logger.info("=" * 60)
    logger.info("Starting full data sync...")
    logger.info("=" * 60)

    try:
        result = await service.sync_all_data()

        logger.info("=" * 60)
        logger.info("Sync completed!")
        logger.info("=" * 60)
        logger.info(f"Result: {result['status']}")

        if result["status"] == "success":
            summary = result.get("summary", {})
            stats = summary.get("stats", {})
            logger.info("Statistics:")
            logger.info(f"  Countries processed: {stats.get('countries_processed', 0)}")
            logger.info(f"  Companies fetched: {stats.get('companies_fetched', 0)}")
            logger.info(f"  Companies failed: {stats.get('companies_failed', 0)}")
            logger.info(f"  Statements processed: {stats.get('statements_processed', 0)}")
            logger.info(f"  Formulas applied: {stats.get('formulas_applied', 0)}")
            logger.info(f"  Data saved: {stats.get('data_saved', 0)}")
        else:
            logger.error(f"Error: {result.get('error')}")

        return result
    except Exception as exc:
        logger.exception(f"Sync failed: {exc}")
        return {"status": "failed", "error": str(exc)}


def sync_country(service: DataCollectionService, country: str, limit: Optional[int] = None) -> dict:
    logger.info("=" * 60)
    logger.info(f"Starting sync for {country}..." + (f" (limit: {limit} companies)" if limit else ""))
    logger.info("=" * 60)

    try:
        if limit is None:
            result = service.sync_country(country)
        else:
            result = service.sync_country(country, limit=limit)

        logger.info("=" * 60)
        logger.info("Sync completed!")
        logger.info("=" * 60)
        logger.info(f"Result: {result['status']}")

        if result["status"] == "success":
            logger.info(f"Records saved: {result.get('records_saved', 0)}")
            metrics = result.get("sync_metrics", {})
            if metrics:
                logger.info("Sync metrics:")
                logger.info(f"  Symbols discovered: {metrics.get('total_symbols_discovered', 0)}")
                logger.info(f"  Skipped existing: {metrics.get('skipped_existing', 0)}")
                logger.info(f"  Companies targeted: {metrics.get('companies_targeted', 0)}")
                logger.info(f"  Companies with data: {metrics.get('companies_with_data', 0)}")
                logger.info(f"  Companies no data: {metrics.get('companies_no_data', 0)}")
            if result.get("message"):
                logger.info(f"Message: {result['message']}")
        else:
            logger.error(f"Error: {result.get('error')}")

        return result
    except Exception as exc:
        logger.exception(f"Sync failed: {exc}")
        return {"status": "failed", "error": str(exc)}


def _parse_year_list(raw_tokens: list[str]) -> list[int]:
    raw = " ".join(raw_tokens).replace(",", ",")
    try:
        return [int(y.strip()) for y in raw.split(",") if y.strip()]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid year list: '{raw}',expected format '2020,2021,2022'"
        ) from exc


def _add_common_args(target_parser: argparse.ArgumentParser) -> None:
    target_parser.add_argument(
        "--max-workers",
        type=int,
        default=6,
        help="Number of concurrent workers, default 6; keep <=10 to reduce Yahoo rate limiting",
    )
    target_parser.add_argument(
        "--year-list",
        nargs="+",
        default=None,
        metavar="YEARS",
        help="Target years to fetch, e.g. '2020,2021,2022' or '2020, 2021, 2022'. If omitted, --years is used (most recent N years)",
    )
    target_parser.add_argument(
        "--years",
        type=int,
        default=6,
        help="Keep most recent N years, default 6. Ignored when --year-list is set",
    )
    target_parser.add_argument(
        "--batch-size",
        type=int,
        default=500,
        help="Records per DB batch commit, default 500, to reduce memory usage",
    )
    target_parser.add_argument(
        "--init-db",
        action="store_true",
        help="Optional: create tables before run (create_all only, does not clear existing data)",
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Data collection sync utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    _add_common_args(parser)
    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    sync_all_parser = subparsers.add_parser("sync-all", help="Sync all countries")
    _add_common_args(sync_all_parser)

    country_parser = subparsers.add_parser("sync-country", help="Sync specific country")
    _add_common_args(country_parser)
    country_parser.add_argument("country", help="Country name (e.g., 'United States', 'Japan')")
    country_parser.add_argument("--limit", type=int, default=None, help="Max number of companies to fetch (default: all)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return 1

    parsed_year_list = _parse_year_list(args.year_list) if args.year_list else None

    try:
        logger.info("DB target: %s", _db_target_label())

        if args.init_db:
            logger.info("Initializing database (create_all)...")
            init_db()
            logger.info("Database initialized")
        else:
            logger.info("Skip database init (use --init-db when you need to create missing tables)")

        if parsed_year_list:
            logger.info(f"Year filter: {parsed_year_list}")
        else:
            logger.info(f"Keeping most recent {args.years} years of data")
        logger.info(f"Concurrent workers: {args.max_workers}")
        logger.info(f"DB batch size: {args.batch_size}")

        db_session = SessionLocal()
        service = DataCollectionService(
            db_session=db_session,
            max_workers=args.max_workers,
            years=args.years,
            target_years=parsed_year_list,
            db_batch_size=args.batch_size,
        )

        if args.command == "sync-all":
            result = asyncio.run(sync_all(service))
        elif args.command == "sync-country":
            result = sync_country(service, args.country, limit=args.limit)
        else:
            parser.print_help()
            return 1

        db_session.close()
        return 0 if result.get("status") == "success" else 1

    except Exception as exc:
        print(f"\nError: {exc}\n", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
