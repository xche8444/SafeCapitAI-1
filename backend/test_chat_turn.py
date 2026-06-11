"""Unit tests for application/services/chat_turn — no network, no DB.

Run: cd backend && python -m pytest test_chat_turn.py -v
"""

import asyncio
import os

import pytest

from application.services.chat_turn import AnonQuota, ChatTurnDeps, ChatTurnRequest, ChatTurnService
from application.services.chat_turn import intent as intent_mod
from application.services.chat_turn.evidence import plan_sources


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def run(coro):
    return asyncio.run(coro)


def make_deps(**overrides):
    async def ok_price(ticker, market):
        return {"success": True, "data": {"price": 67240.5, "change_24h_percent": 2.1, "rsi": 58}}

    async def ok_news(asset, asset_type):
        # Real API shape: sentiment nested under summary.asset_sentiment.
        return {
            "coverage_status": "ok",
            "summary": {"asset_sentiment": {"sentiment_label": "positive", "average_sentiment": 0.17, "article_count": 24}},
            "feed_preview": [{"title": "headline", "url": "https://example.com"}],
        }

    async def ok_social(asset, asset_type):
        return {
            "coverage_status": "ok",
            "summary": {"general_social_sentiment": {"sentiment_label": "neutral", "average_sentiment": 0.0, "article_count": 40}},
        }

    async def ok_gov(asset, asset_type):
        return {
            "coverage_status": "ok",
            "summary": {"asset_sentiment": {"sentiment_label": "neutral", "average_sentiment": 0.0, "article_count": 5}},
        }

    async def ok_whale():
        return {"transactions": [{"value": 120}, {"value": 300}]}

    async def ok_shake():
        return {"assets": [{"name": "Bitcoin"}, {"name": "Gold"}]}

    async def ok_search(query, market, limit):
        return {"results": [{"symbol": query.upper(), "name": f"{query} Corp", "category": "stock"}]}

    deps = dict(
        fetch_price=ok_price,
        fetch_news_summary=ok_news,
        fetch_social_summary=ok_social,
        fetch_government_summary=ok_gov,
        fetch_whale=ok_whale,
        fetch_shake_summary=ok_shake,
        search_assets=ok_search,
        llm_conclusion=None,
    )
    deps.update(overrides)
    return ChatTurnDeps(**deps)


def make_request(message, **kwargs):
    return ChatTurnRequest(message=message, **kwargs)


def answer(service, message, *, authenticated=True, anon_id=None, **kwargs):
    return run(
        service.run_turn(make_request(message, **kwargs), authenticated=authenticated, anon_id=anon_id)
    )


# ---------------------------------------------------------------------------
# intent classification
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "message,expected_type,expected_topic",
    [
        ("what's the price of bitcoin", "asset_focus", "price"),
        ("why did ETH drop today", "asset_focus", "news"),
        ("is BTC risky right now", "risk_check", "overview"),
        ("how is the economy doing", "macro_overview", "macro"),
        ("show whale activity", "asset_focus", "whale"),
        ("tell me about apple", "asset_overview", "overview"),
    ],
)
def test_intent_classification(message, expected_type, expected_topic):
    result = intent_mod.classify(message)
    assert result["type"] == expected_type
    assert expected_topic in result["topics"]


# ---------------------------------------------------------------------------
# fan-out matrix
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "market,topics,expected,unexpected",
    [
        ("crypto", ["overview"], ["price", "news", "social", "whale", "shake"], ["government"]),
        ("stock", ["overview"], ["price", "news", "social", "shake"], ["whale", "government"]),
        ("forex", ["overview"], ["price", "government", "shake"], ["whale", "social"]),
        ("futures", ["overview"], ["price", "news", "government", "shake"], ["whale"]),
        (None, ["overview"], ["news", "social", "government", "shake"], ["price", "whale"]),
        ("stock", ["news"], ["price", "news"], ["social", "whale"]),
    ],
)
def test_plan_sources(market, topics, expected, unexpected):
    sources = plan_sources(market, topics)
    for source in expected:
        assert source in sources, f"{source} missing for {market}/{topics}"
    for source in unexpected:
        assert source not in sources, f"{source} unexpected for {market}/{topics}"


