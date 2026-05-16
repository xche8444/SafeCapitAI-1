import asyncio

from application.clients import chat_logic


def test_social_card_market_fallback_uses_market_data_adapter(monkeypatch):
    class FakeMarketDataService:
        async def get_market_summary_with_indicators(self, *, ticker, market, days):
            assert ticker == "BTC"
            assert market == "crypto"
            assert days == 12
            return {
                "success": True,
                "current_price": 100000.0,
                "change_24h": 2500.0,
                "data_points": 12,
                "indicators": {"sma": 97500.0},
            }

    monkeypatch.setattr(
        "application.services.market_data_provider.get_market_data_service",
        lambda: FakeMarketDataService(),
    )

    result = asyncio.run(chat_logic._enrich_social_card_with_market_data("Bitcoin", {"articles": 0}))

    assert result["source"] == "market_summary_fallback"
    assert result["symbol"] == "BTC"
    assert result["latest"] == 100000.0
    assert result["average"] == 97500.0
    assert result["tone"] == "positive"
