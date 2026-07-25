from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from application.services.messages.service import MessageIntelligenceService
from application.services.messages.assets import normalize_asset_query
from application.services.messages.module_intelligence import (
    _build_government_macro_provider_results,
    _fetch_live_facebook_rows,
    _government_focus_country_codes,
    build_message_article_key,
    build_social_module_insights,
    build_social_word_cloud,
    _sanitize_social_body,
    _sanitize_social_comments,
    task_type_for_module,
    tune_government_article_for_asset,
)
from application.services.messages.sources import (
    DiscoveredArticle,
    ProviderRunResult,
    _dedupe_provider_results,
    _initial_relevance,
    _iter_publishers,
)


def test_normalize_asset_query_representative_assets():
    aapl = normalize_asset_query("AAPL", asset_type="stock")
    tsla = normalize_asset_query("TSLA", asset_type="stock")
    btc = normalize_asset_query("BTCUSD", asset_type="crypto")
    eurusd = normalize_asset_query("EUR/USD", asset_type="forex")
    gold = normalize_asset_query("gold", asset_type="futures")

    assert aapl.symbol == "AAPL"
    assert aapl.asset_type == "stock"
    assert "apple" in aapl.aliases

    assert tsla.symbol == "TSLA"
    assert tsla.asset_type == "stock"
    assert "tesla" in tsla.aliases

    assert btc.symbol == "BTC"
    assert btc.asset_type == "crypto"
    assert "bitcoin" in btc.aliases

    assert eurusd.symbol == "EURUSD"
    assert eurusd.asset_type == "forex"
    assert "eur/usd" in eurusd.aliases

    assert gold.symbol == "GOLD"
    assert gold.asset_type == "futures"
    assert "bullion" in gold.aliases


def test_normalize_asset_query_hot_watchlist_assets():
    nvda = normalize_asset_query("NVDA", asset_type="stock")
    amzn = normalize_asset_query("AMZN", asset_type="stock")
    eth = normalize_asset_query("ETHUSD", asset_type="crypto")
    usdcad = normalize_asset_query("USD/CAD", asset_type="forex")

    assert nvda.display_name == "NVIDIA"
    assert "nvidia" in nvda.aliases
    assert "gpu" in nvda.context_terms

    assert amzn.display_name == "Amazon"
    assert "amazon" in amzn.aliases
    assert "aws" in amzn.query_terms

    assert eth.symbol == "ETH"
    assert "ethereum" in eth.aliases

    assert usdcad.symbol == "USDCAD"
    assert any("canadian dollar" in alias for alias in usdcad.aliases)
    assert "canadian dollar" in usdcad.context_terms


def test_generic_stock_display_name_derives_short_company_aliases():
    palantir = normalize_asset_query("PLTR", asset_type="stock", display_name="Palantir Technologies Inc.")

    assert "palantir technologies" in palantir.aliases
    assert "palantir" in palantir.aliases
    assert "palantir" in palantir.ambiguous_aliases
    assert "pltr" in palantir.context_terms


def test_government_macro_pool_has_global_coverage_for_representative_assets():
    now = datetime.now(timezone.utc)
    for symbol, asset_type, display_name in [
        ("NVDA", "stock", "NVIDIA"),
        ("GOLD", "futures", "Gold"),
        ("BTC", "crypto", "Bitcoin"),
        ("AUDUSD", "forex", "AUD/USD"),
    ]:
        asset = normalize_asset_query(symbol, asset_type=asset_type, display_name=display_name)
        provider_results = _build_government_macro_provider_results(asset, since=now)

        assert provider_results
        assert sum(len(provider.items) for provider in provider_results) > 0


def test_government_forex_focus_codes_include_base_and_quote_countries():
    audusd = normalize_asset_query("AUDUSD", asset_type="forex", display_name="AUD/USD")

    assert _government_focus_country_codes(audusd) == ["AU", "US"]