# ---------------------------------------------------------------------------
# quota
# ---------------------------------------------------------------------------

def test_quota_window():
    quota = AnonQuota(limit=3)
    results = [quota.check_and_increment("anon-1") for _ in range(4)]
    assert [r[0] for r in results] == [True, True, True, False]
    assert results[2][1] == 0  # remaining after 3rd
    # Different id unaffected
    assert quota.check_and_increment("anon-2")[0] is True


def test_quota_peek_does_not_consume():
    quota = AnonQuota(limit=3)
    assert quota.peek("anon-x")[0] == 3
    quota.check_and_increment("anon-x")
    assert quota.peek("anon-x")[0] == 2
    assert quota.peek("anon-x")[0] == 2


# ---------------------------------------------------------------------------
# full turns
# ---------------------------------------------------------------------------

def test_answer_turn_btc_overview():
    service = ChatTurnService(make_deps(), AnonQuota(limit=3))
    result = answer(service, "how is bitcoin doing today?")
    assert result["kind"] == "answer"
    assert result["asset"]["symbol"] == "BTC"
    assert result["asset"]["market"] == "crypto"
    ids = {b["id"] for b in result["evidence"]}
    assert {"price", "news", "social", "whale", "shake"} <= ids
    assert all(b["status"] == "ok" for b in result["evidence"])
    assert result["conclusion"]["mode"] == "template"
    assert "67,240" in result["conclusion"]["body_markdown"] or "67240" in result["conclusion"]["body_markdown"]
    assert result["follow_ups"]
    assert result["actions"]


def test_whale_excluded_for_non_btc():
    service = ChatTurnService(make_deps())
    result = answer(service, "tell me about ethereum")
    ids = {b["id"] for b in result["evidence"]}
    assert "whale" not in ids


def test_partial_failure_never_kills_turn():
    async def broken_news(asset, asset_type):
        raise RuntimeError("upstream exploded")

    async def slow_social(asset, asset_type):
        await asyncio.sleep(10)  # > adapter timeout

    # patch timeout small for test speed
    from application.services.chat_turn import evidence as ev

    original_timeout = ev.ADAPTER_TIMEOUT_SECONDS
    ev.ADAPTER_TIMEOUT_SECONDS = 0.2
    try:
        service = ChatTurnService(make_deps(fetch_news_summary=broken_news, fetch_social_summary=slow_social))
        result = answer(service, "how is bitcoin doing?")
    finally:
        ev.ADAPTER_TIMEOUT_SECONDS = original_timeout

    assert result["kind"] == "answer"
    by_id = {b["id"]: b for b in result["evidence"]}
    assert by_id["news"]["status"] == "error"
    assert "exploded" in by_id["news"]["error"]
    assert by_id["social"]["status"] == "timeout"
    assert by_id["price"]["status"] == "ok"
    # degraded sources are named in the template conclusion
    assert "news" in result["conclusion"]["body_markdown"]


def test_forced_failures_env(monkeypatch):
    monkeypatch.setenv("CHAT_TURN_FAIL_SOURCES", "news,social")
    service = ChatTurnService(make_deps())
    result = answer(service, "how is bitcoin doing?")
    by_id = {b["id"]: b for b in result["evidence"]}
    assert by_id["news"]["status"] == "error"
    assert by_id["social"]["status"] == "error"
    assert by_id["price"]["status"] == "ok"


def test_disambiguation_on_multi_market_matches():
    async def multi_search(query, market, limit):
        return {
            "results": [
                {"symbol": "GOLD", "name": "Barrick Gold", "category": "stocks"},
                {"symbol": "XAU/USD", "name": "Gold Spot", "category": "futures"},
            ]
        }

    service = ChatTurnService(make_deps(search_assets=multi_search))
    result = answer(service, "what about GLD futures vs miners?")
    # GLD resolves via search → two markets → disambiguation
    assert result["kind"] == "disambiguation"
    assert len(result["choices"]) == 2


