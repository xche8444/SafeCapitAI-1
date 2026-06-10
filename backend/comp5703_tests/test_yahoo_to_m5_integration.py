from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from sqlalchemy import MetaData, Table, create_engine, inspect, select, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
for path in (PROJECT_ROOT, BACKEND_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")

from app.db.db_client import M4DatabaseClient
from app.m4_analysis.artifact_store import M4ArtifactStore, define_country_artifact_table
from app.m5.report_generation import service as report_service
from app.orchestration import M3Orchestrator
from app.orchestration.events import DataUpdateEvent, EventConsumer, EventType
from app.repositories import db_repository as repository
from dataCollection.dataCollectionService import DataCollectionService
from dataCollection.models import Base as DataCollectionBase, get_models_for_country
from dataCollection.services.statementFetcher import StatementFetcher


COMPANY_CODE = "TINY"
COMPANY_NAME = "Tiny Yahoo Components"
COUNTRY = "United States"
COUNTRY_SLUG = "united_states"
CURRENT_YEAR = 2025
PREVIOUS_YEAR = 2024


BALANCE_SHEETS = {
    "2025-12-31": {
        "TotalAssets": 128_000_000_000.0,
        "StockholdersEquity": 40_500_000_000.0,
        "CurrentAssets": 46_000_000_000.0,
        "CurrentLiabilities": 59_000_000_000.0,
        "CurrentDebt": 29_000_000_000.0,
        "LongTermDebt": 36_400_000_000.0,
        "TotalDebt": 65_400_000_000.0,
        "Inventory": 20_000_000_000.0,
        "AccountsReceivable": 15_200_000_000.0,
        "Payables": 13_000_000_000.0,
        "intangibles": 26_600_000_000.0,
        "cash": 15_200_000_000.0,
    },
    "2024-12-31": {
        "TotalAssets": 124_000_000_000.0,
        "StockholdersEquity": 42_000_000_000.0,
        "CurrentAssets": 52_000_000_000.0,
        "CurrentLiabilities": 55_000_000_000.0,
        "CurrentDebt": 24_000_000_000.0,
        "LongTermDebt": 34_000_000_000.0,
        "TotalDebt": 58_000_000_000.0,
        "Inventory": 19_000_000_000.0,
        "AccountsReceivable": 14_000_000_000.0,
        "Payables": 12_500_000_000.0,
        "intangibles": 24_000_000_000.0,
        "cash": 18_000_000_000.0,
    },
}

INCOME_STATEMENTS = {
    "2025-12-31": {
        "EBIT": 18_000_000_000.0,
        "InterestExpense": 2_000_000_000.0,
    },
    "2024-12-31": {
        "EBIT": 17_000_000_000.0,
        "InterestExpense": 1_800_000_000.0,
    },
}

CASHFLOWS = {
    "2025-12-31": {
        "operating_cash_flow_runrate": 21_000_000_000.0,
        "free_cash_flow_runrate": 14_000_000_000.0,
        "principal_repayments_runrate": 4_000_000_000.0,
        "net_debt_funding_runrate": 1_000_000_000.0,
        "change_in_working_capital_runrate": -4_000_000_000.0,
        "change_in_receivables_runrate": -1_500_000_000.0,
        "change_in_payables_runrate": -400_000_000.0,
    },
    "2024-12-31": {
        "operating_cash_flow_runrate": 22_000_000_000.0,
        "free_cash_flow_runrate": 13_000_000_000.0,
        "principal_repayments_runrate": 3_500_000_000.0,
        "net_debt_funding_runrate": 600_000_000.0,
        "change_in_working_capital_runrate": -2_500_000_000.0,
        "change_in_receivables_runrate": -1_000_000_000.0,
        "change_in_payables_runrate": -200_000_000.0,
    },
}


class _TinyYahooTicker:
    requested_tickers: list[str] = []

    def __init__(self, ticker: str):
        self.ticker = ticker
        self.requested_tickers.append(ticker)

    def get_balance_sheet(self, as_dict: bool = True, freq: str = "yearly") -> dict:
        return BALANCE_SHEETS

    def get_income_stmt(self, as_dict: bool = True, freq: str = "yearly") -> dict:
        return INCOME_STATEMENTS

    def get_cashflow(self, as_dict: bool = True, freq: str = "yearly") -> dict:
        return CASHFLOWS


class _SingleCompanyConnector:
    def fetch_country_symbols(self, country: str):
        rows = pd.DataFrame(
            [
                {
                    "country": country,
                    "region_code": "us",
                    "symbol": COMPANY_CODE,
                    "short_name": COMPANY_NAME,
                    "long_name": COMPANY_NAME,
                }
            ]
        )
        return rows, len(rows)


def _build_local_session_factory() -> tuple[object, sessionmaker]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    DataCollectionBase.metadata.create_all(bind=engine)
    return engine, sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        future=True,
    )