def test_tune_government_article_for_asset_generates_asset_specific_transmission_metadata():
    audusd = normalize_asset_query("AUDUSD", asset_type="forex", display_name="AUD/USD")
    raw_payload = {
        "country_code": "AU",
        "country_name": "Australia",
        "relevance_bonus": 0.08,
        "message_module_metadata": {
            "country_code": "AU",
            "country_name": "Australia",
            "metric_name": "interest_rate",
            "metric_label": "Interest Rate",
            "metric_value": 4.35,
            "unit": "%",
            "sentiment_label": "positive",
            "analysis_note": "RBA stays restrictive.",
        },
    }

    tuned = tune_government_article_for_asset(audusd, raw_payload)

    assert tuned["relevance_bonus"] > 0.5
    assert tuned["relevance_multiplier"] > 1.0
    assert tuned["module_metadata"]["directness"] == "base-currency-lens"
    assert "AUDUSD" in tuned["module_metadata"]["asset_lens_title"]
    assert tuned["module_metadata"]["asset_impact_factor"] > 1.0


def test_initial_relevance_uses_query_terms_for_acquisition_breadth():
    asset = normalize_asset_query("AMZN", asset_type="stock")

    score = _initial_relevance(
        asset,
        "AWS demand lifts cloud spending outlook",
        "Amazon's cloud unit remains in focus for enterprise customers.",
    )

    assert score > 0.3


def test_stock_publishers_include_new_stock_and_macro_sources():
    asset = normalize_asset_query("AAPL", asset_type="stock")

    provider_names = [config.name for config in _iter_publishers(asset)]

    assert "Yahoo Finance" in provider_names
    assert "CNBC Finance" in provider_names
    assert "Nasdaq Markets" in provider_names
    assert "Federal Reserve Press Releases" in provider_names


def test_crypto_and_forex_publishers_include_phase_four_sources():
    btc = normalize_asset_query("BTC", asset_type="crypto")
    eurusd = normalize_asset_query("EURUSD", asset_type="forex")

    crypto_provider_names = [config.name for config in _iter_publishers(btc)]
    forex_provider_names = [config.name for config in _iter_publishers(eurusd)]

    assert "CoinDesk" in crypto_provider_names
    assert "Federal Reserve Monetary Policy" in forex_provider_names
    assert "FXStreet" in forex_provider_names


def test_source_level_dedupe_prefers_higher_priority_provider_for_same_day_duplicate():
    asset = normalize_asset_query("AAPL", asset_type="stock")
    published_at = datetime(2026, 3, 31, 12, 0, tzinfo=timezone.utc)
    reuters_article = DiscoveredArticle(
        source_name="Reuters Markets",
        source_homepage="https://www.reuters.com/markets/",
        title="Apple jumps after supplier data points to stronger iPhone demand",
        url="https://www.reuters.com/markets/apple-iphone-demand-story",
        summary="Apple shares moved higher after supplier checks improved.",
        published_at=published_at,
    )
    yahoo_duplicate = DiscoveredArticle(
        source_name="Yahoo Finance",
        source_homepage="https://finance.yahoo.com/news/",
        title="Apple jumps after supplier data points to stronger iPhone demand",
        url="https://finance.yahoo.com/news/apple-iphone-demand-story-123000000.html",
        summary="Yahoo Finance carried the same Reuters headline.",
        published_at=published_at,
    )
    yahoo_unique = DiscoveredArticle(
        source_name="Yahoo Finance",
        source_homepage="https://finance.yahoo.com/news/",
        title="Apple suppliers see renewed iPad momentum ahead of summer launch",
        url="https://finance.yahoo.com/news/apple-ipad-momentum-124500000.html",
        summary="A distinct Apple supply-chain update.",
        published_at=published_at,
    )

    deduped = _dedupe_provider_results(
        asset,
        [
            ProviderRunResult(name="Reuters Markets", status="ok", items=[reuters_article]),
            ProviderRunResult(name="Yahoo Finance", status="ok", items=[yahoo_duplicate, yahoo_unique]),
        ],
        max_items_per_provider=8,
    )

    assert [item.title for item in deduped[0].items] == [reuters_article.title]
    assert [item.title for item in deduped[1].items] == [yahoo_unique.title]
    assert deduped[1].deduped_count == 1


