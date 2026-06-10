from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dataCollection.services import dataSourceConnector as dsc_module  # noqa: E402
from dataCollection.services.dataSourceConnector import (  # noqa: E402
    DataSourceConnector,
    MAX_RETRIES,
    PAGE_SIZE,
)


class RemainingCoverageTests(unittest.TestCase):
    def test_unknown_country_raises_value_error(self):
        conn = DataSourceConnector(country_to_region={"Australia": "au"})

        with self.assertRaises(ValueError) as ctx:
            conn.fetch_country_symbols("Atlantis")

        self.assertIn("Country 'Atlantis' not in mapping", str(ctx.exception))
        self.assertIn("Australia", str(ctx.exception))

    def test_fetch_all_countries_combines_success_and_ignores_exception(self):
        class MixedConnector(DataSourceConnector):
            def __init__(self):
                super().__init__(
                    country_to_region={"B Country": "bb", "A Country": "aa"}
                )

            def fetch_country_symbols(self, country):  # type: ignore[override]
                if country == "B Country":
                    raise RuntimeError("boom")
                df = pd.DataFrame(
                    [
                        {"country": country, "symbol": "AAA", "region_code": "aa"},
                        {"country": country, "symbol": "AAA", "region_code": "aa"},
                    ]
                )
                return df, len(df)

        combined = MixedConnector().fetch_all_countries()

        self.assertEqual(len(combined), 1)
        self.assertEqual(combined.loc[0, "country"], "A Country")
        self.assertEqual(combined.loc[0, "symbol"], "AAA")

    def test_fetch_all_countries_returns_empty_frame_when_all_fail(self):
        class FailingConnector(DataSourceConnector):
            def __init__(self):
                super().__init__(country_to_region={"A Country": "aa"})

            def fetch_country_symbols(self, country):  # type: ignore[override]
                raise RuntimeError("no data")

        combined = FailingConnector().fetch_all_countries()

        self.assertTrue(combined.empty)

    def test_partition_marketcap_stops_at_safety_cap(self):
        class SaturatedPartitionConnector(DataSourceConnector):
            def __init__(self):
                super().__init__(
                    country_to_region={"United States": "us"},
                    marketcap_edges=[0, None],
                    saturation_threshold=1,
                )
                self.calls = 0

            def _offset_paginate(self, query, *, tag, sort_asc):  # type: ignore[override]
                self.calls += 1
                return ([{"symbol": f"S{self.calls}"}], self.saturation_threshold)

        conn = SaturatedPartitionConnector()
        rows = []
        seen = set()

        with patch.object(dsc_module, "MAX_BUCKETS_PER_COUNTRY", 3):
            conn._partition_by_marketcap("United States", "us", rows, seen)

        self.assertEqual(conn.calls, 3)
        self.assertEqual(len(rows), 3)
        self.assertEqual(seen, {"S1", "S2", "S3"})

    def test_offset_paginate_stops_on_repeated_page_signature(self):
        class RepeatingPageConnector(DataSourceConnector):
            def __init__(self):
                super().__init__(country_to_region={"United States": "us"})
                self.offsets = []

            def _run_screen(self, query, offset, size=PAGE_SIZE, sort_asc=True):  # type: ignore[override]
                self.offsets.append(offset)
                return {
                    "quotes": [{"symbol": "A"}, {"symbol": "B"}],
                    "total": 100,
                }

        conn = RepeatingPageConnector()

        with patch.object(dsc_module.time, "sleep", return_value=None):
            rows, total = conn._offset_paginate(
                object(), tag="repeat-test", sort_asc=True
            )

        self.assertEqual(total, 100)
        self.assertEqual([item["symbol"] for item in rows], ["A", "B"])
        self.assertEqual(conn.offsets, [0, 2])

    def test_offset_paginate_stops_at_hard_pagination_safeguard(self):
        class LongPaginationConnector(DataSourceConnector):
            def __init__(self):
                super().__init__(
                    country_to_region={"United States": "us"},
                    saturation_threshold=1,
                )
                self.offsets = []

            def _run_screen(self, query, offset, size=PAGE_SIZE, sort_asc=True):  # type: ignore[override]
                self.offsets.append(offset)
                page = [
                    {"symbol": f"S{offset + i:04d}"}
                    for i in range(size)
                ]
                return {"quotes": page, "total": 1000000}

        conn = LongPaginationConnector()

        with patch.object(dsc_module.time, "sleep", return_value=None):
            rows, total = conn._offset_paginate(
                object(), tag="hard-stop-test", sort_asc=True
            )

        self.assertEqual(total, 1000000)
        self.assertEqual(len(rows), PAGE_SIZE * 2)
        self.assertEqual(conn.offsets, [0, PAGE_SIZE])

    def test_run_screen_retries_then_succeeds(self):
        failures = [TimeoutError("temporary")]

        def fake_screen(*args, **kwargs):
            if failures:
                raise failures.pop()
            return {"quotes": [{"symbol": "OK"}], "total": 1}

        with patch.object(dsc_module.yf, "screen", side_effect=fake_screen) as screen:
            with patch.object(dsc_module.time, "sleep", return_value=None) as sleep:
                response = DataSourceConnector._run_screen(
                    object(), offset=25, size=10, sort_asc=False
                )

        self.assertEqual(response["quotes"][0]["symbol"], "OK")
        self.assertEqual(screen.call_count, 2)
        sleep.assert_called_once_with(1)
        _, kwargs = screen.call_args
        self.assertEqual(kwargs["offset"], 25)
        self.assertEqual(kwargs["size"], 10)
        self.assertEqual(kwargs["sortField"], "ticker")
        self.assertFalse(kwargs["sortAsc"])

    def test_run_screen_raises_runtime_error_after_final_retry(self):
        with patch.object(
            dsc_module.yf, "screen", side_effect=ConnectionError("down")
        ) as screen:
            with patch.object(dsc_module.time, "sleep", return_value=None) as sleep:
                with self.assertRaises(RuntimeError) as ctx:
                    DataSourceConnector._run_screen(object(), offset=75)

        self.assertIn("Failed screener query at offset=75", str(ctx.exception))
        self.assertEqual(screen.call_count, MAX_RETRIES)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 2, 4, 8])

    def test_finalize_empty_rows_returns_empty_frame(self):
        df = DataSourceConnector._finalize([], "Nowhere", "nw")

        self.assertTrue(df.empty)


if __name__ == "__main__":
    unittest.main()
