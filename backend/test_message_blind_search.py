from datetime import datetime, timezone

import application.services.messages.sources as message_sources
from application.services.messages.asset_resolver import MessageAssetResolver
from application.services.messages.assets import normalize_asset_query
from application.services.messages.service import MessageIntelligenceService
from application.services.messages.sources import DiscoveredArticle, ProviderRunResult, fetch_news_from_publishers


def test_message_asset_resolver_blind_search_uses_fmp_candidate(monkeypatch):
    resolver = MessageAssetResolver()

    class FakeFmpClient:
        async def search_name(self, query: str, *, limit: int = 8):
            return [
                {
                    "symbol": "PLTR",
                    "name": "Palantir Technologies Inc.",
                    "exchangeShortName": "NASDAQ",
                    "type": "stock",
                },
                {
                    "symbol": "PLT",
                    "name": "Plantronics, Inc.",
                    "exchangeShortName": "NYSE",
                    "type": "stock",
                },
            ]

    monkeypatch.setattr(resolver, "_get_fmp_client", lambda: FakeFmpClient())

    asset = resolver.resolve(asset="Palantir", asset_type="stock")

    assert asset.symbol == "PLTR"
    assert asset.display_name == "Palantir Technologies Inc."
    assert "palantir" in asset.aliases


def test_message_asset_resolver_keeps_generic_fallback_without_match(monkeypatch):
    resolver = MessageAssetResolver()

    class FakeFmpClient:
        async def search_name(self, query: str, *, limit: int = 8):
            return []

    monkeypatch.setattr(resolver, "_get_fmp_client", lambda: FakeFmpClient())

    asset = resolver.resolve(asset="Completely Unknown Asset", asset_type="stock")

    assert asset.symbol == "COMPLETELYUNKNOWNASSET"
    assert asset.display_name == "Completely Unknown Asset"


def test_get_news_bundle_uses_external_asset_resolution(monkeypatch):
    service = MessageIntelligenceService()
    resolved_asset = normalize_asset_query("PLTR", asset_type="stock", display_name="Palantir Technologies Inc.")

    monkeypatch.setattr(
        service._asset_resolver,
        "resolve",
        lambda **_kwargs: resolved_asset,
    )
    monkeypatch.setattr(
        service,
        "_load_from_store",
        lambda asset, **_kwargs: {
            "success": True,
            "module": "news",
            "asset": asset.to_dict(),
            "summary": {"asset_sentiment": {}},
            "coverage_status": {"status": "ready"},
            "coverage": [],
            "modules": {},
            "refresh": {"status": "idle"},
        },
    )

    result = service.get_news_bundle(asset="Palantir", asset_type="stock", auto_refresh=False)

    assert result["asset"]["symbol"] == "PLTR"
    assert result["asset"]["display_name"] == "Palantir Technologies Inc."


def test_fetch_news_from_publishers_uses_targeted_search_when_primary_coverage_is_thin(monkeypatch):
    asset = normalize_asset_query("PLTR", asset_type="stock", display_name="Palantir Technologies Inc.")
    targeted_article = DiscoveredArticle(
        source_name="Google News Search",
        source_homepage="https://news.google.com/",
        title="Palantir wins new government analytics contract",
        url="https://example.com/palantir-government-contract",
        summary="Palantir stayed in focus after a new contract win.",
        published_at=datetime(2026, 4, 1, 10, 0, tzinfo=timezone.utc),
        discovered_via="rss_search",
    )

    monkeypatch.setattr(message_sources, "_iter_publishers", lambda _asset: [])
    monkeypatch.setattr(
        message_sources,
        "_fetch_targeted_google_news",
        lambda _asset, *, max_items, cutoff: ProviderRunResult(
            name="Google News Search",
            status="ok",
            items=[targeted_article],
            discovered_via="rss_search",
        ),
    )
    monkeypatch.setattr(
        message_sources,
        "_fetch_finviz_quote_news",
        lambda _asset, *, max_items, cutoff: ProviderRunResult(
            name="Finviz Quote News",
            status="failed",
            items=[],
            discovered_via="quote_page",
        ),
    )
    monkeypatch.setattr(message_sources, "extract_article_text", lambda _url: "")

    results = fetch_news_from_publishers(asset, lookback_hours=96)

    provider_names = [provider.name for provider in results]
    assert "Google News Search" in provider_names
    google_provider = next(provider for provider in results if provider.name == "Google News Search")
    assert google_provider.status == "ok"
    assert len(google_provider.items) == 1
    assert google_provider.items[0].title == targeted_article.title
