"""Focused unit coverage for remaining top-level dataCollection modules."""

from __future__ import annotations

import argparse
import asyncio
import importlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

_MISSING = object()


def _restore_modules(previous: dict[str, object]) -> None:
    for name, module in previous.items():
        if module is _MISSING:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


def _install_run_sync_import_fakes() -> dict[str, object]:
    """Keep run_sync import isolated from real DB setup and runtime services."""
    previous = {
        name: sys.modules.get(name, _MISSING)
        for name in (
            "dotenv",
            "app",
            "app.db",
            "app.db.session",
            "dataCollection.dataCollectionService",
        )
    }

    dotenv_mod = types.ModuleType("dotenv")
    dotenv_mod.load_dotenv = Mock(return_value=True)
    sys.modules.setdefault("dotenv", dotenv_mod)

    app_mod = types.ModuleType("app")
    db_mod = types.ModuleType("app.db")
    session_mod = types.ModuleType("app.db.session")
    session_mod.SessionLocal = Mock(name="SessionLocal")
    session_mod.init_db = Mock(name="init_db")
    app_mod.db = db_mod
    db_mod.session = session_mod
    sys.modules["app"] = app_mod
    sys.modules["app.db"] = db_mod
    sys.modules["app.db.session"] = session_mod

    service_mod = types.ModuleType("dataCollection.dataCollectionService")

    class _ImportOnlyService:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    service_mod.DataCollectionService = _ImportOnlyService
    sys.modules["dataCollection.dataCollectionService"] = service_mod
    return previous


def _install_yfinance_fake() -> dict[str, object]:
    previous = {"yfinance": sys.modules.get("yfinance", _MISSING)}
    if "yfinance" in sys.modules:
        return previous

    yf_mod = types.ModuleType("yfinance")
    yf_mod.Ticker = object

    class _DummyEquityQuery:
        def __init__(self, operator, operands):
            self.operator = operator
            self.operands = operands

    yf_mod.EquityQuery = _DummyEquityQuery
    sys.modules["yfinance"] = yf_mod
    return previous


_run_sync_previous_modules = _install_run_sync_import_fakes()
_yfinance_previous_module = _install_yfinance_fake()
try:
    run_sync = importlib.import_module("dataCollection.run_sync")

    from dataCollection.entities import Financial, FinancialStatement  # noqa: E402
    from dataCollection.services import statementFetcher as sf_module  # noqa: E402
    from dataCollection.services.mappingEngine import MappingEngine  # noqa: E402
    from dataCollection.services.statementFetcher import (  # noqa: E402
        ERROR_EMPTY_RESPONSE,
        ERROR_NETWORK,
        ERROR_OTHER,
        ERROR_RATE_LIMITED,
        FetchError,
        StatementFetcher,
    )
finally:
    _restore_modules(_run_sync_previous_modules)
    _restore_modules(_yfinance_previous_module)


def _rules_file(rules: dict) -> str:
    handle = tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False, encoding="utf-8")
    with handle:
        json.dump(rules, handle)
    return handle.name


