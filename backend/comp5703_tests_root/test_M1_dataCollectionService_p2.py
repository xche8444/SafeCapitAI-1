"""P2 tests for DataCollectionService end-to-end orchestration."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# Provide lightweight fallback modules for isolated unit test environments.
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
    class _DummyEquityQuery:
        def __init__(self, operator, operands):
            self.operator = operator
            self.operands = operands

    sys.modules["yfinance"] = types.SimpleNamespace(
        Ticker=object,
        EquityQuery=_DummyEquityQuery,
        screen=lambda *args, **kwargs: {},
    )

from dataCollection.entities import FinancialStatement  # noqa: E402
from dataCollection.dataCollectionService import DataCollectionService  # noqa: E402


class _DummyDBSession:
    def __init__(self):
        self.commit_called = 0

    def commit(self):
        self.commit_called += 1


class _FakeConnector:
    def __init__(self, df):
        self.df = df

    def fetch_country_symbols(self, country):
        return self.df, len(self.df)


class _FakeFetcher:
    def __init__(self, target_years, result_map):
        self.target_years = target_years
        self.result_map = result_map

    def fetch_batch(self, symbols_list):
        return {symbol: self.result_map[symbol] for symbol, _name in symbols_list}


class _FakeNormalizer:
    def __init__(self, trace):
        self.trace = trace

    def normalize_all(self, financials):
        self.trace.append("normalize")
        return financials


class _FakeTransformer:
    def __init__(self, trace):
        self.trace = trace

    def transform_financials(self, financials):
        self.trace.append("transform")
        return financials


class _FakeMappingEngine:
    def __init__(self, trace):
        self.trace = trace

    def apply_all_to_batch(self, financials):
        self.trace.append("mapping")
        return financials, {"total_formulas_applied": 0}


class _FakeRepository:
    def __init__(self, trace):
        self.trace = trace
        self.saved_inputs = []
        self.upsert_calls = []
        self.clear_calls = []

    def get_fully_synced_stock_codes(self, country, years):
        return set()

    def upsert_missing_status(self, **kwargs):
        self.upsert_calls.append(kwargs)

    def clear_missing_status(self, country, year, stock_code):
        self.clear_calls.append((country, year, stock_code))

    def save_batch_filings(self, financials, batch_size=500):
        self.trace.append("save")
        self.saved_inputs.append((financials, batch_size))
        return [object() for _ in financials]


class DataCollectionServiceP2Tests(unittest.TestCase):
    def test_sync_country_end_to_end_pipeline_order_and_metrics(self):
        db = _DummyDBSession()
        svc = DataCollectionService(db_session=db, mapping_rules_path="dataCollection/config/financial_mapping_rules.json")

        trace = []
        df = pd.DataFrame(
            [
                {"symbol": "AAPL", "long_name": "Apple Inc.", "short_name": "Apple"},
                {"symbol": "MSFT", "long_name": "Microsoft Corp.", "short_name": "Microsoft"},
            ]
        )
        year_stmt = FinancialStatement(
            statement_type="balance_sheet",
            report_date="2024-12-31",
            fiscal_year=2024,
            items={"total_assets": 1.0},
        )
        fetch_result = {
            "AAPL": ({2024: year_stmt}, {}, {}, None),
            "MSFT": ({}, {}, {}, "empty_response: no data"),
        }

        repo = _FakeRepository(trace)
        svc.connector = _FakeConnector(df)
        svc.fetcher = _FakeFetcher(target_years=None, result_map=fetch_result)
        svc.normalizer = _FakeNormalizer(trace)
        svc.transformer = _FakeTransformer(trace)
        svc.mapping_engine = _FakeMappingEngine(trace)
        svc.repository = repo

        out = svc.sync_country("United States")

        self.assertEqual(out["status"], "success")
        self.assertEqual(out["records_saved"], 1)
        self.assertEqual(trace, ["normalize", "transform", "mapping", "save"])
        self.assertEqual(out["sync_metrics"]["companies_targeted"], 2)
        self.assertEqual(out["sync_metrics"]["companies_with_data"], 1)
        self.assertEqual(out["sync_metrics"]["companies_no_data"], 1)
        self.assertEqual(db.commit_called, 1)

    def test_sync_country_single_target_year_updates_missing_status(self):
        db = _DummyDBSession()
        svc = DataCollectionService(db_session=db, mapping_rules_path="dataCollection/config/financial_mapping_rules.json")

        trace = []
        df = pd.DataFrame(
            [{"symbol": "AAPL", "long_name": "Apple Inc.", "short_name": "Apple"}]
        )
        # No data returned for AAPL; should upsert missing status in single-year mode.
        fetch_result = {"AAPL": ({}, {}, {}, "network_error: timeout")}

        repo = _FakeRepository(trace)
        svc.connector = _FakeConnector(df)
        svc.fetcher = _FakeFetcher(target_years=[2024], result_map=fetch_result)
        svc.normalizer = _FakeNormalizer(trace)
        svc.transformer = _FakeTransformer(trace)
        svc.mapping_engine = _FakeMappingEngine(trace)
        svc.repository = repo

        out = svc.sync_country("United States")

        self.assertEqual(out["status"], "success")
        self.assertEqual(out["records_saved"], 0)
        self.assertEqual(len(repo.upsert_calls), 1)
        call = repo.upsert_calls[0]
        self.assertEqual(call["country"], "United States")
        self.assertEqual(call["fiscal_year"], 2024)
        self.assertEqual(call["stock_code"], "AAPL")
        self.assertEqual(call["error_category"], "network_error")


if __name__ == "__main__":
    unittest.main(verbosity=2)
