import asyncio
import sys
import types


fake_jose_module = types.ModuleType("jose")
fake_jose_module.JWTError = Exception
fake_jose_module.jwt = types.SimpleNamespace(encode=lambda *args, **kwargs: "", decode=lambda *args, **kwargs: {})
sys.modules.setdefault("jose", fake_jose_module)

fake_fastapi_module = types.ModuleType("fastapi")
fake_fastapi_module.HTTPException = Exception
fake_fastapi_module.Request = object
sys.modules.setdefault("fastapi", fake_fastapi_module)

fake_scripts_module = types.ModuleType("database.scripts")
fake_scripts_module.user_preference = types.SimpleNamespace()
fake_asset_provider_symbols_module = types.ModuleType("database.scripts.asset_provider_symbols")
fake_asset_provider_symbols_module.default_fmp_provider_symbol = lambda *_args, **_kwargs: None
fake_asset_provider_symbols_module.resolve_provider_symbol = lambda *_args, **_kwargs: None
sys.modules.setdefault("database.scripts", fake_scripts_module)
sys.modules.setdefault("database.scripts.asset_provider_symbols", fake_asset_provider_symbols_module)

from application.services.portfolio.service import PortfolioAnalyticsService
from application.services.portfolio import service as portfolio_service_module


def test_fetch_historical_data_returns_error_payload_when_provider_raises():
    class FailingMarketDataService:
        async def get_unified_historical_data(self, **_kwargs):
            raise RuntimeError("Client error '402 Payment Required'")

    service = PortfolioAnalyticsService(market_data_service=FailingMarketDataService())

    result = asyncio.run(
        service._fetch_historical_data(
            {"symbol": "EURJPY", "ticker": "EURJPY", "category": "forex"},
            "2026-03-01",
            "2026-04-22",
        )
    )

    assert result["success"] is False
    assert result["symbol"] == "EURJPY"
    assert result["data"] == []
    assert "402 payment required" in result["error"].lower()


def test_save_custom_stress_scenario_persists_in_user_preferences(monkeypatch):
    stored = []

    monkeypatch.setattr(
        portfolio_service_module.user_preference,
        "get_portfolio_custom_stress_scenarios",
        lambda _token: {"success": True, "scenarios": list(stored)},
        raising=False,
    )

    def fake_set(_token, scenarios):
        stored[:] = list(scenarios)
        return {"success": True, "message": "saved"}

    monkeypatch.setattr(
        portfolio_service_module.user_preference,
        "set_portfolio_custom_stress_scenarios",
        fake_set,
        raising=False,
    )

    service = PortfolioAnalyticsService()
    result = asyncio.run(
        service.save_custom_stress_scenario(
            "token",
            {
                "name": "War Shock",
                "description": "User-defined conflict stress.",
                "factors": {
                    "equity_market_return_pct": -5,
                    "implied_volatility_shift_pct": 30,
                    "risk_free_rate_shift_pct": 1,
                    "credit_spread_shift_pct": 2,
                    "crypto_liquidity_shock_pct": -12,
                    "fx_shock_pct": 0,
                    "commodity_price_return_pct": 4,
                },
            },
        )
    )

    assert result["success"] is True
    assert stored
    assert stored[0]["name"] == "War Shock"
    assert stored[0]["scenario_id"]


def test_preview_custom_stress_scenario_returns_live_result(monkeypatch):
    service = PortfolioAnalyticsService()

    async def fake_get_portfolio(_token):
        return {
            "success": True,
            "portfolio": {
                "holdings": [
                    {"ticker": "NVDA", "symbol": "NVDA", "name": "NVIDIA", "category": "stock", "asset_class": "Stocks", "weight": 0.5},
                    {"ticker": "BTC", "symbol": "BTC", "name": "Bitcoin", "category": "crypto", "asset_class": "Crypto", "weight": 0.3},
                    {"ticker": "CASH", "symbol": "CASH", "name": "Cash", "category": "cash", "asset_class": "Cash", "weight": 0.2, "is_cash": True},
                ],
            },
        }

    monkeypatch.setattr(service, "get_portfolio", fake_get_portfolio)

    async def fake_build_preview_optimization_payload(_holdings, _scenario_result):
        return {"status": "ok", "model": "black_litterman"}

    monkeypatch.setattr(service, "_build_preview_optimization_payload", fake_build_preview_optimization_payload)

    result = asyncio.run(
        service.preview_custom_stress_scenario(
            "token",
            {
                "name": "Liquidity Crunch",
                "description": "Preview-only scenario.",
                "factors": {
                    "equity_market_return_pct": -4,
                    "implied_volatility_shift_pct": 22,
                    "risk_free_rate_shift_pct": 0.5,
                    "credit_spread_shift_pct": 1.8,
                    "crypto_liquidity_shock_pct": -15,
                    "fx_shock_pct": 0,
                    "commodity_price_return_pct": 2,
                },
            },
        )
    )

    assert result["success"] is True
    assert result["scenario"]["name"] == "Liquidity Crunch"
    assert result["scenario"]["is_custom"] is True
    assert result["scenario"]["asset_impacts"]
    assert result["optimization"]["model"] == "black_litterman"