def test_source_level_dedupe_keeps_same_title_when_published_on_different_days():
    asset = normalize_asset_query("AAPL", asset_type="stock")
    day_one = datetime(2026, 3, 30, 12, 0, tzinfo=timezone.utc)
    day_two = datetime(2026, 3, 31, 12, 0, tzinfo=timezone.utc)
    reuters_article = DiscoveredArticle(
        source_name="Reuters Markets",
        source_homepage="https://www.reuters.com/markets/",
        title="Apple supplier update boosts sentiment",
        url="https://www.reuters.com/markets/apple-supplier-update-day-one",
        summary="Day one market reaction.",
        published_at=day_one,
    )
    yahoo_follow_up = DiscoveredArticle(
        source_name="Yahoo Finance",
        source_homepage="https://finance.yahoo.com/news/",
        title="Apple supplier update boosts sentiment",
        url="https://finance.yahoo.com/news/apple-supplier-update-day-two-124500000.html",
        summary="Day two follow-up with the same headline phrasing.",
        published_at=day_two,
    )

    deduped = _dedupe_provider_results(
        asset,
        [
            ProviderRunResult(name="Reuters Markets", status="ok", items=[reuters_article]),
            ProviderRunResult(name="Yahoo Finance", status="ok", items=[yahoo_follow_up]),
        ],
        max_items_per_provider=8,
    )

    assert len(deduped[0].items) == 1
    assert len(deduped[1].items) == 1
    assert deduped[0].deduped_count == 0
    assert deduped[1].deduped_count == 0


def test_source_level_dedupe_marks_provider_as_deduped_when_all_candidates_drop_out():
    asset = normalize_asset_query("AAPL", asset_type="stock")
    published_at = datetime(2026, 3, 31, 12, 0, tzinfo=timezone.utc)
    reuters_article = DiscoveredArticle(
        source_name="Reuters Markets",
        source_homepage="https://www.reuters.com/markets/",
        title="Apple extends rally on stronger supplier commentary",
        url="https://www.reuters.com/markets/apple-rally-supplier-commentary",
        summary="Reuters original coverage.",
        published_at=published_at,
    )
    yahoo_duplicate = DiscoveredArticle(
        source_name="Yahoo Finance",
        source_homepage="https://finance.yahoo.com/news/",
        title="Apple extends rally on stronger supplier commentary",
        url="https://finance.yahoo.com/news/apple-rally-supplier-commentary-124500000.html",
        summary="Yahoo carried the same same-day headline.",
        published_at=published_at,
    )

    deduped = _dedupe_provider_results(
        asset,
        [
            ProviderRunResult(name="Reuters Markets", status="ok", items=[reuters_article]),
            ProviderRunResult(name="Yahoo Finance", status="ok", items=[yahoo_duplicate]),
        ],
        max_items_per_provider=8,
    )

    assert len(deduped[0].items) == 1
    assert deduped[1].items == []
    assert deduped[1].status == "deduped"
    assert deduped[1].deduped_count == 1
    assert "duplicates of higher-priority sources" in deduped[1].errors[0]


def test_aggregate_returns_none_for_empty_articles():
    service = MessageIntelligenceService()
    result = service._aggregate([])

    assert result["average_sentiment"] is None
    assert result["sentiment_label"] is None
    assert result["article_count"] == 0
    assert result["scored_articles"] == 0