def test_selected_choice_wins():
    service = ChatTurnService(make_deps())
    result = answer(
        service,
        "what about GLD?",
        context={"selected_choice": {"symbol": "XAU/USD", "market": "futures", "name": "Gold Spot"}},
    )
    assert result["kind"] == "answer"
    assert result["asset"]["symbol"] == "XAU/USD"
    assert result["asset"]["market"] == "futures"


def test_lowercase_bare_ticker_resolves():
    # Regression: "nvda" must resolve to NVDA, not inherit the previous asset.
    async def search(query, market, limit):
        assert query == "NVDA"
        return {"results": [{"ticker": "NVDA", "name": "NVIDIA Corporation", "category": "stock"}]}

    service = ChatTurnService(make_deps(search_assets=search))
    result = answer(
        service,
        "nvda",
        context={"active_asset": {"symbol": "AAPL", "market": "stock", "name": "Apple Inc"}},
    )
    assert result["kind"] == "answer"
    assert result["asset"]["symbol"] == "NVDA"


def test_conversational_message_does_not_inherit_asset():
    # Regression: "can u chat with me" must NOT return the previous asset's snapshot.
    async def empty_search(query, market, limit):
        return {"results": []}

    service = ChatTurnService(make_deps(search_assets=empty_search))
    result = answer(
        service,
        "can u chat with me",
        context={"active_asset": {"symbol": "AAPL", "market": "stock", "name": "Apple Inc"}},
    )
    assert result["kind"] == "clarify"


def test_macro_turn_without_asset():
    service = ChatTurnService(make_deps())
    result = answer(service, "how is the economy and overall market doing?")
    assert result["kind"] == "answer"
    assert result["asset"] is None
    ids = {b["id"] for b in result["evidence"]}
    assert "government" in ids
    assert "price" not in ids


@pytest.mark.parametrize("greeting", ["hi", "hey", "hello", "yo", "你好", "您好", "thanks"])
def test_greetings_get_conversational_reply(greeting):
    # Regression: greetings must NOT disambiguate into tickers, and should get
    # a warm conversational reply (not a cold clarify card).
    async def search(query, market, limit):
        raise AssertionError(f"search should not be called for greeting {query!r}")

    service = ChatTurnService(make_deps(search_assets=search))
    result = answer(service, greeting)
    assert result["kind"] == "conversational"
    assert result["conclusion"]["body_markdown"]
    assert result["follow_ups"]


def test_greeting_reply_localized():
    service = ChatTurnService(make_deps())
    zh = answer(service, "你好")
    assert "Copilot" in zh["conclusion"]["body_markdown"] and "比特币" in zh["follow_ups"][0]
    en = answer(service, "hello")
    assert "copilot" in en["conclusion"]["body_markdown"].lower()


def test_clarify_on_gibberish():
    async def empty_search(query, market, limit):
        return {"results": []}

    service = ChatTurnService(make_deps(search_assets=empty_search))
    result = answer(service, "hello there friend")
    assert result["kind"] == "clarify"
    assert result["follow_ups"]


def test_follow_up_carries_active_asset():
    service = ChatTurnService(make_deps())
    result = answer(
        service,
        "why did it drop?",
        context={"active_asset": {"symbol": "ETH", "market": "crypto", "name": "Ethereum"}},
    )
    assert result["kind"] == "answer"
    assert result["asset"]["symbol"] == "ETH"


# ---------------------------------------------------------------------------
# anonymous quota integration
# ---------------------------------------------------------------------------

def test_anonymous_three_turns_then_wall():
    service = ChatTurnService(make_deps(), AnonQuota(limit=3))
    for i in range(3):
        result = answer(service, "how is bitcoin?", authenticated=False, anon_id="cookie-1")
        assert result["kind"] == "answer"
        assert result["quota"]["remaining"] == 2 - i
    walled = answer(service, "how is bitcoin?", authenticated=False, anon_id="cookie-1")
    assert walled["kind"] == "limit_reached"
    assert walled["quota"]["remaining"] == 0
    assert walled["evidence"] == []  # zero upstream calls after the wall
    # different visitor unaffected
    fresh = answer(service, "how is bitcoin?", authenticated=False, anon_id="cookie-2")
    assert fresh["kind"] == "answer"


