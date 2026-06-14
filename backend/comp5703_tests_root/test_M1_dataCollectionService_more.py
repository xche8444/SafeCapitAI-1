"""Focused branch coverage for DataCollectionService orchestration."""

from __future__ import annotations

import asyncio
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# Provide lightweight fallbacks for dependencies that are not part of these unit tests.
if "app.orchestration.events" not in sys.modules:
    app_mod = types.ModuleType("app")
    orch_mod = types.ModuleType("app.orchestration")
    events_mod = types.ModuleType("app.orchestration.events")

    class _DummyEventPublisher:
        @staticmethod
        def publish_m2_update(**_kwargs):
            return None

        @staticmethod
        def publish_m2_batch_completed(**_kwargs):
            return None

    events_mod.EventPublisher = _DummyEventPublisher
    app_mod.orchestration = orch_mod
    orch_mod.events = events_mod
    sys.modules["app"] = app_mod
    sys.modules["app.orchestration"] = orch_mod
    sys.modules["app.orchestration.events"] = events_mod

if "yfinance" not in sys.modules:
    yf_mod = types.ModuleType("yfinance")

    class _DummyEquityQuery:
        def __init__(self, operator, operands):
            self.operator = operator
            self.operands = operands

    yf_mod.Ticker = object
    yf_mod.EquityQuery = _DummyEquityQuery
    yf_mod.screen = lambda *args, **kwargs: {}
    sys.modules["yfinance"] = yf_mod

from dataCollection import dataCollectionService as svc_module  # noqa: E402
from dataCollection.dataCollectionService import DataCollectionService  # noqa: E402
from dataCollection.entities import FinancialStatement  # noqa: E402


class _DummyDBSession:
    def __init__(self):
        self.commit_called = 0

    def commit(self):
        self.commit_called += 1


class _AllCountriesConnector:
    def __init__(self, df):
        self.df = df

    def fetch_all_countries(self):
        return self.df


class _CountryConnector:
    def __init__(self, df):
        self.df = df
        self.requests = []

    def fetch_country_symbols(self, country):
        self.requests.append(country)
        return self.df, len(self.df)


class _FakeFetcher:
    def __init__(self, result_map=None, target_years=None):
        self.result_map = result_map or {}
        self.target_years = target_years
        self.calls = []

    def fetch_batch(self, symbols_list):
        self.calls.append(list(symbols_list))
        return {symbol: self.result_map[symbol] for symbol, _name in symbols_list}


class _TraceNormalizer:
    def __init__(self, trace, *, exc=None):
        self.trace = trace
        self.exc = exc

    def normalize_all(self, financials):
        self.trace.append(("normalize", len(financials)))
        if self.exc:
            raise self.exc
        return financials


class _TraceTransformer:
    def __init__(self, trace):
        self.trace = trace

    def transform_financials(self, financials):
        self.trace.append(("transform", len(financials)))
        return financials


class _TraceMappingEngine:
    def __init__(self, trace, formulas_applied=0):
        self.trace = trace
        self.formulas_applied = formulas_applied

    def apply_all_to_batch(self, financials):
        self.trace.append(("mapping", len(financials)))
        return financials, {"total_formulas_applied": self.formulas_applied}


class _FakeRepository:
    def __init__(self, trace=None, existing_codes=None):
        self.trace = trace if trace is not None else []
        self.existing_codes = existing_codes or set()
        self.saved_inputs = []
        self.upsert_calls = []
        self.clear_calls = []
        self.get_synced_calls = []

    def get_fully_synced_stock_codes(self, country, years):
        self.get_synced_calls.append((country, list(years)))
        return set(self.existing_codes)

    def upsert_missing_status(self, **kwargs):
        self.upsert_calls.append(kwargs)

    def clear_missing_status(self, country, fiscal_year, stock_code):
        self.clear_calls.append((country, fiscal_year, stock_code))

    def save_batch_filings(self, financials, batch_size=500):
        self.trace.append(("save", len(financials), batch_size))
        self.saved_inputs.append((list(financials), batch_size))
        return [object() for _ in financials]


def _statement(statement_type="balance_sheet", year=2024, items=None):
    return FinancialStatement(
        statement_type=statement_type,
        report_date=f"{year}-12-31",
        fiscal_year=year,
        items=items or {"total_assets": 1.0},
    )


def _make_service(db=None, batch_size=13):
    service = DataCollectionService.__new__(DataCollectionService)
    service.db = db or _DummyDBSession()
    service.db_batch_size = batch_size
    service.progress = svc_module.SyncProgress()
    return service