def test_refresh_news_uses_fallback_provider_results(monkeypatch):
    service = MessageIntelligenceService()
    asset = normalize_asset_query("BTC", asset_type="crypto")
    article = DiscoveredArticle(
        source_name="CryptoSlate",
        source_homepage="https://cryptoslate.com/",
        title="Bitcoin rebounds as ETF demand improves",
        url="https://cryptoslate.com/example-bitcoin-story",
        summary="Bitcoin sentiment improved after a strong ETF session.",
        published_at=datetime.now(timezone.utc),
        body="Bitcoin sentiment improved after a strong ETF session and market breadth recovered.",
        discovered_via="crawl",
    )

    def fake_fetch_news_from_publishers(*_args, **_kwargs):
        return [
            ProviderRunResult(name="Cointelegraph", status="failed", items=[], errors=["rss failure"]),
            ProviderRunResult(
                name="CryptoSlate",
                status="ok",
                items=[article],
                errors=[],
                used_fallback=True,
                discovered_via="crawl",
            ),
        ]

    persisted_calls = []

    def fake_persist(provider, canonical_asset):
        persisted_calls.append((provider.name, canonical_asset.symbol, len(provider.items)))
        return {"raw": len(provider.items), "clean": len(provider.items)}

    def fake_load_after_refresh(canonical_asset, providers, persisted, **_kwargs):
        return {
            "success": True,
            "module": "news",
            "asset": canonical_asset.to_dict(),
            "coverage_status": "low_coverage",
            "persisted": persisted,
            "summary": {
                "asset_sentiment": {
                    "average_sentiment": 0.35,
                    "sentiment_label": "positive",
                    "matched_articles": 1,
                    "coverage_status": "low_coverage",
                }
            },
            "coverage": {
                "fallback_activated": any(provider.used_fallback for provider in providers),
                "providers": [provider.to_dict() for provider in providers],
            },
        }

    monkeypatch.setattr(
        "application.services.messages.service.fetch_news_from_publishers",
        fake_fetch_news_from_publishers,
    )
    monkeypatch.setattr(service, "_persist_provider_articles", fake_persist)
    monkeypatch.setattr(service, "_load_after_refresh", fake_load_after_refresh)

    result = service.refresh_news(asset=asset.symbol, asset_type=asset.asset_type, display_name=asset.display_name)

    assert result["coverage"]["fallback_activated"] is True
    assert result["persisted"] == {"raw": 1, "clean": 1}
    assert persisted_calls == [("CryptoSlate", "BTC", 1)]


def test_get_news_bundle_preserves_insufficient_data_without_false_zero(monkeypatch):
    service = MessageIntelligenceService()

    monkeypatch.setattr(
        service,
        "_load_from_store",
        lambda *_args, **_kwargs: {
            "success": True,
            "module": "news",
            "asset": normalize_asset_query("AAPL", asset_type="stock").to_dict(),
            "coverage_status": "insufficient_data",
            "summary": {
                "asset_sentiment": {
                    "average_sentiment": None,
                    "sentiment_label": None,
                    "matched_articles": 0,
                    "coverage_status": "insufficient_data",
                }
            },
        },
    )
    monkeypatch.setattr(
        service,
        "refresh_news",
        lambda **_kwargs: {
            "success": True,
            "module": "news",
            "asset": normalize_asset_query("AAPL", asset_type="stock").to_dict(),
            "coverage_status": "insufficient_data",
            "summary": {
                "asset_sentiment": {
                    "average_sentiment": None,
                    "sentiment_label": None,
                    "matched_articles": 0,
                    "coverage_status": "insufficient_data",
                }
            },
        },
    )

    result = service.get_news_bundle(asset="AAPL", asset_type="stock")

    assert result["coverage_status"] == "insufficient_data"
    assert result["summary"]["asset_sentiment"]["average_sentiment"] is None


def test_ambiguous_alias_requires_title_match_for_aapl():
    service = MessageIntelligenceService()
    asset = normalize_asset_query("AAPL", asset_type="stock")

    bad_relevance, bad_matches = service._score_relevance(
        asset,
        "Morning Minute: Fannie Mae Accepts Crypto for Mortgages",
        "Download on Apple Podcasts and Spotify.",
        "This article is unrelated to the company being tracked.",
    )
    good_relevance, good_matches = service._score_relevance(
        asset,
        "Apple shares rise after iPhone demand improves",
        "Analysts upgraded Apple after stronger iPhone sales.",
        "Apple stock rallied as iPhone and services revenue beat expectations.",
    )

    assert bad_relevance == 0.0
    assert bad_matches == []
    assert good_relevance > 0.0
    assert "apple" in good_matches