def test_clarify_and_disambiguation_do_not_consume_quota():
    async def empty_search(query, market, limit):
        return {"results": []}

    quota = AnonQuota(limit=3)
    service = ChatTurnService(make_deps(search_assets=empty_search), quota)
    # Gibberish (clarify) — free, repeated well past the limit.
    for _ in range(5):
        result = answer(service, "hello there friend", authenticated=False, anon_id="c-free")
        assert result["kind"] == "clarify"
    assert quota.peek("c-free")[0] == 3  # untouched

    async def multi_search(query, market, limit):
        return {
            "results": [
                {"symbol": "GOLD", "name": "Barrick Gold", "category": "stocks"},
                {"symbol": "XAU/USD", "name": "Gold Spot", "category": "futures"},
            ]
        }

    service2 = ChatTurnService(make_deps(search_assets=multi_search), quota)
    result = answer(service2, "what about GLD?", authenticated=False, anon_id="c-free")
    assert result["kind"] == "disambiguation"
    assert quota.peek("c-free")[0] == 3  # still untouched
    # The actual answer turn (after choosing) is the one that charges.
    result = answer(
        service2,
        "what about GLD?",
        authenticated=False,
        anon_id="c-free",
        context={"selected_choice": {"symbol": "XAU/USD", "market": "futures", "name": "Gold Spot"}},
    )
    assert result["kind"] == "answer"
    assert quota.peek("c-free")[0] == 2


def test_authenticated_unlimited():
    service = ChatTurnService(make_deps(), AnonQuota(limit=1))
    for _ in range(5):
        result = answer(service, "how is bitcoin?", authenticated=True)
        assert result["kind"] == "answer"
        assert result["quota"]["authenticated"] is True


# ---------------------------------------------------------------------------
# Tier-1 LLM flag + degradation
# ---------------------------------------------------------------------------

def test_llm_conclusion_when_flag_on(monkeypatch):
    monkeypatch.setenv("CHAT_TIER1_LLM", "true")

    async def fake_llm(payload):
        assert payload["evidence"], "llm must receive ok evidence"
        return {"headline": "BTC steady", "body": "Bitcoin trades at $67,240, up 2.1%.", "model": "deepseek-proxy"}

    service = ChatTurnService(make_deps(llm_conclusion=fake_llm))
    result = answer(service, "how is bitcoin doing?")
    assert result["conclusion"]["mode"] == "llm"
    assert result["conclusion"]["model"] == "deepseek-proxy"
    assert "67,240" in result["conclusion"]["body_markdown"]


def test_llm_failure_degrades_to_template(monkeypatch):
    monkeypatch.setenv("CHAT_TIER1_LLM", "true")

    async def broken_llm(payload):
        raise ConnectionError("proxy down")

    service = ChatTurnService(make_deps(llm_conclusion=broken_llm))
    result = answer(service, "how is bitcoin doing?")
    assert result["kind"] == "answer"
    assert result["conclusion"]["mode"] == "template"  # silent degradation


# ---------------------------------------------------------------------------
# Tier-2 semantic parsing
# ---------------------------------------------------------------------------

def _semantic_returning(payload_json):
    async def fake(messages):
        return payload_json
    return fake


def test_tier2_not_called_on_cheap_path(monkeypatch):
    # "how is bitcoin" resolves deterministically → semantic parser must NOT run.
    monkeypatch.setenv("CHAT_TIER2_PARSE", "true")
    calls = []

    async def spy(messages):
        calls.append(1)
        return "{}"

    service = ChatTurnService(make_deps(semantic_parse=spy))
    result = answer(service, "how is bitcoin doing today")
    assert result["kind"] == "answer"
    assert result["asset"]["symbol"] == "BTC"
    assert not calls  # cheap path, no LLM parse spent