def _clear_repository_caches() -> None:
    for cached in (
        repository._artifact_countries,
        repository._artifact_table,
        repository._company_reference_table,
        repository._company_year_table,
        repository._line_item_table,
        repository._company_name_lookup,
        repository._cached_latest_rows,
        repository._sector_lookup,
    ):
        cached.cache_clear()


def _sync_small_yahoo_download(session_factory: sessionmaker, *, patch_publish: bool = True) -> dict:
    session = session_factory()
    service = DataCollectionService(
        db_session=session,
        max_workers=1,
        target_years=[PREVIOUS_YEAR, CURRENT_YEAR],
        db_batch_size=2,
    )
    service.connector = _SingleCompanyConnector()

    try:
        with ExitStack() as stack:
            stack.enter_context(patch("dataCollection.services.statementFetcher.yf.Ticker", side_effect=_TinyYahooTicker))
            stack.enter_context(patch("dataCollection.services.statementFetcher.time.sleep", return_value=None))
            stack.enter_context(patch("dataCollection.services.statementFetcher.random.random", return_value=0.0))
            if patch_publish:
                stack.enter_context(
                    patch(
                        "dataCollection.dataCollectionService.EventPublisher.publish_m2_update",
                        return_value=None,
                    )
                )
            return service.sync_country(COUNTRY, limit=1)
    finally:
        session.close()


def _persist_artifacts(session_factory: sessionmaker, *years: int) -> M4ArtifactStore:
    store = M4ArtifactStore(db_client=M4DatabaseClient(session_factory=session_factory))
    for year in years:
        store.persist_artifact(company=COMPANY_CODE, fiscal_year=year, country=COUNTRY_SLUG)
    return store


def _build_local_orchestrator(session_factory: sessionmaker) -> M3Orchestrator:
    store = M4ArtifactStore(db_client=M4DatabaseClient(session_factory=session_factory))
    return M3Orchestrator(artifact_store=store)


def _artifact_rows(session_factory: sessionmaker) -> list[dict]:
    metadata = MetaData()
    artifact_table = define_country_artifact_table(country=COUNTRY_SLUG, metadata=metadata, schema=None)
    with session_factory() as session:
        rows = session.execute(
            select(artifact_table).order_by(artifact_table.c.fiscal_year.asc())
        ).mappings().all()
    return [dict(row) for row in rows]