class RunSyncRemainingCoverageTests(unittest.TestCase):
    def test_db_target_label_handles_missing_and_parsed_database_url(self):
        with patch.dict(run_sync.os.environ, {}, clear=True):
            self.assertEqual(run_sync._db_target_label(), "DATABASE_URL not set")

        with patch.dict(
            run_sync.os.environ,
            {"DATABASE_URL": "postgresql://user:pass@db.local:5433/riskdb?sslmode=require"},
            clear=True,
        ):
            self.assertEqual(run_sync._db_target_label(), "postgresql://db.local:5433/riskdb")

    def test_parse_year_list_accepts_comma_separated_tokens_and_rejects_invalid_values(self):
        self.assertEqual(run_sync._parse_year_list(["2020,", "2021,", "2022"]), [2020, 2021, 2022])

        with self.assertRaises(argparse.ArgumentTypeError) as ctx:
            run_sync._parse_year_list(["2020,bad"])

        self.assertIn("Invalid year list", str(ctx.exception))

    def test_sync_all_returns_failed_payload_when_service_raises(self):
        class BrokenService:
            async def sync_all_data(self):
                raise RuntimeError("boom")

        with patch.object(run_sync.logger, "exception"):
            result = asyncio.run(run_sync.sync_all(BrokenService()))

        self.assertEqual(result, {"status": "failed", "error": "boom"})

    def test_sync_all_logs_success_statistics_and_error_payloads(self):
        class ResultService:
            def __init__(self, payload):
                self.payload = payload

            async def sync_all_data(self):
                return self.payload

        success_payload = {
            "status": "success",
            "summary": {
                "stats": {
                    "countries_processed": 2,
                    "companies_fetched": 3,
                    "companies_failed": 1,
                    "statements_processed": 4,
                    "formulas_applied": 5,
                    "data_saved": 6,
                }
            },
        }
        with patch.object(run_sync.logger, "info") as info_mock, patch.object(run_sync.logger, "error") as error_mock:
            result = asyncio.run(run_sync.sync_all(ResultService(success_payload)))

        self.assertIs(result, success_payload)
        error_mock.assert_not_called()
        info_mock.assert_any_call("Statistics:")
        info_mock.assert_any_call("  Data saved: 6")

        error_payload = {"status": "error", "error": "upstream unavailable"}
        with patch.object(run_sync.logger, "info"), patch.object(run_sync.logger, "error") as error_mock:
            result = asyncio.run(run_sync.sync_all(ResultService(error_payload)))

        self.assertIs(result, error_payload)
        error_mock.assert_called_once_with("Error: upstream unavailable")

    def test_sync_country_omits_limit_when_none_and_passes_limit_when_set(self):
        class RecordingService:
            def __init__(self):
                self.calls = []

            def sync_country(self, country, **kwargs):
                self.calls.append((country, kwargs))
                return {
                    "status": "success",
                    "records_saved": 3,
                    "sync_metrics": {"companies_targeted": 1},
                    "message": "ok",
                }

        service = RecordingService()

        with patch.object(run_sync.logger, "info"):
            self.assertEqual(run_sync.sync_country(service, "Japan")["status"], "success")
            self.assertEqual(run_sync.sync_country(service, "Japan", limit=2)["status"], "success")
        self.assertEqual(service.calls, [("Japan", {}), ("Japan", {"limit": 2})])

    def test_sync_country_returns_failed_payload_when_service_raises(self):
        class BrokenService:
            def sync_country(self, country, **kwargs):
                raise ValueError(f"bad country: {country}")

        with patch.object(run_sync.logger, "exception"):
            result = run_sync.sync_country(BrokenService(), "Nowhere", limit=1)

        self.assertEqual(result, {"status": "failed", "error": "bad country: Nowhere"})

    def test_sync_country_logs_error_payload_from_service(self):
        class ErrorService:
            def sync_country(self, country, **kwargs):
                return {"status": "error", "error": f"{country} unavailable"}

        with patch.object(run_sync.logger, "info"), patch.object(run_sync.logger, "error") as error_mock:
            result = run_sync.sync_country(ErrorService(), "Japan")

        self.assertEqual(result, {"status": "error", "error": "Japan unavailable"})
        error_mock.assert_called_once_with("Error: Japan unavailable")

    def test_main_builds_service_with_cli_options_runs_country_sync_and_closes_session(self):
        fake_session = Mock(name="db_session")
        fake_service = Mock(name="service")

        with patch.object(run_sync.sys, "argv", [
            "run_sync.py",
            "sync-country",
            "Japan",
            "--year-list",
            "2020,",
            "2021",
            "--max-workers",
            "4",
            "--years",
            "9",
            "--batch-size",
            "25",
            "--init-db",
            "--limit",
            "2",
        ]), patch.object(run_sync, "SessionLocal", return_value=fake_session) as session_local, patch.object(
            run_sync, "init_db"
        ) as init_db, patch.object(
            run_sync, "DataCollectionService", return_value=fake_service
        ) as service_cls, patch.object(
            run_sync, "sync_country", return_value={"status": "success"}
        ) as sync_country:
            exit_code = run_sync.main()

        self.assertEqual(exit_code, 0)
        init_db.assert_called_once_with()
        session_local.assert_called_once_with()
        service_cls.assert_called_once_with(
            db_session=fake_session,
            max_workers=4,
            years=9,
            target_years=[2020, 2021],
            db_batch_size=25,
        )
        sync_country.assert_called_once_with(fake_service, "Japan", limit=2)
        fake_session.close.assert_called_once_with()

    def test_main_returns_one_when_no_command_is_supplied(self):
        with patch.object(run_sync.sys, "argv", ["run_sync.py"]), patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(run_sync.main(), 1)

    def test_main_sync_all_uses_defaults_without_init_and_returns_status_code(self):
        fake_session = Mock(name="db_session")
        fake_service = Mock(name="service")

        with patch.object(run_sync.sys, "argv", ["run_sync.py", "sync-all"]), patch.object(
            run_sync, "SessionLocal", return_value=fake_session
        ) as session_local, patch.object(run_sync, "init_db") as init_db, patch.object(
            run_sync, "DataCollectionService", return_value=fake_service
        ) as service_cls, patch.object(
            run_sync, "sync_all", new=AsyncMock(return_value={"status": "error"})
        ) as sync_all:
            exit_code = run_sync.main()

        self.assertEqual(exit_code, 1)
        init_db.assert_not_called()
        session_local.assert_called_once_with()
        service_cls.assert_called_once_with(
            db_session=fake_session,
            max_workers=6,
            years=6,
            target_years=None,
            db_batch_size=500,
        )
        sync_all.assert_awaited_once_with(fake_service)
        fake_session.close.assert_called_once_with()

    def test_main_unknown_command_branch_is_defensive(self):
        fake_session = Mock(name="db_session")
        parsed_args = types.SimpleNamespace(
            command="not-a-real-command",
            year_list=None,
            init_db=False,
            years=6,
            max_workers=6,
            batch_size=500,
        )

        with patch.object(run_sync.argparse.ArgumentParser, "parse_args", return_value=parsed_args), patch.object(
            run_sync, "SessionLocal", return_value=fake_session
        ), patch.object(run_sync, "DataCollectionService", return_value=Mock()), patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(run_sync.main(), 1)

    def test_main_returns_one_when_setup_raises(self):
        with patch.object(run_sync.sys, "argv", ["run_sync.py", "sync-country", "Japan"]), patch.object(
            run_sync, "SessionLocal", side_effect=RuntimeError("database offline")
        ), patch("sys.stderr", new_callable=io.StringIO) as stderr, patch("traceback.print_exc") as print_exc:
            self.assertEqual(run_sync.main(), 1)

        self.assertIn("database offline", stderr.getvalue())
        print_exc.assert_called_once_with()


