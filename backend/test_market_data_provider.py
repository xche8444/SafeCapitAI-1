import asyncio

from application.services.market_data_provider import MarketDataProviderService


def test_history_falls_back_to_fmp_when_polygon_fails(monkeypatch):
    service = MarketDataProviderService(using_mock_data=False)

    async def fake_polygon(*_args, **_kwargs):
        return {
            "success": False,
            "ticker": "AAPL",
            "market": "stocks",
            "error": "polygon unavailable",
            "data": [],
        }

    async def fake_fmp(*_args, **_kwargs):
        return {
            "success": True,
            "ticker": "AAPL",
            "market": "stocks",
            "count": 1,
            "data": [{"timestamp": 1, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}],
        }

    monkeypatch.setattr(service, "_fetch_history_from_polygon", fake_polygon)
    monkeypatch.setattr(service, "_fetch_history_from_fmp", fake_fmp)

    result = asyncio.run(
        service.get_unified_historical_data(
            ticker="AAPL",
            start_date="2026-03-01",
            end_date="2026-03-31",
            market="stocks",
            timespan="day",
        )
    )

    assert result["success"] is True
    assert result["provider"] == "fmp"
    assert result["market"] == "stocks"


def test_history_falls_back_when_polygon_raises_exception(monkeypatch):
    service = MarketDataProviderService(using_mock_data=False)

    async def fake_polygon(*_args, **_kwargs):
        raise RuntimeError("Client error '402 Payment Required'")

    async def fake_fmp(*_args, **_kwargs):
        return {
            "success": True,
            "ticker": "EURJPY",
            "market": "forex",
            "count": 1,
            "data": [{"timestamp": 1, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 0}],
        }

    monkeypatch.setattr(service, "_fetch_history_from_polygon", fake_polygon)
    monkeypatch.setattr(service, "_fetch_history_from_fmp", fake_fmp)

    result = asyncio.run(
        service.get_unified_historical_data(
            ticker="EURJPY",
            start_date="2026-03-01",
            end_date="2026-03-31",
            market="forex",
            timespan="day",
        )
    )

    assert result["success"] is True
    assert result["provider"] == "fmp"
    assert result["ticker"] == "EURJPY"


def test_futures_summary_provider_order_prefers_fmp():
    service = MarketDataProviderService(using_mock_data=False)

    assert service._select_provider_order("summary", "futures", timespan="day")[0] == "fmp"


def test_stock_history_fmp_conversion_returns_polygon_style_bars(monkeypatch):
    service = MarketDataProviderService(using_mock_data=False)

    class FakeFmpClient:
        async def get_historical_eod(self, *_args, **_kwargs):
            return [
                {"date": "2026-03-31", "open": 11, "high": 12, "low": 10, "close": 11.5, "volume": 200},
                {"date": "2026-03-30", "open": 10, "high": 11, "low": 9, "close": 10.5, "volume": 100},
            ]

    monkeypatch.setattr(service, "_get_fmp_client", lambda: FakeFmpClient())

    bars = asyncio.run(service._fetch_stock_history_from_fmp("AAPL", "2026-03-30", "2026-03-31"))

    assert len(bars) == 2
    assert bars[0]["t"] < bars[1]["t"]
    assert bars[0]["o"] == 10.0
    assert bars[1]["c"] == 11.5


def test_comprehensive_market_data_uses_twelvedata_for_live_futures(monkeypatch):
    service = MarketDataProviderService(using_mock_data=False)

    async def fake_twelvedata(limit: int):
        return {
            "success": True,
            "market": "futures",
            "count": limit,
            "data": [{"symbol": "GCUSD"}],
        }

    monkeypatch.setattr(service, "_fetch_market_list_from_twelvedata", fake_twelvedata)

    result = asyncio.run(service.get_comprehensive_market_data("futures", limit=1))

    assert result["success"] is True
    assert result["provider"] == "twelvedata"
    assert result["market"] == "futures"


def test_current_prices_fall_back_to_fmp_quotes_when_db_loader_is_empty(monkeypatch):
    service = MarketDataProviderService(using_mock_data=False)

    monkeypatch.setattr(
        service,
        "_load_active_crypto_quote_assets",
        lambda _limit: [
            {"canonical_symbol": "BTC", "provider_symbol": "BTCUSD", "name": "Bitcoin", "rank": 1},
            {"canonical_symbol": "ETH", "provider_symbol": "ETHUSD", "name": "Ethereum", "rank": 2},
        ],
    )

    class FakeFmpClient:
        async def get_quotes(self, *_args, **_kwargs):
            return [
                {"symbol": "BTCUSD", "price": 100000, "changesPercentage": 2.5, "marketCap": 1900000000000},
                {"symbol": "ETHUSD", "price": 5000, "changesPercentage": -1.25, "marketCap": 600000000000},
            ]

    monkeypatch.setattr(service, "_get_fmp_client", lambda: FakeFmpClient())

    result = asyncio.run(service.get_current_prices(exchange="Binance", db_loader=lambda **_kwargs: None, limit=2))

    assert result["success"] is True
    assert result["provider"] == "fmp"
    assert result["data"][0]["symbol"] == "BTC"
    assert result["data"][0]["indicators"]["price_change_24h"] == 2.5