class YahooToM5BottomUpIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        _TinyYahooTicker.requested_tickers = []
        _clear_repository_caches()

    def tearDown(self) -> None:
        _clear_repository_caches()

    def test_01_fetcher_downloads_small_yahoo_statement_set(self) -> None:
        fetcher = StatementFetcher(
            max_workers=1,
            target_years=[PREVIOUS_YEAR, CURRENT_YEAR],
            pause_base=0.0,
            pause_jitter=0.0,
            retries=1,
        )

        with patch("dataCollection.services.statementFetcher.yf.Ticker", side_effect=_TinyYahooTicker), patch(
            "dataCollection.services.statementFetcher.time.sleep",
            return_value=None,
        ), patch("dataCollection.services.statementFetcher.random.random", return_value=0.0):
            result = fetcher.fetch_batch([(COMPANY_CODE, COMPANY_NAME)])

        balance_sheet, income_statement, cashflow, error = result[COMPANY_CODE]
        self.assertIsNone(error)
        self.assertEqual(_TinyYahooTicker.requested_tickers, [COMPANY_CODE])
        self.assertEqual(set(balance_sheet), {PREVIOUS_YEAR, CURRENT_YEAR})
        self.assertEqual(set(income_statement), {PREVIOUS_YEAR, CURRENT_YEAR})
        self.assertEqual(set(cashflow), {PREVIOUS_YEAR, CURRENT_YEAR})
        self.assertEqual(balance_sheet[CURRENT_YEAR].items["TotalAssets"], 128_000_000_000.0)
        self.assertEqual(cashflow[CURRENT_YEAR].items["operating_cash_flow_runrate"], 21_000_000_000.0)

    def test_02_sync_country_persists_download_to_local_source_tables(self) -> None:
        _, session_factory = _build_local_session_factory()

        result = _sync_small_yahoo_download(session_factory)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["records_saved"], 6)
        self.assertEqual(result["sync_metrics"]["companies_targeted"], 1)
        self.assertEqual(result["sync_metrics"]["companies_with_data"], 1)

        CompanyYear, LineItem = get_models_for_country(COUNTRY)
        with session_factory() as session:
            company_year_rows = session.scalars(
                select(CompanyYear).order_by(CompanyYear.fiscal_year.asc(), CompanyYear.financial_table.asc())
            ).all()
            line_items = session.scalars(select(LineItem)).all()

        self.assertEqual(len(company_year_rows), 6)
        self.assertGreater(len(line_items), 0)
        self.assertEqual({row.stock_code for row in company_year_rows}, {COMPANY_CODE})
        self.assertEqual({row.fiscal_year for row in company_year_rows}, {PREVIOUS_YEAR, CURRENT_YEAR})
        self.assertEqual(
            {row.financial_table for row in company_year_rows},
            {"Balance Sheet", "Cash Flow", "income_statement"},
        )
        self.assertIn("total_assets", {item.feature for item in line_items})

    def test_03_m4_artifact_store_builds_artifact_from_local_source_tables(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")

        store = _persist_artifacts(session_factory, CURRENT_YEAR)

        metadata = MetaData()
        artifact_table = define_country_artifact_table(country=COUNTRY_SLUG, metadata=metadata, schema=None)
        with session_factory() as session:
            rows = session.execute(select(artifact_table)).mappings().all()

        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["company_code"], COMPANY_CODE)
        self.assertEqual(row["company_name"], COMPANY_NAME)
        self.assertEqual(row["fiscal_year"], CURRENT_YEAR)
        self.assertEqual(row["source_statement_count"], 3)
        self.assertEqual(row["assets"], 128_000_000_000.0)
        self.assertEqual(row["equity"], 40_500_000_000.0)
        self.assertEqual(row["liabilities"], 87_500_000_000.0)
        self.assertGreaterEqual(row["fragility_score"], 0)
        self.assertEqual(store.engine, session_factory.kw["bind"])

    def test_04_m5_builds_report_context_from_generated_artifact(self) -> None:
        engine, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        _persist_artifacts(session_factory, PREVIOUS_YEAR, CURRENT_YEAR)

        company_id = f"{COUNTRY_SLUG}:{COMPANY_CODE}"
        with patch.object(repository, "engine", engine), patch.object(repository, "SessionLocal", session_factory):
            _clear_repository_caches()
            detail = repository.get_company_detail(company_id=company_id, year=CURRENT_YEAR)
            insight = repository.get_company_insight(company_id=company_id, year=CURRENT_YEAR)
            history = repository.get_company_report_history(company_id=company_id, from_year=None, to_year=CURRENT_YEAR)
            balance_sheet = repository.get_company_balance_sheet(company_id=company_id, year=CURRENT_YEAR)

            self.assertIsNotNone(detail)
            self.assertIsNotNone(insight)
            self.assertIsNotNone(history)
            self.assertIsNotNone(balance_sheet)

            with patch.object(
                report_service,
                "_fetch_or_load_external_signals",
                return_value=("Deterministic local integration signal.", [], [], True),
            ), patch.object(
                report_service,
                "_fetch_or_load_domain_fragility_scan",
                return_value=([], True),
            ):
                context = report_service.build_company_report_context_for_company_id(
                    company_id,
                    fiscal_year=CURRENT_YEAR,
                    lookback_days=30,
                )

        self.assertEqual(context.company.company_id, company_id)
        self.assertEqual(context.company.ticker_name, COMPANY_CODE)
        self.assertEqual(context.company.display_name, COMPANY_NAME)
        self.assertEqual(context.company.fiscal_year, CURRENT_YEAR)
        self.assertEqual([point.year for point in context.history], [PREVIOUS_YEAR, CURRENT_YEAR])
        self.assertEqual(context.balance_sheet["assets"], 128.0)
        self.assertTrue(context.scores)
        self.assertIn("Deterministic local integration signal.", context.external_signal_summary)

    def test_05_terminology_mapping_normalizes_yahoo_line_item_names(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")

        _, LineItem = get_models_for_country(COUNTRY)
        with session_factory() as session:
            features = {row.feature for row in session.scalars(select(LineItem)).all()}

        self.assertIn("total_assets", features)
        self.assertIn("stockholders_equity", features)
        self.assertIn("current_assets", features)
        self.assertIn("current_liabilities", features)
        self.assertNotIn("TotalAssets", features)
        self.assertNotIn("StockholdersEquity", features)

    def test_06_mapped_terms_feed_m4_ratio_and_debt_metrics(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        _persist_artifacts(session_factory, CURRENT_YEAR)

        row = _artifact_rows(session_factory)[0]

        self.assertAlmostEqual(row["current_ratio"], 46_000_000_000.0 / 59_000_000_000.0, places=4)
        self.assertEqual(row["total_debt"], 65_400_000_000.0)
        self.assertIsNotNone(row["category_debt_score"])

    def test_07_sync_country_publishes_m2_update_after_local_download(self) -> None:
        _, session_factory = _build_local_session_factory()

        with patch("dataCollection.dataCollectionService.EventPublisher.publish_m2_update") as publish:
            result = _sync_small_yahoo_download(session_factory, patch_publish=False)

        self.assertEqual(result["status"], "success")
        publish.assert_called_once_with(
            country=COUNTRY,
            metadata={"records_saved": 6, "companies_updated": 1},
        )

    def test_08_m2_update_event_consumer_queues_country_reconcile_with_year_filter(self) -> None:
        event = DataUpdateEvent(
            event_type=EventType.M2_DATA_UPDATED,
            country=COUNTRY,
            metadata={"fiscal_years": [CURRENT_YEAR]},
        )

        with patch("app.orchestration.batch_analyze_country.delay") as delay:
            delay.return_value.id = "local-task"
            EventConsumer._handle_event(event.to_json())

        delay.assert_called_once_with(COUNTRY, [CURRENT_YEAR])

    def test_09_m2_event_can_drive_m3_artifact_build_synchronously(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        orchestrator = _build_local_orchestrator(session_factory)

        def run_local_reconcile(country: str, fiscal_years=None):
            result = orchestrator.reconcile_country_artifacts(country, fiscal_years=fiscal_years)
            return SimpleNamespace(id="local-task", result=result)

        event = DataUpdateEvent(
            event_type=EventType.M2_DATA_UPDATED,
            country=COUNTRY,
            metadata={"fiscal_years": [CURRENT_YEAR]},
        )
        with patch("app.orchestration.batch_analyze_country.delay", side_effect=run_local_reconcile):
            EventConsumer._handle_event(event.to_json())

        rows = _artifact_rows(session_factory)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["company_code"], COMPANY_CODE)
        self.assertEqual(rows[0]["fiscal_year"], CURRENT_YEAR)

    def test_10_m3_discovers_local_source_country_after_yahoo_sync(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        orchestrator = _build_local_orchestrator(session_factory)

        self.assertIn(COUNTRY_SLUG, orchestrator.available_source_countries())

    def test_11_m3_lists_only_downloaded_company_years_with_line_items(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        orchestrator = _build_local_orchestrator(session_factory)

        source_items = orchestrator._list_source_company_years(COUNTRY_SLUG)

        self.assertEqual(
            [(item["company_code"], item["fiscal_year"]) for item in source_items],
            [(COMPANY_CODE, PREVIOUS_YEAR), (COMPANY_CODE, CURRENT_YEAR)],
        )

    def test_12_m3_reconcile_builds_artifacts_for_all_downloaded_years(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        orchestrator = _build_local_orchestrator(session_factory)

        result = orchestrator.reconcile_country_artifacts(COUNTRY)
        rows = _artifact_rows(session_factory)

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["summary"]["source_company_years"], 2)
        self.assertEqual(result["summary"]["created_count"], 2)
        self.assertEqual(result["summary"]["failed_count"], 0)
        self.assertEqual([row["fiscal_year"] for row in rows], [PREVIOUS_YEAR, CURRENT_YEAR])

    def test_13_m3_reconcile_can_build_artifact_for_selected_year_only(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        orchestrator = _build_local_orchestrator(session_factory)

        result = orchestrator.reconcile_country_artifacts(COUNTRY, fiscal_years=[CURRENT_YEAR])
        rows = _artifact_rows(session_factory)

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["summary"]["source_company_years"], 1)
        self.assertEqual(result["summary"]["created_count"], 1)
        self.assertEqual([row["fiscal_year"] for row in rows], [CURRENT_YEAR])

    def test_14_m3_trigger_m4_analysis_updates_existing_artifact_after_source_change(self) -> None:
        _, session_factory = _build_local_session_factory()
        sync_result = _sync_small_yahoo_download(session_factory)
        self.assertEqual(sync_result["status"], "success")
        orchestrator = _build_local_orchestrator(session_factory)
        first = orchestrator.trigger_m4_analysis(COUNTRY, COMPANY_CODE, CURRENT_YEAR)
        self.assertEqual(first["status"], "success")
        self.assertTrue(first["artifact"]["created"])

        CompanyYear, LineItem = get_models_for_country(COUNTRY)
        with session_factory.begin() as session:
            company_year_id = session.scalar(
                select(CompanyYear.id).where(
                    CompanyYear.stock_code == COMPANY_CODE,
                    CompanyYear.fiscal_year == CURRENT_YEAR,
                    CompanyYear.financial_table == "Balance Sheet",
                )
            )
            session.execute(
                update(LineItem)
                .where(LineItem.company_year_id == company_year_id, LineItem.feature == "total_assets")
                .values(value=130_000_000_000.0)
            )

        second = orchestrator.trigger_m4_analysis(COUNTRY, COMPANY_CODE, CURRENT_YEAR)
        rows = _artifact_rows(session_factory)

        self.assertEqual(second["status"], "success")
        self.assertFalse(second["artifact"]["created"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["assets"], 130_000_000_000.0)

    @unittest.skipUnless(
        os.getenv("RUN_TRUE_FULL_YAHOO_TO_M5") == "1",
        "set RUN_TRUE_FULL_YAHOO_TO_M5=1 to run the live Yahoo/Redis/Celery integration test",
    )
    def test_15_true_full_yahoo_download_event_m3_artifact_and_m5_read(self) -> None:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        ticker = os.getenv("TRUE_FULL_YAHOO_TICKER", "AAPL")
        company_name = os.getenv("TRUE_FULL_YAHOO_COMPANY_NAME", "Apple Inc.")
        timeout_seconds = int(os.getenv("TRUE_FULL_YAHOO_TO_M5_TIMEOUT_SECONDS", "120"))

        try:
            from redis import Redis

            Redis.from_url(redis_url, decode_responses=True).ping()
        except Exception as exc:  # pragma: no cover - opt-in live dependency check.
            self.fail(f"Redis is required for the true full integration test at {redis_url}: {exc}")

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = pathlib.Path(tmpdir) / "true-full-yahoo-to-m5.sqlite3"
            database_url = f"sqlite+pysqlite:///{db_path}"
            engine = create_engine(database_url, future=True, connect_args={"check_same_thread": False})
            DataCollectionBase.metadata.create_all(bind=engine)
            session_factory = sessionmaker(
                bind=engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
                future=True,
            )

            env = os.environ.copy()
            env.update(
                {
                    "DATABASE_URL": database_url,
                    "REDIS_URL": redis_url,
                    "PYTHONPATH": f"{BACKEND_ROOT}{os.pathsep}{PROJECT_ROOT}{os.pathsep}{env.get('PYTHONPATH', '')}",
                }
            )

            worker = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "celery",
                    "-A",
                    "app.orchestration:celery_app",
                    "worker",
                    "-Q",
                    "batch",
                    "-P",
                    "solo",
                    "--loglevel=INFO",
                ],
                cwd=str(BACKEND_ROOT),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            listener = subprocess.Popen(
                [sys.executable, str(BACKEND_ROOT / "app" / "orchestration" / "start_event_listener.py")],
                cwd=str(PROJECT_ROOT),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )

            try:
                time.sleep(5)
                for process, name in ((worker, "Celery worker"), (listener, "M3 event listener")):
                    if process.poll() is not None:
                        output = process.stdout.read() if process.stdout else ""
                        self.fail(f"{name} exited before the live integration test could run:\n{output[-2000:]}")

                session = session_factory()
                try:
                    service = DataCollectionService(
                        db_session=session,
                        max_workers=1,
                        years=1,
                        db_batch_size=2,
                    )
                    service.connector = _SingleCompanyConnector()
                    service.connector.fetch_country_symbols = lambda country: (
                        pd.DataFrame(
                            [
                                {
                                    "country": country,
                                    "region_code": "us",
                                    "symbol": ticker,
                                    "short_name": company_name,
                                    "long_name": company_name,
                                }
                            ]
                        ),
                        1,
                    )
                    result = service.sync_country(COUNTRY, limit=1)
                finally:
                    session.close()

                self.assertEqual(result["status"], "success")
                self.assertGreater(result["records_saved"], 0)

                artifact_table_name = f"{COUNTRY_SLUG}_artifact"
                deadline = time.time() + timeout_seconds
                artifact_rows: list[dict] = []
                while time.time() < deadline:
                    if inspect(engine).has_table(artifact_table_name):
                        artifact = Table(artifact_table_name, MetaData(), autoload_with=engine)
                        with session_factory() as session:
                            rows = session.execute(
                                select(artifact).where(artifact.c.company_code == ticker)
                            ).mappings().all()
                        artifact_rows = [dict(row) for row in rows]
                        if artifact_rows:
                            break
                    time.sleep(2)

                self.assertTrue(
                    artifact_rows,
                    f"M3 did not create {artifact_table_name} for {ticker} within {timeout_seconds}s",
                )

                latest = max(artifact_rows, key=lambda row: int(row["fiscal_year"]))
                company_id = f"{COUNTRY_SLUG}:{ticker}"
                local_repo_session = sessionmaker(
                    bind=engine,
                    autoflush=False,
                    autocommit=False,
                    expire_on_commit=False,
                    future=True,
                )
                with patch.object(repository, "engine", engine), patch.object(repository, "SessionLocal", local_repo_session):
                    _clear_repository_caches()
                    detail = repository.get_company_detail(company_id=company_id, year=int(latest["fiscal_year"]))

                self.assertIsNotNone(detail)
                self.assertEqual(detail["stockCode"], ticker)
                self.assertEqual(detail["snapshot"]["year"], int(latest["fiscal_year"]))
            finally:
                for process in (listener, worker):
                    if process.poll() is None:
                        process.terminate()
                for process in (listener, worker):
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                    if process.stdout is not None:
                        process.stdout.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