class StatementFetcherRemainingCoverageTests(unittest.TestCase):
    def test_classify_exception_prefers_rate_limit_then_network_then_other(self):
        self.assertEqual(sf_module._classify_exception(RuntimeError("401 invalid crumb")), ERROR_RATE_LIMITED)
        self.assertEqual(sf_module._classify_exception(RuntimeError("ReadTimeout max retries")), ERROR_NETWORK)
        self.assertEqual(sf_module._classify_exception(RuntimeError("unexpected parse issue")), ERROR_OTHER)

    def test_df_to_long_normalizes_dates_trims_names_and_skips_bad_values(self):
        raw = pd.DataFrame(
            {
                "2024-12-31": {"Revenue": "100.5", "BadValue": "n/a", None: 1},
                pd.Timestamp("2023-12-31"): {"Revenue": 80, "BadValue": None, None: 2},
                "not-a-date": {"Revenue": 20},
            }
        )

        out = sf_module._df_to_long(raw, " AAPL ", " Apple Inc. ", "income_statement")

        self.assertEqual(len(out), 2)
        self.assertEqual(set(out["fiscal_year"]), {2023, 2024})
        self.assertEqual(out["stock_code"].unique().tolist(), ["AAPL"])
        self.assertEqual(out["stock_name"].unique().tolist(), ["Apple Inc."])
        self.assertEqual(out["item_name"].tolist(), ["Revenue", "Revenue"])
        self.assertEqual(out["item_value"].astype(float).tolist(), [100.5, 80.0])

    def test_normalize_date_returns_none_when_parser_raises(self):
        with patch.object(sf_module.pd, "to_datetime", side_effect=RuntimeError("parser failed")):
            self.assertIsNone(sf_module._normalize_date("2024-12-31"))

    def test_filter_target_years_returns_original_when_empty_or_no_targets(self):
        empty = pd.DataFrame(columns=["report_date"])
        rows = pd.DataFrame([{"stock_code": "AAA", "report_date": "2024-12-31"}])

        self.assertIs(sf_module._filter_target_years(empty, [2024]), empty)
        self.assertIs(sf_module._filter_target_years(rows, []), rows)

    def test_year_filters_keep_recent_years_per_symbol_and_explicit_target_years(self):
        rows = pd.DataFrame(
            [
                {"stock_code": "AAA", "report_date": "2021-12-31"},
                {"stock_code": "AAA", "report_date": "2022-12-31"},
                {"stock_code": "AAA", "report_date": "2023-12-31"},
                {"stock_code": "BBB", "report_date": "2020-12-31"},
                {"stock_code": "BBB", "report_date": "2024-12-31"},
            ]
        )

        recent = sf_module._filter_recent_years(rows, years=2)
        target = sf_module._filter_target_years(rows, target_years=[2020, 2023])

        self.assertEqual(recent["report_date"].tolist(), ["2022-12-31", "2023-12-31", "2020-12-31", "2024-12-31"])
        self.assertEqual(target["report_date"].tolist(), ["2023-12-31", "2020-12-31"])

    def test_apply_year_filter_prefers_target_years_when_configured(self):
        fetcher = StatementFetcher(target_years=[2024])
        rows = pd.DataFrame(
            [
                {"stock_code": "AAA", "report_date": "2023-12-31"},
                {"stock_code": "AAA", "report_date": "2024-12-31"},
            ]
        )

        filtered = fetcher._apply_year_filter(rows)

        self.assertEqual(filtered["report_date"].tolist(), ["2024-12-31"])

    def test_long_to_statements_by_year_uses_latest_date_and_float_items(self):
        rows = pd.DataFrame(
            [
                {
                    "report_date": "2024-01-31",
                    "fiscal_year": 2024,
                    "item_name": "cash",
                    "item_value": "10",
                },
                {
                    "report_date": "2024-12-31",
                    "fiscal_year": 2024,
                    "item_name": "debt",
                    "item_value": 4,
                },
            ]
        )

        statements = sf_module._long_to_statements_by_year(rows, "balance_sheet")

        self.assertEqual(set(statements), {2024})
        stmt = statements[2024]
        self.assertEqual(stmt.statement_type, "balance_sheet")
        self.assertEqual(stmt.report_date, "2024-12-31")
        self.assertEqual(stmt.items, {"cash": 10.0, "debt": 4.0})

    def test_fetch_yearly_returns_empty_for_unknown_kind_and_wraps_network_error(self):
        class FakeTicker:
            def get_cashflow(self, as_dict=True, freq="yearly"):
                raise TimeoutError("connection timeout")

        self.assertEqual(StatementFetcher._fetch_yearly(FakeTicker(), "unknown"), {})

        with self.assertRaises(FetchError) as ctx:
            StatementFetcher._fetch_yearly(FakeTicker(), "cashflow")

        self.assertEqual(ctx.exception.category, ERROR_NETWORK)
        self.assertIn("cashflow fetch failed", str(ctx.exception))

    def test_fetch_yearly_uses_income_statement_accessor(self):
        class FakeTicker:
            def __init__(self):
                self.call = None

            def get_income_stmt(self, as_dict=True, freq="yearly"):
                self.call = (as_dict, freq)
                return {"2024-12-31": {"Revenue": 10}}

        ticker = FakeTicker()

        self.assertEqual(
            StatementFetcher._fetch_yearly(ticker, "income_statement"),
            {"2024-12-31": {"Revenue": 10}},
        )
        self.assertEqual(ticker.call, (True, "yearly"))

    @patch("dataCollection.services.statementFetcher.time.sleep", return_value=None)
    def test_fetch_batch_returns_empty_without_executor_when_no_symbols(self, _sleep):
        fetcher = StatementFetcher(max_workers=3)

        self.assertEqual(fetcher.fetch_batch([]), {})

    @patch("dataCollection.services.statementFetcher.random.random", return_value=0.0)
    @patch("dataCollection.services.statementFetcher.time.sleep", return_value=None)
    def test_fetch_for_ticker_returns_fetch_error_on_final_retry(self, _sleep, _random):
        fetcher = StatementFetcher(retries=1, pause_base=0.0, pause_jitter=0.0)

        with patch("dataCollection.services.statementFetcher.yf.Ticker", return_value=object()), patch.object(
            StatementFetcher,
            "_fetch_yearly",
            side_effect=FetchError(ERROR_NETWORK, "temporary network failure"),
        ):
            bs, inc, cf, error = fetcher.fetch_for_ticker("AAPL", "Apple")

        self.assertEqual((bs, inc, cf), ({}, {}, {}))
        self.assertEqual(error, f"{ERROR_NETWORK}: temporary network failure")

    def test_fetch_for_ticker_reports_exhausted_when_retries_is_zero(self):
        fetcher = StatementFetcher(retries=0, pause_base=0.0, pause_jitter=0.0)

        self.assertEqual(
            fetcher.fetch_for_ticker("AAPL", "Apple"),
            ({}, {}, {}, f"{ERROR_OTHER}: All retries exhausted"),
        )

    def test_fetch_batch_records_empty_result_without_error(self):
        fetcher = StatementFetcher(max_workers=1)
        empty_result = ({}, {}, {}, None)

        with patch.object(fetcher, "fetch_for_ticker", return_value=empty_result), patch.object(sf_module.logger, "info"):
            result = fetcher.fetch_batch([("EMPTY", "Empty Corp.")])

        self.assertEqual(result, {"EMPTY": empty_result})

    def test_fetch_batch_records_empty_result_with_error(self):
        fetcher = StatementFetcher(max_workers=1)
        error_result = ({}, {}, {}, f"{ERROR_EMPTY_RESPONSE}: no statements")

        with patch.object(fetcher, "fetch_for_ticker", return_value=error_result), patch.object(sf_module.logger, "info"):
            result = fetcher.fetch_batch([("ERR", "Error Corp.")])

        self.assertEqual(result, {"ERR": error_result})

    @patch("dataCollection.services.statementFetcher.random.random", return_value=0.0)
    @patch("dataCollection.services.statementFetcher.time.sleep", return_value=None)
    def test_fetch_for_ticker_classifies_unexpected_ticker_error(self, _sleep, _random):
        fetcher = StatementFetcher(retries=1, pause_base=0.0, pause_jitter=0.0)

        with patch("dataCollection.services.statementFetcher.yf.Ticker", side_effect=RuntimeError("429 Too Many Requests")):
            bs, inc, cf, error = fetcher.fetch_for_ticker("AAPL", "Apple")

        self.assertEqual((bs, inc, cf), ({}, {}, {}))
        self.assertTrue(error.startswith(f"{ERROR_RATE_LIMITED}:"))


