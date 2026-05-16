import asyncio
import importlib
import sys
import types
from datetime import date, datetime, timezone


def _load_stock_snapshots_module():
    fake_psycopg2 = types.ModuleType("psycopg2")
    fake_psycopg2.extras = types.ModuleType("psycopg2.extras")
    fake_psycopg2.extras.RealDictCursor = object
    sys.modules.setdefault("psycopg2", fake_psycopg2)
    sys.modules.setdefault("psycopg2.extras", fake_psycopg2.extras)

    fake_db_pool = types.ModuleType("database.db_pool")
    fake_db_pool.get_cursor = lambda *args, **kwargs: None
    sys.modules["database.db_pool"] = fake_db_pool

    fake_ingestion = types.ModuleType("database.scripts.data_ingestion")
    fake_ingestion.ingest_stock_market_data = lambda *args, **kwargs: {"success": True}
    sys.modules["database.scripts.data_ingestion"] = fake_ingestion

    return importlib.import_module("application.services.stock_snapshots")


snapshots = _load_stock_snapshots_module()


def test_latest_completed_stock_market_day_uses_previous_weekday_before_close():
    now = datetime(2026, 3, 31, 18, 0, tzinfo=timezone.utc)  # 14:00 ET
    assert snapshots.get_latest_completed_stock_market_day(now).isoformat() == "2026-03-30"


def test_latest_completed_stock_market_day_uses_same_day_after_close():
    now = datetime(2026, 3, 31, 21, 30, tzinfo=timezone.utc)  # 17:30 ET
    assert snapshots.get_latest_completed_stock_market_day(now).isoformat() == "2026-03-31"


def test_should_use_grouped_daily_snapshot_waits_until_next_local_day():
    target_day = datetime(2026, 3, 30, tzinfo=timezone.utc).date()
    same_day_evening_utc = datetime(2026, 3, 31, 1, 0, tzinfo=timezone.utc)  # 21:00 ET on Mar 30
    next_day_utc = datetime(2026, 3, 31, 14, 0, tzinfo=timezone.utc)  # 10:00 ET on Mar 31

    assert snapshots.should_use_grouped_daily_snapshot(target_day, same_day_evening_utc) is False
    assert snapshots.should_use_grouped_daily_snapshot(target_day, next_day_utc) is True


def test_load_stock_top_list_db_first_marks_stale_snapshot(monkeypatch):
    monkeypatch.setattr(
        snapshots,
        "build_stock_top_list_response",
        lambda: {
            "success": True,
            "market": "stocks",
            "count": 2,
            "data": [{"symbol": "NVDA"}, {"symbol": "MSFT"}],
            "snapshot_state": {
                "is_fresh": False,
                "latest_market_date": "2026-03-27",
                "target_market_date": "2026-03-30",
            },
        },
    )

    result = snapshots.load_stock_top_list_db_first()

    assert result["success"] is True
    assert result["refresh"]["status"] == "stale_cached"
    assert result["refresh"]["source_fetch_allowed"] is False


def test_load_stock_top_list_db_first_marks_missing_snapshot(monkeypatch):
    monkeypatch.setattr(
        snapshots,
        "build_stock_top_list_response",
        lambda: {
            "success": False,
            "market": "stocks",
            "count": 0,
            "data": [],
            "snapshot_state": {"is_fresh": False},
        },
    )

    result = snapshots.load_stock_top_list_db_first()

    assert result["refresh"]["status"] == "missing_snapshot"
    assert result["error"] == "No stock snapshot is cached yet."


def test_build_snapshot_record_coerces_float_volume_and_trade_count():
    record = snapshots._build_snapshot_record(
        {"symbol_binance": "NVDA", "name": "NVIDIA Corporation"},
        {
            "o": 168.78,
            "h": 169.45,
            "l": 164.27,
            "c": 165.17,
            "vw": 166.4526,
            "v": 185626992.0,
            "n": 2585965.0,
        },
        datetime(2026, 3, 30, tzinfo=timezone.utc).date(),
    )

    assert record["volume"] == 185626992
    assert record["trade_count"] == 2585965


def test_fetch_previous_close_with_retry_uses_market_data_adapter():
    class FakeMarketDataService:
        def __init__(self):
            self.calls = 0

        async def get_stock_previous_close(self, ticker):
            self.calls += 1
            if self.calls < 2:
                return None
            return {"c": 101.5, "o": 100.0, "T": ticker}

    service = FakeMarketDataService()

    result = asyncio.run(snapshots._fetch_previous_close_with_retry(service, "NVDA", retries=3))

    assert result["T"] == "NVDA"
    assert service.calls == 2


def test_fetch_grouped_snapshot_records_uses_market_data_adapter():
    class FakeMarketDataService:
        async def get_grouped_daily_stocks(self, trading_date):
            assert trading_date == "2026-03-31"
            return [
                {"T": "NVDA", "o": 100.0, "h": 103.0, "l": 99.0, "c": 102.0, "vw": 101.2, "v": 5000.0, "n": 250.0}
            ]

    records = asyncio.run(
        snapshots._fetch_grouped_snapshot_records(
            FakeMarketDataService(),
            [{"symbol_binance": "NVDA", "name": "NVIDIA Corporation"}],
            date(2026, 3, 31),
        )
    )

    assert len(records) == 1
    assert records[0]["ticker"] == "NVDA"
    assert records[0]["close_price"] == 102.0
