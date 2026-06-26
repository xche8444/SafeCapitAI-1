"""Routes for social / news data proxies."""
import logging
import os
import sys
import time

import requests as req
from flask import Blueprint, jsonify, request

social_bp = Blueprint("social", __name__)
logger = logging.getLogger(__name__)

_news_cache: dict = {}
NEWS_CACHE_TTL = 900  # 15 minutes


def _ensure_news_analysis_on_path() -> None:
    """Make `news_analysis.*` importable from this routes module."""
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if root not in sys.path:
        sys.path.insert(0, root)


def _load_news_data(symbol: str) -> dict:
    """Fetch a symbol's latest news from the news DB and compute a sentiment
    score (English). Returns {"articles": [...], "score": float}."""
    db_url = os.getenv("DATABASE_URL_NEWS")
    if not db_url:
        return {"articles": [], "score": 0.5}
    try:
        from sqlalchemy import create_engine, text
        engine = create_engine(db_url)
        with engine.connect() as conn:
            sql = text("SELECT title, source, url, published_at, fetched_at, content FROM news_cache WHERE ticker = :symbol ORDER BY fetched_at DESC LIMIT 10")
            rows = conn.execute(sql, {"symbol": symbol}).mappings().all()

        result = [
            {
                "title": r["title"] or "",
                "source": r["source"] or "News",
                "url": r["url"] or "",
                "time": r["published_at"] or r["fetched_at"] or "",
                "description": r["content"] or "",
            }
            for r in rows
        ]

        try:
            _ensure_news_analysis_on_path()
            from news_analysis.sentiment.vader_model import VaderModel
            from news_analysis.aggregator import aggregate_scores
            if not hasattr(social_bp, 'finbert'):
                social_bp.finbert = VaderModel()
            scores = [
                social_bp.finbert.score_text((item["title"] or "") + ". " + (item["description"] or ""))
                for item in result
            ]
            total_score = aggregate_scores(scores).get("total_score", 0.5000)
        except Exception as e:
            print("FinBERT error:", e)
            total_score = 0.5000

        return {"articles": result, "score": total_score}
    except Exception as e:
        print("News error:", e)
        return {"articles": [], "score": 0.5}


@social_bp.route("/news")
def get_news():
    symbol = request.args.get("symbol", "AAPL").upper()
    lang = request.args.get("lang", "en")
    lang_key = "en" if lang in ("en", "en-US", "") else lang
    now = time.time()

    def apply_translation(original_data):
        if lang_key == "en":
            return original_data
        try:
            import copy
            from deep_translator import GoogleTranslator
            target = "zh-CN" if "zh" in lang_key.lower() else lang_key
            translator = GoogleTranslator(source='auto', target=target)
            new_data = copy.deepcopy(original_data)
            for item in new_data.get("articles", []):
                if item.get("title"): item["title"] = translator.translate(item["title"])
                if item.get("description"): item["description"] = translator.translate(item["description"])
            return new_data
        except Exception as e:
            print("Translation error:", e)
            return original_data

    # 1. Translated-result cache: a hit skips BOTH the DB fetch and re-translation
    #    (previously every non-English request re-translated, ~2-3s each time).
    cache_key = f"{symbol}:{lang_key}"
    cached = _news_cache.get(cache_key)
    if cached and (now - cached["timestamp"]) < NEWS_CACHE_TTL:
        return jsonify(cached["data"])

    # 2. English base: reuse if fresh so multiple languages share one DB read.
    base = _news_cache.get(f"{symbol}:en")
    if base and (now - base["timestamp"]) < NEWS_CACHE_TTL:
        data_en = base["data"]
    else:
        data_en = _load_news_data(symbol)
        _news_cache[f"{symbol}:en"] = {"data": data_en, "timestamp": now}

    # 3. Translate (if needed), cache the translated result, return.
    data = apply_translation(data_en)
    _news_cache[cache_key] = {"data": data, "timestamp": now}
    return jsonify(data)


@social_bp.route("/reddit")
def get_reddit():
    symbol = request.args.get("symbol", "AAPL")
    lang = request.args.get("lang", "en")
    
    url = f"https://www.reddit.com/search.json?q={symbol}%20stock&sort=new&limit=10"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    try:
        res = req.get(url, headers=headers)
        if res.status_code != 200:
            return jsonify([])
        posts = res.json().get("data", {}).get("children", [])
        
        result = [
            {
                "title": p["data"].get("title"), "subreddit": p["data"].get("subreddit"),
                "upvotes": p["data"].get("ups"), "comments": p["data"].get("num_comments"),
                "url": "https://reddit.com" + p["data"].get("permalink", ""),
            }
            for p in posts
        ]

        if lang not in ("en", "en-US", ""):
            try:
                from deep_translator import GoogleTranslator
                target = "zh-CN" if "zh" in lang.lower() else lang
                translator = GoogleTranslator(source='auto', target=target)
                for item in result:
                    if item.get("title"):
                        item["title"] = translator.translate(item["title"])
            except Exception as e:
                print("Reddit translation error:", e)

        return jsonify(result)
    except Exception as e:
        print("Reddit error:", e)
        return jsonify([])