class MappingEngineRemainingCoverageTests(unittest.TestCase):
    def test_find_mapping_rules_discovers_checked_in_config_file(self):
        path = MappingEngine._find_mapping_rules()

        self.assertTrue(path.endswith("dataCollection/config/financial_mapping_rules.json"))
        self.assertTrue(Path(path).exists())

    def test_default_constructor_uses_auto_discovered_mapping_rules(self):
        engine = MappingEngine()

        self.assertIn("balance_sheet", engine.mapping_rules)

    def test_load_mapping_rules_raises_for_missing_path_and_unknown_statement_returns_empty_rules(self):
        with self.assertRaises(FileNotFoundError):
            MappingEngine._load_mapping_rules("/tmp/definitely_missing_financial_rules.json")

        path = _rules_file({"balance_sheet": {"rule_list": []}})
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        engine = MappingEngine(path)

        self.assertEqual(engine.get_statement_rules("income_statement"), {})

    def test_find_mapping_rules_raises_when_candidates_are_absent(self):
        with patch("dataCollection.services.mappingEngine.Path.exists", return_value=False):
            with self.assertRaises(FileNotFoundError) as ctx:
                MappingEngine._find_mapping_rules()

        self.assertIn("financial_mapping_rules.json not found", str(ctx.exception))

    def test_apply_formulas_uses_later_option_when_first_option_dependencies_are_missing(self):
        path = _rules_file(
            {
                "income_statement": {
                    "rule_list": [
                        {
                            "target": "operating_gap",
                            "options": [
                                {
                                    "dependencies": ["missing"],
                                    "python_expr": "c['missing'] + 1",
                                },
                                {
                                    "dependencies": ["revenue", "expense"],
                                    "python_expr": "ABS(c['revenue'] - c['expense'])",
                                },
                            ],
                        }
                    ]
                }
            }
        )
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        engine = MappingEngine(path)
        stmt = FinancialStatement(
            statement_type="income_statement",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"revenue": 10.0, "expense": 13.5},
        )

        updated, applied = engine.apply_formulas(stmt)

        self.assertEqual(updated.items["operating_gap"], 3.5)
        self.assertEqual(applied, [
            {
                "target": "operating_gap",
                "dependencies": ["revenue", "expense"],
                "formula": "ABS(c['revenue'] - c['expense'])",
            }
        ])

    def test_apply_formulas_skips_bad_rules_and_non_numeric_results(self):
        path = _rules_file(
            {
                "balance_sheet": {
                    "rule_list": [
                        {"options": [{"dependencies": ["cash"], "python_expr": "c['cash']"}]},
                        {"target": "bad_no_expr", "options": [{"dependencies": ["cash"]}]},
                        {
                            "target": "bad_non_numeric",
                            "options": [{"dependencies": ["cash"], "python_expr": "'not numeric'"}],
                        },
                    ]
                }
            }
        )
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        engine = MappingEngine(path)
        stmt = FinancialStatement(
            statement_type="balance_sheet",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"cash": 7.0},
        )

        updated, applied = engine.apply_formulas(stmt)

        self.assertEqual(applied, [])
        self.assertNotIn("bad_no_expr", updated.items)
        self.assertNotIn("bad_non_numeric", updated.items)

    def test_apply_formulas_continues_when_formula_evaluation_raises(self):
        path = _rules_file(
            {
                "balance_sheet": {
                    "rule_list": [
                        {
                            "target": "derived",
                            "options": [{"dependencies": ["cash"], "python_expr": "c['cash']"}],
                        }
                    ]
                }
            }
        )
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        engine = MappingEngine(path)
        stmt = FinancialStatement(
            statement_type="balance_sheet",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"cash": 7.0},
        )

        with patch.object(engine, "_eval_formula", side_effect=RuntimeError("bad formula")):
            updated, applied = engine.apply_formulas(stmt)

        self.assertIs(updated, stmt)
        self.assertEqual(applied, [])
        self.assertNotIn("derived", updated.items)

    def test_eval_formula_allows_abs_but_blocks_builtins(self):
        self.assertEqual(MappingEngine._eval_formula("abs(c['x'])", {"x": -2.0}), 2.0)
        self.assertIsNone(MappingEngine._eval_formula("__import__('os').getcwd()", {}))

    def test_apply_all_rules_counts_only_present_statements(self):
        path = _rules_file(
            {
                "balance_sheet": {
                    "rule_list": [
                        {
                            "target": "equity",
                            "options": [
                                {
                                    "dependencies": ["assets", "liabilities"],
                                    "python_expr": "c['assets'] - c['liabilities']",
                                }
                            ],
                        }
                    ]
                },
                "cash_flow": {
                    "rule_list": [
                        {
                            "target": "free_cash_flow",
                            "options": [
                                {
                                    "dependencies": ["operating_cash_flow", "capital_expenditure"],
                                    "python_expr": "c['operating_cash_flow'] + c['capital_expenditure']",
                                }
                            ],
                        }
                    ]
                },
            }
        )
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))
        engine = MappingEngine(path)
        financial = Financial(
            stock_code="AAPL",
            stock_name="Apple",
            country="United States",
            fiscal_year=2024,
            balance_sheet=FinancialStatement(
                statement_type="balance_sheet",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"assets": 100.0, "liabilities": 35.0},
            ),
            cashflow=FinancialStatement(
                statement_type="cashflow",
                report_date="2024-12-31",
                fiscal_year=2024,
                items={"operating_cash_flow": 20.0, "capital_expenditure": -8.0},
            ),
        )

        updated, stats = engine.apply_all_rules(financial)

        self.assertEqual(stats, {"formulas_applied": 2, "statements_processed": 2})
        self.assertEqual(updated.balance_sheet.items["equity"], 65.0)
        self.assertEqual(updated.cashflow.items["free_cash_flow"], 12.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