def test_dedupe_scored_articles_collapses_duplicate_urls():
    service = MessageIntelligenceService()
    published_at = datetime.now(timezone.utc)
    article = dict(
        title="Apple earnings beat expectations",
        summary="Apple shares rose after earnings.",
        body="Apple shares rose after earnings.",
        url="https://example.com/apple-story",
        canonical_url="https://example.com/apple-story",
        source="Example",
        published_at=published_at,
        matched_aliases=["apple"],
    )
    deduped = service._dedupe_scored_articles(
        [
            service._row_to_scored_article(
                normalize_asset_query("AAPL", asset_type="stock"),
                {
                    "news_id": 1,
                    "title": article["title"],
                    "news_content": article["body"],
                    "published_at": article["published_at"],
                    "url": article["url"],
                    "source_name": article["source"],
                },
            ),
            service._row_to_scored_article(
                normalize_asset_query("AAPL", asset_type="stock"),
                {
                    "news_id": 2,
                    "title": article["title"],
                    "news_content": article["body"],
                    "published_at": article["published_at"],
                    "url": article["url"],
                    "source_name": article["source"],
                },
            ),
        ]
    )

    assert len(deduped) == 1


def test_feed_item_separates_sentiment_confidence_from_prediction_reliability():
    service = MessageIntelligenceService()
    article = service._row_to_scored_article(
        normalize_asset_query("AAPL", asset_type="stock"),
        {
            "news_id": 1,
            "title": "Apple raises guidance after stronger iPhone demand",
            "news_content": "Apple shares rose after stronger guidance and resilient iPhone demand.",
            "published_at": datetime(2026, 3, 30, 20, 30, tzinfo=timezone.utc),
            "url": "https://example.com/apple-guidance",
            "source_name": "Example",
        },
    )
    article.sentiment_confidence = 0.87
    article.calibrated_confidence = 0.62
    article.expected_next_day_move_24h = 1.1
    article.predicted_move_interval_low_24h = -0.4
    article.predicted_move_interval_high_24h = 2.6
    article.prediction_interval_confidence_level = 0.8
    article.price_response_source = "polygon:next_trading_day_close"

    feed_item = article.to_feed_item()

    assert feed_item["confidence"] == 0.87
    assert feed_item["sentiment_confidence"] == 0.87
    assert feed_item["prediction_reliability"] == 0.62
    assert feed_item["predicted_move_interval_low"] == -0.4
    assert feed_item["predicted_move_interval_high"] == 2.6
    assert feed_item["prediction_horizon_label"] == "next trading day close"


def test_daily_auto_refresh_waits_for_noon_and_only_runs_once(monkeypatch):
    service = MessageIntelligenceService()
    asset = normalize_asset_query("BTC", asset_type="crypto")
    shanghai = ZoneInfo("Asia/Shanghai")

    monkeypatch.setattr(
        service,
        "_load_refresh_state",
        lambda *_args, **_kwargs: {"status": "idle", "task_type": "news_refresh", "reason": None},
    )

    monkeypatch.setattr(service, "_local_now", lambda: datetime(2026, 3, 30, 11, 30, tzinfo=shanghai))
    waiting_state = service._load_auto_refresh_state(asset, lookback_hours=96)
    assert waiting_state["status"] == "waiting_for_window"
    assert service._should_queue_daily_auto_refresh(waiting_state) is False

    monkeypatch.setattr(service, "_local_now", lambda: datetime(2026, 3, 30, 12, 30, tzinfo=shanghai))
    ready_state = service._load_auto_refresh_state(asset, lookback_hours=96)
    assert ready_state["status"] == "idle"
    assert ready_state["window_open"] is True
    assert ready_state["today_attempted"] is False
    assert service._should_queue_daily_auto_refresh(ready_state) is True

    monkeypatch.setattr(
        service,
        "_load_refresh_state",
        lambda *_args, **_kwargs: {
            "status": "updated",
            "task_type": "news_refresh",
            "reason": "auto_daily:20260330",
            "updated_at": "2026-03-30T12:45:00+08:00",
        },
    )
    completed_state = service._load_auto_refresh_state(asset, lookback_hours=96)
    assert completed_state["status"] == "updated"
    assert completed_state["today_attempted"] is True
    assert service._should_queue_daily_auto_refresh(completed_state) is False