@social_bp.route("/x_posts")
def get_x_posts():
    symbol = request.args.get("symbol", "AAPL")
    lang = request.args.get("lang", "en")
    
    db_url = os.getenv("DATABASE_URL_NEWS")
    if not db_url:
        return jsonify([])
        
    try:
        from sqlalchemy import create_engine, text
        engine = create_engine(db_url)
        with engine.connect() as conn:
            sql = text("SELECT post_id, clean_text, like_count, reply_count FROM x_stock_posts WHERE ticker = :symbol ORDER BY created_at DESC LIMIT 10")
            rows = conn.execute(sql, {"symbol": symbol}).mappings().all()
            
        result = [
            {
                "title": r["clean_text"],
                "subreddit": "X",
                "upvotes": r["like_count"] or 0,
                "comments": r["reply_count"] or 0,
                "url": f"https://x.com/i/web/status/{r['post_id']}",
            }
            for r in rows
        ]

        # Calculate sentiment score using FinBERT
        try:
            import sys
            root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            if root not in sys.path:
                sys.path.insert(0, root)
                
            from news_analysis.sentiment.vader_model import VaderModel
            from news_analysis.aggregator import aggregate_scores
            
            # Lazy init on the blueprint to avoid loading on import
            if not hasattr(social_bp, 'finbert'):
                social_bp.finbert = VaderModel()
            
            scores = []
            for item in result:
                text = item["title"] or ""
                scores.append(social_bp.finbert.score_text(text))
            
            agg_result = aggregate_scores(scores)
            total_score = agg_result.get("total_score", 0.5000)
        except Exception as e:
            print("FinBERT error:", e)
            total_score = 0.5000

        data = {
            "posts": result,
            "score": total_score
        }

        if lang not in ("en", "en-US", ""):
            try:
                from deep_translator import GoogleTranslator
                target = "zh-CN" if "zh" in lang.lower() else lang
                translator = GoogleTranslator(source='auto', target=target)
                for item in data["posts"]:
                    if item.get("title"):
                        item["title"] = translator.translate(item["title"])
            except Exception as e:
                print("X translation error:", e)

        return jsonify(data)
    except Exception as e:
        print("X error:", e)
        return jsonify({"posts": [], "score": 0.5})


# =============================================================================
# Live-refresh endpoints (called by the "Run live ... analysis" buttons)
# =============================================================================

@social_bp.route("/refresh/news", methods=["POST"])
def refresh_news():
    """Pull last few days of news for one ticker, insert new ones into DB.

    Idempotent: ON CONFLICT DO NOTHING on URL ensures no duplicates.
    Returns counts of fetched and newly-inserted articles.
    """
    symbol = (request.args.get("symbol") or request.json.get("symbol") if request.is_json else request.args.get("symbol", "AAPL")).upper()

    _ensure_news_analysis_on_path()
    try:
        from news_analysis.fetcher.news_pipeline import fetch_company_content, COMPANIES
        from news_analysis.fetcher.news_cache import insert_news_cache_batch

        company = next((c for c in COMPANIES if c["ticker"] == symbol), None)
        if company is None:
            return jsonify({"ok": False, "error": f"ticker {symbol} not in news pipeline config"}), 400

        rows = fetch_company_content(company)
        inserted = insert_news_cache_batch(rows) if rows else 0
        # Invalidate every language variant for this symbol so the next /news
        # read (any lang) re-fetches and re-translates the new rows.
        for _k in [k for k in _news_cache if k.startswith(f"{symbol}:")]:
            _news_cache.pop(_k, None)

        # Re-score this ticker's news with the agent (fresh window_end = now).
        agent_summary = None
        try:
            from news_analysis.agent.backfill import score_ticker
            from news_analysis.agent.scorer import AgentScorer
            scorer = AgentScorer()
            agent_res = score_ticker(scorer, symbol, days_back=7, force=True, sources=("news",))
            agent_summary = agent_res.get("news")
        except Exception as agent_exc:
            logger.warning("agent re-score failed for %s: %s", symbol, agent_exc)

        return jsonify({
            "ok": True, "symbol": symbol,
            "fetched": len(rows or []), "inserted": inserted,
            "agent": agent_summary,
        })
    except Exception as exc:
        logger.exception("refresh_news failed for %s: %s", symbol, exc)
        return jsonify({"ok": False, "error": str(exc)}), 500


@social_bp.route("/refresh/social", methods=["POST"])
def refresh_social():
    """Pull latest Reddit + StockTwits messages for one ticker.

    Both sources dedup on insert. Returns per-source insert counts.
    """
    symbol = (request.args.get("symbol") or "AAPL").upper()
    days_back = int(request.args.get("days_back", 3))

    _ensure_news_analysis_on_path()
    result: dict = {"ok": True, "symbol": symbol}
    try:
        from news_analysis.fetcher.reddit_pipeline import fetch_for_ticker as fetch_reddit
        result["reddit_inserted"] = fetch_reddit(symbol, days_back=days_back)
    except Exception as exc:
        logger.exception("refresh_social reddit failed for %s: %s", symbol, exc)
        result["reddit_inserted"] = -1
        result["reddit_error"] = str(exc)

    try:
        from news_analysis.fetcher.stocktwits_pipeline import fetch_for_ticker as fetch_st
        result["stocktwits_inserted"] = fetch_st(symbol)
    except Exception as exc:
        logger.exception("refresh_social stocktwits failed for %s: %s", symbol, exc)
        result["stocktwits_inserted"] = -1
        result["stocktwits_error"] = str(exc)

    # Re-score this ticker's social with the agent now that fresh posts are in
    try:
        from news_analysis.agent.backfill import score_ticker
        from news_analysis.agent.scorer import AgentScorer
        scorer = AgentScorer()
        agent_res = score_ticker(scorer, symbol, days_back=days_back, force=True, sources=("social",))
        result["agent"] = agent_res.get("social")
    except Exception as agent_exc:
        logger.warning("agent re-score failed for %s: %s", symbol, agent_exc)

    return jsonify(result)
