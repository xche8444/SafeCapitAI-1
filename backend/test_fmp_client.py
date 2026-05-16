from application.clients.fmp_client import FmpClient
from database.scripts.asset_provider_symbols import default_fmp_provider_symbol, normalize_lookup_symbol, normalize_provider_name


def test_default_fmp_provider_symbol_covers_project_asset_categories():
    assert default_fmp_provider_symbol("AAPL", asset_category="stock") == "AAPL"
    assert default_fmp_provider_symbol("BTCUSDT", asset_category="crypto") == "BTCUSD"
    assert default_fmp_provider_symbol("EUR/USD", asset_category="forex") == "EURUSD"
    assert default_fmp_provider_symbol("GOLD", asset_category="futures") == "GCUSD"
    assert default_fmp_provider_symbol("SILVER", asset_category="futures") == "SIUSD"
    assert default_fmp_provider_symbol("SPX", asset_category="market") == "^GSPC"


def test_provider_symbol_helpers_normalize_lookup_inputs():
    assert normalize_provider_name("Financial Modeling Prep") == "fmp"
    assert normalize_lookup_symbol("EUR/USD", asset_category="forex") == "EURUSD"
    assert normalize_lookup_symbol("BRK.B", asset_category="stock") == "BRK.B"


def test_fmp_client_endpoint_selection_matches_asset_types():
    client = FmpClient(api_key="test-key")

    assert client._quote_endpoint("stock", batch=False) == "quote"
    assert client._quote_endpoint("stock", batch=True) == "batch-quote"
    assert client._quote_endpoint("crypto", batch=True) == "batch-crypto-quotes"
    assert client._quote_endpoint("forex", batch=True) == "batch-forex-quotes"
    assert client._quote_endpoint("futures", batch=True) == "batch-commodity-quotes"
    assert client._quote_endpoint("market", batch=True) == "batch-index-quotes"


def test_fmp_client_resolve_symbol_falls_back_to_default_mapping(monkeypatch):
    monkeypatch.setattr("application.clients.fmp_client.resolve_provider_symbol", lambda *_args, **_kwargs: None)
    client = FmpClient(api_key="test-key")

    assert client.resolve_symbol("BTC", asset_category="crypto") == "BTCUSD"
    assert client.resolve_symbol("MARKET", asset_category="market") == "^GSPC"
