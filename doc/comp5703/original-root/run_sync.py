#!/usr/bin/env python
"""
Manual sync script for testing data collection

Usage:
    python run_sync.py --help
    python run_sync.py sync-all
    python run_sync.py sync-country "United States"
    python run_sync.py sync-country Japan
"""

import asyncio
import sys
import argparse
import os
import logging
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv

# Setup environment
REPO_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = REPO_ROOT / "backend"
backend_env = BACKEND_DIR / ".env"
if backend_env.exists():
    load_dotenv(dotenv_path=backend_env, override=True)
else:
    load_dotenv()
sys.path.insert(0, str(BACKEND_DIR))

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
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

# Import after path setup
from app.db.session import SessionLocal, init_db
from dataCollection.dataCollectionService import DataCollectionService


async def sync_all(service: DataCollectionService) -> dict:
    """Sync all countries' data"""
    logger.info("=" * 60)
    logger.info("Starting full data sync...")
    logger.info("=" * 60)
    
    try:
        result = await service.sync_all_data()
        
        logger.info("=" * 60)
        logger.info("Sync completed!")
        logger.info("=" * 60)
        logger.info(f"Result: {result['status']}")
        
        if result['status'] == 'success':
            summary = result.get('summary', {})
            stats = summary.get('stats', {})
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
    except Exception as e:
        logger.exception(f"Sync failed: {e}")
        return {"status": "failed", "error": str(e)}


def sync_country(service: DataCollectionService, country: str, limit: Optional[int] = None) -> dict:
    """Sync single country's data"""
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
        
        if result['status'] == 'success':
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
    except Exception as e:
        logger.exception(f"Sync failed: {e}")
        return {"status": "failed", "error": str(e)}
    
    return result


def _parse_year_list(raw_tokens: list[str]) -> list[int]:
    """解析年份列表，兼容 '2020,2021,2022' 与 '2020, 2021, 2022'。"""
    raw = " ".join(raw_tokens).replace("，", ",")
    try:
        return [int(y.strip()) for y in raw.split(",") if y.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"无效的年份列表: '{raw}'，格式应为 '2020,2021,2022'")


def _add_common_args(target_parser: argparse.ArgumentParser) -> None:
    """Add shared options so they can appear before or after subcommands."""
    target_parser.add_argument(
        "--max-workers", type=int, default=6,
        help="并发 worker 数量，默认 6，建议不超过 10（避免被 Yahoo 限速）"
    )
    target_parser.add_argument(
        "--year-list", nargs="+", default=None,
        metavar="YEARS",
        help="指定要拉取的年份，支持 '2020,2021,2022' 或 '2020, 2021, 2022'。"
             "不设置则使用 --years 参数（最近 N 年）"
    )
    target_parser.add_argument(
        "--years", type=int, default=6,
        help="保留最近 N 年数据，默认 6。当 --year-list 设置时此参数无效"
    )
    target_parser.add_argument(
        "--batch-size", type=int, default=500,
        help="每批入库的记录数，默认 500，减少内存占用"
    )
    target_parser.add_argument(
        "--init-db", action="store_true",
        help="可选：启动前执行建表（仅 create_all，不会清空已有数据）"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Data collection sync utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_sync.py sync-all
  python run_sync.py sync-all --year-list 2020,2021,2022,2023,2024,2025 --max-workers 8
  python run_sync.py sync-country "United States"
  python run_sync.py sync-country "United States" --year-list 2020,2021,2022,2023,2024,2025 --max-workers 8 --batch-size 500
        """
    )

    # 全局参数（对所有子命令生效）
    _add_common_args(parser)

    subparsers = parser.add_subparsers(dest="command", help="Command to run")

    # sync-all command
    sync_all_parser = subparsers.add_parser("sync-all", help="Sync all countries")
    _add_common_args(sync_all_parser)

    # sync-country command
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

        # Initialize database only when explicitly requested.
        if args.init_db:
            logger.info("Initializing database (create_all)...")
            init_db()
            logger.info("✓ Database initialized\n")
        else:
            logger.info("Skip database init (use --init-db when you need to create missing tables)")

        # 打印运行参数
        if parsed_year_list:
            logger.info(f"年份过滤: {parsed_year_list}")
        else:
            logger.info(f"保留最近 {args.years} 年数据")
        logger.info(f"并发 workers: {args.max_workers}")
        logger.info(f"入库批大小: {args.batch_size}")

        # Create service
        db_session = SessionLocal()
        service = DataCollectionService(
            db_session=db_session,
            max_workers=args.max_workers,
            years=args.years,
            target_years=parsed_year_list,
            db_batch_size=args.batch_size,
        )

        # Execute command
        if args.command == "sync-all":
            result = asyncio.run(sync_all(service))
        elif args.command == "sync-country":
            result = sync_country(service, args.country, limit=args.limit)
        else:
            parser.print_help()
            return 1

        # Cleanup
        db_session.close()

        return 0 if result.get('status') == 'success' else 1

    except Exception as e:
        print(f"\n❌ Error: {e}\n", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