def test_get_news_page_reads_saved_results_and_attaches_auto_refresh(monkeypatch):
    service = MessageIntelligenceService()
    saved_bundle = {
        "success": True,
        "module": "news",
        "asset": normalize_asset_query("AAPL", asset_type="stock").to_dict(),
        "coverage_status": "low_coverage",
        "summary": {
            "asset_sentiment": {
                "average_sentiment": 0.15,
                "matched_articles": 1,
                "coverage_status": "low_coverage",
                "calibration_status": "complete",
            }
        },
        "coverage": {"source_breakdown": [{"source": "Reuters", "article_count": 1}]},
        "refresh": {"status": "idle"},
    }

    monkeypatch.setattr(
        service,
        "_load_page_bundle",
        lambda **_kwargs: {
            **saved_bundle,
            "items": [{"title": "Apple news", "source": "Reuters"}],
            "count": 1,
            "auto_refresh": {"status": "waiting_for_window", "today_attempted": False},
        },
    )

    result = service.get_news_page(asset="AAPL", asset_type="stock", auto_refresh=True)

    assert result["items"][0]["source"] == "Reuters"
    assert result["auto_refresh"]["status"] == "waiting_for_window"
    assert result["refresh"]["status"] == "idle"


def test_load_best_available_matched_articles_uses_buffer_when_recent_window_is_empty(monkeypatch):
    service = MessageIntelligenceService()
    asset = normalize_asset_query("TSLA", asset_type="stock")
    fallback_article = service._row_to_scored_article(
        asset,
        {
            "news_id": 999,
            "title": "Tesla volatility cools after delivery concerns fade",
            "news_content": "Tesla shares and Tesla stock remained in focus as investors reassessed delivery expectations.",
            "published_at": datetime(2026, 3, 26, 22, 30, tzinfo=timezone.utc),
            "url": "https://example.com/tesla-buffered-story",
            "source_name": "Example",
        },
    )

    calls = {"count": 0}

    def fake_load_scored_articles(*_args, **_kwargs):
        calls["count"] += 1
        return [] if calls["count"] == 1 else [fallback_article]

    monkeypatch.setattr(service, "_load_scored_articles", fake_load_scored_articles)

    articles, buffered = service._load_best_available_matched_articles(asset, lookback_hours=96, limit=25)

    assert len(articles) == 1
    assert articles[0].canonical_asset == "TSLA"
    assert buffered["used"] is True
    assert buffered["fallback_lookback_hours"] == 168
    assert buffered["buffered_article_count"] == 1


def test_task_type_for_module_keeps_news_default_and_scopes_other_modules():
    assert task_type_for_module("news", "refresh") == "refresh"
    assert task_type_for_module("government", "refresh") == "government_refresh"
    assert task_type_for_module("social", "impact_enrichment") == "social_impact_enrichment"


def test_build_message_article_key_prefixes_non_news_modules():
    published_at = datetime(2026, 4, 1, 12, 0, tzinfo=timezone.utc)
    news_key = build_message_article_key(
        "news",
        canonical_url="https://example.com/story",
        title="Example story",
        published_at=published_at,
        domain="example.com",
        build_article_key_fn=lambda **_kwargs: "base-key",
    )
    social_key = build_message_article_key(
        "social",
        canonical_url="https://example.com/story",
        title="Example story",
        published_at=published_at,
        domain="example.com",
        build_article_key_fn=lambda **_kwargs: "base-key",
    )

    assert news_key == "base-key"
    assert social_key == "social:base-key"