def test_tier2_conversational(monkeypatch):
    monkeypatch.setenv("CHAT_TIER2_PARSE", "true")

    async def empty_search(q, m, l):
        return {"results": []}

    sem = _semantic_returning('{"kind":"conversational","assets":[],"topics":[],"reply":"I can analyze any asset — try asking about Bitcoin or Apple."}')
    service = ChatTurnService(make_deps(search_assets=empty_search, semantic_parse=sem))
    result = answer(service, "can you actually chat with me about stuff")
    assert result["kind"] == "conversational"
    assert "analyze any asset" in result["conclusion"]["body_markdown"]


def test_tier2_comparison(monkeypatch):
    monkeypatch.setenv("CHAT_TIER2_PARSE", "true")
    sem = _semantic_returning(
        '{"kind":"compare","assets":[{"symbol":"BTC","market":"crypto","name":"Bitcoin"},'
        '{"symbol":"ETH","market":"crypto","name":"Ethereum"}],"topics":["price","news"],"reply":""}'
    )
    service = ChatTurnService(make_deps(semantic_parse=sem))
    result = answer(service, "compare BTC and ETH for me")
    assert result["kind"] == "answer"
    assert result["asset"] is None
    ids = {b["id"] for b in result["evidence"]}
    # namespaced per asset
    assert any(i.startswith("BTC:") for i in ids)
    assert any(i.startswith("ETH:") for i in ids)


def test_tier2_comparison_triggers_on_word_names(monkeypatch):
    # Regression: "compare bitcoin and ethereum" (word names, not tickers) must
    # escalate — deterministic resolve would otherwise pick BTC and fake a vs.
    monkeypatch.setenv("CHAT_TIER2_PARSE", "true")
    seen = {}

    async def sem(messages):
        seen["called"] = True
        return (
            '{"kind":"compare","assets":[{"symbol":"BTC","market":"crypto","name":"Bitcoin"},'
            '{"symbol":"ETH","market":"crypto","name":"Ethereum"}],"topics":["price"],"reply":""}'
        )

    service = ChatTurnService(make_deps(semantic_parse=sem))
    result = answer(service, "compare bitcoin and ethereum, which is riskier")
    assert seen.get("called") is True  # escalated despite BTC resolving deterministically
    assert result["kind"] == "answer"
    ids = {b["id"] for b in result["evidence"]}
    assert any(i.startswith("BTC:") for i in ids) and any(i.startswith("ETH:") for i in ids)


def test_tier2_recovers_asset_cheap_path_missed(monkeypatch):
    monkeypatch.setenv("CHAT_TIER2_PARSE", "true")

    async def empty_search(q, m, l):
        return {"results": []}

    sem = _semantic_returning('{"kind":"asset","assets":[{"symbol":"AAPL","market":"stock","name":"Apple Inc"}],"topics":[],"reply":""}')
    service = ChatTurnService(make_deps(search_assets=empty_search, semantic_parse=sem))
    # A phrasing the keyword router would miss.
    result = answer(service, "the iphone maker, how risky is it lately")
    assert result["kind"] == "answer"
    assert result["asset"]["symbol"] == "AAPL"


def test_tier2_disabled_by_default():
    # Flag off → escalation never happens even with clarify.
    async def empty_search(q, m, l):
        return {"results": []}

    calls = []

    async def spy(messages):
        calls.append(1)
        return "{}"

    service = ChatTurnService(make_deps(search_assets=empty_search, semantic_parse=spy))
    result = answer(service, "tell me something interesting please")
    assert result["kind"] == "clarify"
    assert not calls


def test_llm_skipped_when_flag_off(monkeypatch):
    monkeypatch.delenv("CHAT_TIER1_LLM", raising=False)
    calls = []

    async def spy_llm(payload):
        calls.append(1)
        return {"headline": "x", "body": "y"}

    service = ChatTurnService(make_deps(llm_conclusion=spy_llm))
    result = answer(service, "how is bitcoin doing?")
    assert result["conclusion"]["mode"] == "template"
    assert not calls
