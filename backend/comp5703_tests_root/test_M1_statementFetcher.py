"""P0 tests for statementFetcher: retry, error classification, and batch behavior."""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Allow tests to run even when yfinance is unavailable in local env.
try:
    import yfinance  # type: ignore # noqa: F401
except ModuleNotFoundError:
    class _DummyEquityQuery:
        _OP_MAP = {
            "eq": "EQ",
            "and": "AND",
            "btwn": "BTWN",
            "gte": "GTE",
        }

        def __init__(self, operator, operands):
            self.operator = str(operator).lower()
            self.operands = operands

        def to_dict(self):
            converted = []
            for item in self.operands:
                if hasattr(item, "to_dict"):
                    converted.append(item.to_dict())
                else:
                    converted.append(item)
            return {
                "operator": self._OP_MAP.get(self.operator, self.operator.upper()),
                "operands": converted,
            }

    sys.modules["yfinance"] = types.SimpleNamespace(Ticker=object, EquityQuery=_DummyEquityQuery)

from dataCollection.services import statementFetcher as sf_module  # noqa: E402
from dataCollection.services.statementFetcher import (  # noqa: E402
    ERROR_EMPTY_RESPONSE,
    ERROR_NETWORK,
    ERROR_RATE_LIMITED,
    FetchError,
    StatementFetcher,
)


class StatementFetcherP0Tests(unittest.TestCase):

    @patch("dataCollection.services.statementFetcher.random.random", return_value=0.0)
    @patch("dataCollection.services.statementFetcher.time.sleep", return_value=None)
    def test_fetch_for_ticker_retries_then_succeeds(self, _sleep_mock, _random_mock):
        fetcher = StatementFetcher(retries=3, pause_base=0.0, pause_jitter=0.0)

        calls = {"count": 0}

        def fake_fetch_yearly(_ticker_obj, kind):
            if kind == "balance_sheet":
                calls["count"] += 1
                if calls["count"] == 1:
                    raise FetchError(ERROR_NETWORK, "balance_sheet fetch failed: timeout")
            return {"2024-12-31": {"TotalRevenue": 100.0}}

        with patch.object(StatementFetcher, "_fetch_yearly", side_effect=fake_fetch_yearly), patch(
            "dataCollection.services.statementFetcher.yf.Ticker", return_value=object()
        ):
            bs, inc, cf, error = fetcher.fetch_for_ticker("AAPL", "Apple")

        self.assertIsNone(error)
        self.assertIn(2024, bs)
        self.assertIn(2024, inc)
        self.assertIn(2024, cf)
        self.assertEqual(calls["count"], 2, "balance_sheet should be retried once")

    @patch("dataCollection.services.statementFetcher.random.random", return_value=0.0)
    @patch("dataCollection.services.statementFetcher.time.sleep", return_value=None)
    def test_fetch_for_ticker_returns_empty_response_after_retries(self, _sleep_mock, _random_mock):
        fetcher = StatementFetcher(retries=2, pause_base=0.0, pause_jitter=0.0)

        with patch.object(StatementFetcher, "_fetch_yearly", return_value={}), patch(
            "dataCollection.services.statementFetcher.yf.Ticker", return_value=object()
        ):
            bs, inc, cf, error = fetcher.fetch_for_ticker("MSFT", "Microsoft")

        self.assertEqual(bs, {})
        self.assertEqual(inc, {})
        self.assertEqual(cf, {})
        self.assertIsNotNone(error)
        self.assertTrue(error.startswith(f"{ERROR_EMPTY_RESPONSE}:"))

    def test_fetch_yearly_wraps_rate_limit_error(self):
        class FakeTicker:
            def get_balance_sheet(self, as_dict=True, freq="yearly"):
                raise RuntimeError("429 Too Many Requests")

        with self.assertRaises(FetchError) as ctx:
            StatementFetcher._fetch_yearly(FakeTicker(), "balance_sheet")

        self.assertEqual(ctx.exception.category, ERROR_RATE_LIMITED)
        self.assertIn("balance_sheet fetch failed", str(ctx.exception))

    @patch("dataCollection.services.statementFetcher.time.sleep", return_value=None)
    def test_fetch_batch_collects_success_and_classified_errors(self, _sleep_mock):
        class ControlledFetcher(StatementFetcher):
            def fetch_for_ticker(self, ticker, company_name):  # type: ignore[override]
                if ticker == "ERR":
                    raise RuntimeError("ReadTimeout while requesting upstream")
                statement = sf_module.FinancialStatement(
                    statement_type="balance_sheet",
                    report_date="2024-12-31",
                    fiscal_year=2024,
                    items={"total_revenue": 100.0},
                )
                return ({2024: statement}, {}, {}, None)

        fetcher = ControlledFetcher(max_workers=2)
        symbols = [("OK1", "Company1"), ("ERR", "CompanyErr"), ("OK2", "Company2")]

        results = fetcher.fetch_batch(symbols)

        self.assertEqual(set(results.keys()), {"OK1", "OK2", "ERR"})
        self.assertIsNone(results["OK1"][3])
        self.assertIsNone(results["OK2"][3])
        self.assertTrue(results["ERR"][3].startswith(f"{ERROR_NETWORK}:"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