class DataCollectionServiceMoreTests(unittest.TestCase):
    def test_error_category_handles_blank_and_prefixed_errors(self):
        self.assertIsNone(svc_module._error_category(None))
        self.assertIsNone(svc_module._error_category(""))
        self.assertIsNone(svc_module._error_category(" : missing head"))
        self.assertEqual(svc_module._error_category(" RATE_LIMITED : throttled"), "rate_limited")

    def test_sync_all_data_empty_listing_returns_error_summary(self):
        service = _make_service()
        service.connector = _AllCountriesConnector(pd.DataFrame())

        result = asyncio.run(service.sync_all_data())

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["error"], "No data fetched from Yahoo Finance")
        self.assertIsNotNone(result["summary"]["end_time"])
        self.assertEqual(result["summary"]["stats"]["countries_processed"], 0)

    def test_sync_all_data_orchestrates_countries_and_ignores_publish_failure(self):
        db = _DummyDBSession()
        service = _make_service(db=db, batch_size=7)
        trace = []
        listing = pd.DataFrame(
            [
                {
                    "country": "United States",
                    "symbol": "AAA",
                    "long_name": None,
                    "short_name": "Alpha",
                },
                {
                    "country": "United States",
                    "symbol": "ERR",
                    "long_name": "No Data Inc.",
                    "short_name": "No Data",
                },
                {
                    "country": "Canada",
                    "symbol": "BBB",
                    "long_name": "Beta Corp.",
                    "short_name": "Beta",
                },
            ]
        )
        fetcher = _FakeFetcher(
            {
                "AAA": ({2024: _statement("balance_sheet", 2024)}, {}, {}, None),
                "ERR": ({}, {}, {}, "empty_response: no rows"),
                "BBB": (
                    {},
                    {2023: _statement("income_statement", 2023, {"revenue": 2.0})},
                    {},
                    "network_error: partial data survived",
                ),
            }
        )
        repository = _FakeRepository(trace)
        service.connector = _AllCountriesConnector(listing)
        service.fetcher = fetcher
        service.normalizer = _TraceNormalizer(trace)
        service.transformer = _TraceTransformer(trace)
        service.mapping_engine = _TraceMappingEngine(trace, formulas_applied=3)
        service.repository = repository

        with patch.object(
            svc_module.EventPublisher,
            "publish_m2_batch_completed",
            side_effect=RuntimeError("event bus unavailable"),
        ) as publish_mock:
            result = asyncio.run(service.sync_all_data())

        self.assertEqual(result["status"], "success")
        self.assertEqual(trace, [("normalize", 2), ("transform", 2), ("mapping", 2), ("save", 2, 7)])
        self.assertEqual(len(repository.saved_inputs[0][0]), 2)
        self.assertEqual(repository.saved_inputs[0][0][0].stock_name, "Alpha")
        self.assertEqual(fetcher.calls[0], [("AAA", "Alpha"), ("ERR", "No Data Inc.")])
        self.assertEqual(fetcher.calls[1], [("BBB", "Beta Corp.")])
        stats = result["summary"]["stats"]
        self.assertEqual(stats["countries_processed"], 2)
        self.assertEqual(stats["companies_fetched"], 3)
        self.assertEqual(stats["companies_failed"], 1)
        self.assertEqual(stats["statements_processed"], 2)
        self.assertEqual(stats["normalized_items"], 2)
        self.assertEqual(stats["formulas_applied"], 3)
        self.assertEqual(stats["data_saved"], 2)
        publish_mock.assert_called_once()

    def test_sync_country_incremental_all_existing_returns_noop_success(self):
        db = _DummyDBSession()
        service = _make_service(db=db)
        listing = pd.DataFrame(
            [
                {"symbol": "AAPL", "long_name": "Apple Inc.", "short_name": "Apple"},
                {"symbol": "MSFT", "long_name": "Microsoft Corp.", "short_name": "Microsoft"},
            ]
        )
        fetcher = _FakeFetcher(target_years=[2023, 2024])
        repository = _FakeRepository(existing_codes={"AAPL", "MSFT"})
        service.connector = _CountryConnector(listing)
        service.fetcher = fetcher
        service.repository = repository

        result = service.sync_country("United States")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["records_saved"], 0)
        self.assertEqual(result["message"], "No new companies to sync for selected years.")
        self.assertEqual(result["sync_metrics"]["total_symbols_discovered"], 2)
        self.assertEqual(result["sync_metrics"]["skipped_existing"], 2)
        self.assertEqual(result["sync_metrics"]["companies_targeted"], 0)
        self.assertEqual(fetcher.calls, [])
        self.assertEqual(db.commit_called, 0)

    def test_sync_country_single_year_marks_partial_and_clears_complete(self):
        db = _DummyDBSession()
        service = _make_service(db=db, batch_size=5)
        trace = []
        listing = pd.DataFrame(
            [
                {"symbol": "PART", "long_name": "Partial Ltd.", "short_name": "Partial"},
                {"symbol": "FULL", "long_name": "Complete Ltd.", "short_name": "Complete"},
            ]
        )
        bs = _statement("balance_sheet", 2024)
        inc = _statement("income_statement", 2024, {"revenue": 3.0})
        cf = _statement("cashflow", 2024, {"operating_cash_flow": 4.0})
        service.connector = _CountryConnector(listing)
        service.fetcher = _FakeFetcher(
            {
                "PART": ({2024: bs}, {}, {}, None),
                "FULL": ({2024: bs}, {2024: inc}, {2024: cf}, None),
            },
            target_years=[2024],
        )
        repository = _FakeRepository(trace)
        service.repository = repository
        service.normalizer = _TraceNormalizer(trace)
        service.transformer = _TraceTransformer(trace)
        service.mapping_engine = _TraceMappingEngine(trace)

        with patch.object(svc_module.EventPublisher, "publish_m2_update") as publish_mock:
            result = service.sync_country("United States")

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["records_saved"], 2)
        self.assertEqual(result["sync_metrics"]["companies_with_data"], 2)
        self.assertEqual(result["sync_metrics"]["companies_no_data"], 0)
        self.assertEqual(repository.clear_calls, [("United States", 2024, "FULL")])
        self.assertEqual(len(repository.upsert_calls), 1)
        partial = repository.upsert_calls[0]
        self.assertEqual(partial["stock_code"], "PART")
        self.assertFalse(partial["balance_sheet_missing"])
        self.assertTrue(partial["income_statement_missing"])
        self.assertTrue(partial["cash_flow_missing"])
        self.assertEqual(partial["error_category"], "partial_missing")
        self.assertEqual(trace, [("normalize", 2), ("transform", 2), ("mapping", 2), ("save", 2, 5)])
        self.assertEqual(db.commit_called, 1)
        publish_mock.assert_called_once_with(
            country="United States",
            metadata={"records_saved": 2, "companies_updated": 2},
        )

    def test_sync_country_respects_limit_and_ignores_publish_failure(self):
        db = _DummyDBSession()
        service = _make_service(db=db, batch_size=3)
        trace = []
        listing = pd.DataFrame(
            [
                {"symbol": "AAPL", "long_name": "Apple Inc.", "short_name": "Apple"},
                {"symbol": "MSFT", "long_name": "Microsoft Corp.", "short_name": "Microsoft"},
            ]
        )
        service.connector = _CountryConnector(listing)
        service.fetcher = _FakeFetcher(
            {"AAPL": ({2024: _statement("balance_sheet", 2024)}, {}, {}, None)}
        )
        service.repository = _FakeRepository(trace)
        service.normalizer = _TraceNormalizer(trace)
        service.transformer = _TraceTransformer(trace)
        service.mapping_engine = _TraceMappingEngine(trace)

        with patch.object(
            svc_module.EventPublisher,
            "publish_m2_update",
            side_effect=RuntimeError("event bus unavailable"),
        ) as publish_mock, patch.object(svc_module.logger, "warning") as warning_mock:
            result = service.sync_country("United States", limit=1)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["records_saved"], 1)
        self.assertEqual(result["sync_metrics"]["total_symbols_discovered"], 2)
        self.assertEqual(result["sync_metrics"]["companies_targeted"], 1)
        self.assertEqual(service.fetcher.calls, [[("AAPL", "Apple Inc.")]])
        self.assertEqual(trace, [("normalize", 1), ("transform", 1), ("mapping", 1), ("save", 1, 3)])
        self.assertEqual(db.commit_called, 1)
        publish_mock.assert_called_once()
        warning_mock.assert_called_once()

    def test_sync_country_empty_listing_returns_error_without_fetching(self):
        service = _make_service()
        fetcher = _FakeFetcher()
        service.connector = _CountryConnector(pd.DataFrame())
        service.fetcher = fetcher

        result = service.sync_country("Neverland")

        self.assertEqual(result, {"status": "error", "error": "No symbols found for Neverland"})
        self.assertEqual(fetcher.calls, [])

    def test_sync_country_pipeline_exception_returns_error(self):
        service = _make_service()
        trace = []
        listing = pd.DataFrame(
            [{"symbol": "AAPL", "long_name": "Apple Inc.", "short_name": "Apple"}]
        )
        service.connector = _CountryConnector(listing)
        service.fetcher = _FakeFetcher(
            {"AAPL": ({2024: _statement("balance_sheet", 2024)}, {}, {}, None)},
            target_years=None,
        )
        service.repository = _FakeRepository(trace)
        service.normalizer = _TraceNormalizer(trace, exc=RuntimeError("normalizer failed"))
        service.transformer = _TraceTransformer(trace)
        service.mapping_engine = _TraceMappingEngine(trace)

        result = service.sync_country("United States")

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["country"], "United States")
        self.assertEqual(result["error"], "normalizer failed")
        self.assertIsNotNone(service.progress.end_time)


if __name__ == "__main__":
    unittest.main(verbosity=2)