def test_social_word_cloud_and_module_insights_prioritize_cluster_terms():
    asset = normalize_asset_query("BTC", asset_type="crypto")
    rows = [
        {
            "title": "Bitcoin ETF demand jumps on Reddit",
            "news_content": "ETF inflows and breakout chatter dominate the thread.",
            "raw_payload": {
                "message_module_metadata": {
                    "word_terms": ["etf", "breakout", "inflows"],
                }
            },
        },
        {
            "title": "Bitcoin holders discuss ETF flows",
            "news_content": "Breakout setups and inflows keep appearing.",
            "raw_payload": {
                "message_module_metadata": {
                    "word_terms": ["etf", "breakout"],
                }
            },
        },
    ]

    word_cloud = build_social_word_cloud(asset, rows, limit=6)
    article = type(
        "Article",
        (),
        {
            "module_metadata": {
                "platform": "reddit",
                "post_count": 6,
                "attention_pulse": 1.22,
                "engagement_score": 2.4,
                "word_terms": ["etf", "breakout", "inflows"],
            }
        },
    )()
    insights = build_social_module_insights([article])

    assert word_cloud
    assert word_cloud[0]["text"] in {"etf", "breakout"}
    assert insights["post_volume"] == 6
    assert insights["top_platforms"][0]["platform"] == "reddit"
    assert insights["word_cloud"][0]["text"] == "etf"


def test_facebook_social_source_is_optional_without_credentials(monkeypatch):
    monkeypatch.delenv("FACEBOOK_PAGE_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("FACEBOOK_PAGE_IDS", raising=False)
    asset = normalize_asset_query("AAPL", asset_type="stock")

    assert _fetch_live_facebook_rows(
        asset,
        since=datetime.now(timezone.utc),
        profile={"keywords": ["aapl", "apple stock"]},
        limit=5,
    ) == []


def test_facebook_social_source_normalizes_page_posts(monkeypatch):
    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "data": [
                    {
                        "id": "page-1_post-1",
                        "message": "Apple earnings guidance improves after stronger iPhone demand.",
                        "created_time": "2026-07-25T01:00:00+0000",
                        "permalink_url": "https://www.facebook.com/page-1/posts/post-1",
                        "shares": {"count": 3},
                        "likes": {"summary": {"total_count": 12}},
                        "comments": {
                            "summary": {"total_count": 2},
                            "data": [
                                {
                                    "id": "comment-1",
                                    "message": "Guidance looks bullish.",
                                    "created_time": "2026-07-25T01:05:00+0000",
                                    "like_count": 2,
                                }
                            ],
                        },
                    }
                ]
            }

    monkeypatch.setenv("FACEBOOK_PAGE_ACCESS_TOKEN", "test-token")
    monkeypatch.setenv("FACEBOOK_PAGE_IDS", "page-1")
    monkeypatch.setattr(
        "application.services.messages.module_intelligence.requests.get",
        lambda *_args, **_kwargs: Response(),
    )
    asset = normalize_asset_query("AAPL", asset_type="stock")
    rows = _fetch_live_facebook_rows(
        asset,
        since=datetime(2026, 7, 25, tzinfo=timezone.utc),
        profile={"keywords": ["aapl", "apple stock"]},
        limit=5,
    )

    assert len(rows) == 1
    assert rows[0]["source_name"] == "Facebook"
    assert rows[0]["raw_payload"]["platform"] == "facebook"
    assert rows[0]["raw_payload"]["score"] == 15
    assert rows[0]["raw_payload"]["num_comments"] == 2
    assert rows[0]["comments"][0]["body"] == "Guidance looks bullish."


def test_social_sanitizers_strip_boilerplate_before_scoring():
    body = (
        "Bitcoin miners are seeing margin pressure after the latest CPI print. "
        "Join my VIP Telegram for free signals. This stream is for educational purposes only. "
        "Not financial advice. ETF flows are still improving."
    )
    comments = "ETF demand looks real | Join our Discord now | do your own research | miners still under pressure"

    cleaned_body = _sanitize_social_body(
        title="Bitcoin reacts to CPI and ETF flows",
        body=body,
        platform="youtube",
    )
    cleaned_comments = _sanitize_social_comments(comments, platform="youtube")

    assert "telegram" not in cleaned_body.lower()
    assert "not financial advice" not in cleaned_body.lower()
    assert "discord" not in cleaned_comments.lower()
    assert "miners are seeing margin pressure" in cleaned_body.lower()
    assert "miners still under pressure" in cleaned_comments.lower()
