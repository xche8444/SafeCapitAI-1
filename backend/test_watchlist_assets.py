import pytest

pytest.importorskip("psycopg2")

from database.scripts.user_preference import (
    _build_watchlist_candidate,
    infer_asset_category,
)


def test_forex_candidate_preserves_full_pair():
    candidate = _build_watchlist_candidate("USD/CAD", category="forex")

    assert candidate["ticker"] == "USD/CAD"
    assert candidate["symbol"] == "USDCAD"
    assert candidate["category"] == "forex"


def test_gold_candidate_maps_to_futures():
    candidate = _build_watchlist_candidate("gold")

    assert candidate["ticker"] == "XAU/USD"
    assert candidate["symbol"] == "XAUUSD"
    assert candidate["category"] == "futures"


def test_pltr_infers_stock():
    assert infer_asset_category("PLTR") == "stock"


def test_btcusdt_infers_crypto():
    assert infer_asset_category("BTCUSDT") == "crypto"
