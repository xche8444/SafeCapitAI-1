from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Optional
from zoneinfo import ZoneInfo

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover - lightweight unit tests
    RealDictCursor = None  # type: ignore

try:
    import psycopg2
except Exception:  # pragma: no cover
    psycopg2 = None  # type: ignore

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    def get_cursor(cursor_factory=None):  # type: ignore
        raise RuntimeError("Database dependencies are unavailable")

try:
    from database.scripts.data_ingestion import log_ingestion_job, update_ingestion_job
except Exception:  # pragma: no cover
    def log_ingestion_job(*_args, **_kwargs):  # type: ignore
        return 0, "test-job"

    def update_ingestion_job(*_args, **_kwargs):  # type: ignore
        return None

from application.services.messages.asset_resolver import MessageAssetResolver
from application.services.messages.assets import CanonicalAsset, normalize_asset_query
from application.services.messages.cache import (
    MessageTask,
    DEFAULT_TASK_STALE_MINUTES,
    SCORING_VERSION,
    alias_set_version,
    build_article_key,
    canonical_url_hash,
    ensure_message_impact_schema,
    enqueue_message_task,
    get_domain,
    update_message_task_result,
    normalize_canonical_url,
    title_hash,
)
from application.services.messages.calibration import fit_and_store_calibration, load_calibration_snapshot
from application.services.messages.module_intelligence import (
    build_government_module_insights,
    build_message_article_key,
    build_social_module_insights,
    build_social_signal_rows,
    fetch_government_articles,
    normalize_message_module,
    source_types_for_module,
    task_type_for_module,
    tune_government_article_for_asset,
)

_GOVERNMENT_FEED_COUNTRY_PRIORITY = {
    code: index for index, code in enumerate(
        ["US", "CN", "EZ", "EU", "JP", "IN", "GB", "DE", "FR", "IT", "CA", "KR", "AU", "BR", "CH", "SG", "MX", "ES", "NL", "SA", "TR", "ZA", "NZ"]
    )
}
_GOVERNMENT_FEED_DIRECTNESS_PRIORITY = {
    "official-policy": 0,
    "official-regulation": 1,
    "base-currency-lens": 2,
    "quote-currency-lens": 3,
    "valuation-lens": 4,
    "real-rate-lens": 5,
    "liquidity-lens": 6,
    "commodity-regulation-lens": 7,
    "commodity-lens": 8,
    "policy-lens": 9,
    "growth-lens": 10,
    "macro-lens": 11,
}
_GOVERNMENT_PUBLIC_HOME_PAGES = {
    "US": "https://www.federalreserve.gov/newsevents/pressreleases.htm",
    "CN": "https://www.pbc.gov.cn/en/3688110/index.html",
    "GB": "https://www.bankofengland.co.uk/news",
    "UK": "https://www.bankofengland.co.uk/news",
    "EU": "https://www.ecb.europa.eu/press/html/index.en.html",
    "EZ": "https://www.ecb.europa.eu/press/html/index.en.html",
    "JP": "https://www.boj.or.jp/en/announcements/release_2026/index.htm/",
    "AU": "https://www.rba.gov.au/media-releases/",
    "CH": "https://www.snb.ch/en/media",
    "CA": "https://www.bankofcanada.ca/press/",
    "NZ": "https://www.rbnz.govt.nz/news-and-events/news",
    "SG": "https://www.mas.gov.sg/news/media-releases",
    "TR": "https://www.tcmb.gov.tr/wps/wcm/connect/EN/TCMB+EN/Main+Menu/Announcements/Press+Releases",
}
from application.services.messages.price_response import PriceResponseService
from application.services.messages.scoring import (
    MIN_RELEVANCE_THRESHOLD,
    SentimentResult,
    compute_freshness_score,
    compute_raw_impact,
    compute_relevance,
    detect_event_features,
    fallback_sentiment,
    get_finbert_scorer,
    score_source_credibility,
)
from application.services.messages.sources import DiscoveredArticle, ProviderRunResult, extract_article_text, fetch_news_from_publishers


logger = logging.getLogger(__name__)
_QUOTE_SNAPSHOT_TITLE_RE = re.compile(
    r"^[A-Z0-9.\-\/]{2,15}\s+.+?\s+\d[\d,]*(?:\.\d+)?\s+[+\-]\d[\d,]*(?:\.\d+)?\s+\([+\-]?\d+(?:\.\d+)?%\)$"
)


def _is_deadlock_error(exc: Exception) -> bool:
    if psycopg2 is not None:
        deadlock_error = getattr(getattr(psycopg2, "errors", None), "DeadlockDetected", None)
        if deadlock_error is not None and isinstance(exc, deadlock_error):
            return True
    return "deadlock detected" in str(exc).lower()


def _retry_deadlock(fn, *args, retries: int = 3, delay_seconds: float = 0.2, **kwargs):
    last_error: Optional[Exception] = None
    for attempt in range(retries):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            last_error = exc
            if not _is_deadlock_error(exc) or attempt >= retries - 1:
                raise
            logger.warning(
                "Retrying message operation after database deadlock (attempt %s/%s): %s",
                attempt + 1,
                retries,
                exc,
            )
            time.sleep(delay_seconds * (attempt + 1))
    if last_error is not None:
        raise last_error


def _ensure_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_quote_snapshot_title(title: Optional[str], source: Optional[str] = None) -> bool:
    normalized_title = " ".join((title or "").split())
    if not normalized_title:
        return False
    normalized_source = (source or "").strip().lower()
    if normalized_source not in {"yahoo finance", "marketaux api"} and "usd" not in normalized_title.lower():
        return False
    return bool(_QUOTE_SNAPSHOT_TITLE_RE.match(normalized_title))


def _classify_average_sentiment(score: Optional[float]) -> Optional[str]:
    if score is None:
        return None
    if score > 0.15:
        return "positive"
    if score < -0.15:
        return "negative"
    return "neutral"


def _classify_impact(score: Optional[float]) -> Optional[str]:
    if score is None:
        return None
    if score >= 12:
        return "bullish"
    if score <= -12:
        return "bearish"
    return "neutral"


def _move_horizon_label(asset_type: Optional[str], price_response_source: Optional[str] = None) -> str:
    source = (price_response_source or "").lower()
    if "next_trading_day_close" in source:
        return "next trading day close"
    if (asset_type or "").lower() == "stock":
        return "next trading day close"
    return "rolling 24h"


def _message_asset_lock_params(asset_type: Optional[str], canonical_asset: Optional[str]) -> tuple[str, str]:
    normalized_asset_type = (asset_type or "unknown").strip().lower() or "unknown"
    normalized_asset = (canonical_asset or "*").strip().upper() or "*"
    return ("message-asset-scores", f"{normalized_asset_type}:{normalized_asset}")


def _coerce_payload(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except Exception:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


@dataclass
class ScoredArticle:
    article_id: Optional[int]
    article_key: str
    asset_type: str
    canonical_asset: str
    title: str
    summary: str
    body: str
    url: str
    canonical_url: str
    source: str
    domain: str
    published_at: Optional[datetime]
    title_component: float
    lead_component: float
    body_component: float
    mention_density_component: float
    relevance_score: Optional[float]
    mention_count: int
    matched_aliases: list[str]
    positive: Optional[float]
    negative: Optional[float]
    neutral: Optional[float]
    signed_sentiment: Optional[float]
    sentiment_confidence: Optional[float]
    sentiment_backend: Optional[str]
    sentiment_label: Optional[str]
    positive_event_score: float
    negative_event_score: float
    event_strength: float
    event_direction: int
    matched_positive_events: list[str]
    matched_negative_events: list[str]
    freshness_score: float
    source_credibility: float
    impact_magnitude_raw: Optional[float]
    signed_impact_raw: Optional[float]
    classification_raw: Optional[str]
    impact_magnitude_calibrated: Optional[float]
    signed_impact_calibrated: Optional[float]
    classification_calibrated: Optional[str]
    calibrated_confidence: Optional[float]
    expected_next_day_move_24h: Optional[float]
    regression_beta: Optional[float]
    regression_intercept: Optional[float]
    regression_r2: Optional[float]
    regression_direction_accuracy: Optional[float]
    regression_sample_count: Optional[int]
    scoring_status: str
    pipeline_status: str
    price_response_status: str
    calibration_status: str
    ret_24h: Optional[float] = None
    predicted_move_interval_low_24h: Optional[float] = None
    predicted_move_interval_high_24h: Optional[float] = None
    prediction_interval_confidence_level: Optional[float] = None
    price_response_market_session: Optional[str] = None
    price_response_timing_confidence: Optional[str] = None
    price_response_source: Optional[str] = None
    cache_hit_article: bool = False
    cache_hit_asset: bool = False
    raw_news_id: Optional[int] = None
    clean_news_id: Optional[int] = None
    display_status: str = "visible"
    filter_reason: Optional[str] = None
    message_module: str = "news"
    module_metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def score(self) -> Optional[float]:
        return self.signed_impact_raw

    def to_feed_item(self) -> dict:
        score_value = self.score
        impact_value = self.signed_impact_raw
        prediction_horizon = _move_horizon_label(self.asset_type, self.price_response_source)
        observed_horizon = _move_horizon_label(self.asset_type, self.price_response_source)
        return {
            "article_id": self.article_id,
            "article_key": self.article_key,
            "message_module": self.message_module,
            "asset_type": self.asset_type,
            "canonical_asset": self.canonical_asset,
            "title": self.title,
            "summary": self.summary,
            "body": self.body,
            "url": self.url,
            "canonical_url": self.canonical_url,
            "source": self.source,
            "domain": self.domain,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "relevance": self.relevance_score,
            "relevance_score": self.relevance_score,
            "score": score_value,
            "title_component": self.title_component,
            "lead_component": self.lead_component,
            "body_component": self.body_component,
            "mention_density_component": self.mention_density_component,
            "matched_aliases": self.matched_aliases,
            "mention_count": self.mention_count,
            "sentiment": self.sentiment_label,
            "backend": self.sentiment_backend,
            "positive": self.positive,
            "negative": self.negative,
            "neutral": self.neutral,
            "signed_sentiment": self.signed_sentiment,
            "confidence": self.sentiment_confidence,
            "sentiment_confidence": self.sentiment_confidence,
            "sentiment_score": self.signed_sentiment,
            "sentiment_label": self.sentiment_label,
            "event_impact": round(self.event_direction * self.event_strength, 4),
            "positive_event_score": self.positive_event_score,
            "negative_event_score": self.negative_event_score,
            "event_strength": self.event_strength,
            "event_direction": self.event_direction,
            "matched_positive_events": self.matched_positive_events,
            "matched_negative_events": self.matched_negative_events,
            "freshness_score": self.freshness_score,
            "source_credibility": self.source_credibility,
            "impact": impact_value,
            "magnitude_raw": self.impact_magnitude_raw,
            "signed_raw": self.signed_impact_raw,
            "classification_raw": self.classification_raw,
            "magnitude_calibrated": self.impact_magnitude_calibrated,
            "signed_calibrated": self.signed_impact_calibrated,
            "classification_calibrated": self.classification_calibrated,
            "calibrated_confidence": self.calibrated_confidence,
            "prediction_reliability": self.calibrated_confidence,
            "expected_next_day_move": self.expected_next_day_move_24h,
            "predicted_move_interval_low": self.predicted_move_interval_low_24h,
            "predicted_move_interval_high": self.predicted_move_interval_high_24h,
            "prediction_interval_confidence_level": self.prediction_interval_confidence_level,
            "prediction_horizon_label": prediction_horizon,
            "regression_beta": self.regression_beta,
            "regression_intercept": self.regression_intercept,
            "regression_r2": self.regression_r2,
            "regression_direction_accuracy": self.regression_direction_accuracy,
            "regression_sample_count": self.regression_sample_count,
            "realized_response": self.ret_24h,
            "ret_24h": self.ret_24h,
            "observed_move_horizon_label": observed_horizon,
            "price_response_market_session": self.price_response_market_session,
            "price_response_timing_confidence": self.price_response_timing_confidence,
            "price_response_source": self.price_response_source,
            "status": self.pipeline_status,
            "pipeline_status": self.pipeline_status,
            "scoring_status": self.scoring_status,
            "price_response_status": self.price_response_status,
            "calibration_status": self.calibration_status,
            "cache_hit_article": self.cache_hit_article,
            "cache_hit_asset": self.cache_hit_asset,
            "display_status": self.display_status,
            "filter_reason": self.filter_reason,
            "module_metadata": self.module_metadata,
        }


class MessageIntelligenceService:
    DEFAULT_LOOKBACK_HOURS = 240
    BUFFER_LOOKBACK_HOURS = 240
    AUTO_REFRESH_MAX_AGE_HOURS = 6
    MIN_MATCHED_ARTICLES = 2
    DEFAULT_PAGE_FEED_LIMIT = 25
    REVIEW_ONLY_ALIAS_MAX_ITEMS = 40

    def __init__(self) -> None:
        self._runtime_ready = False
        self._price_response_service = PriceResponseService()
        self._asset_resolver = MessageAssetResolver()
        tz_name = os.getenv("MESSAGE_AUTO_REFRESH_TZ", "Asia/Shanghai")
        try:
            self._auto_refresh_tz = ZoneInfo(tz_name)
        except Exception:  # pragma: no cover
            self._auto_refresh_tz = timezone.utc
        self._auto_refresh_hour = max(0, min(int(os.getenv("MESSAGE_AUTO_REFRESH_HOUR", "12")), 23))

    def _resolve_asset_query(
        self,
        *,
        asset: Optional[str],
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
    ) -> CanonicalAsset:
        return self._asset_resolver.resolve(asset=asset, asset_type=asset_type, display_name=display_name)

    def _local_now(self) -> datetime:
        return datetime.now(timezone.utc).astimezone(self._auto_refresh_tz)

    def _auto_refresh_day_key(self, value: Optional[datetime] = None) -> str:
        local_value = (value or self._local_now()).astimezone(self._auto_refresh_tz)
        return local_value.strftime("%Y%m%d")

    def _next_auto_refresh_window(self, value: Optional[datetime] = None) -> datetime:
        local_value = (value or self._local_now()).astimezone(self._auto_refresh_tz)
        window = local_value.replace(hour=self._auto_refresh_hour, minute=0, second=0, microsecond=0)
        if local_value >= window:
            window = window + timedelta(days=1)
        return window

    def ensure_runtime(self) -> None:
        if self._runtime_ready:
            return
        ensure_message_impact_schema()
        self._runtime_ready = True

    def _score_relevance(
        self,
        asset: CanonicalAsset,
        title: str,
        summary: str,
        body: str,
    ) -> tuple[float, list[str]]:
        relevance = compute_relevance(asset, title=title, body=body, summary=summary)
        return relevance.relevance, relevance.matched_aliases

    def _aggregate(self, articles: list[ScoredArticle]) -> dict[str, Any]:
        scored = [article for article in articles if article.signed_sentiment is not None]
        if not scored:
            return {
                "average_sentiment": None,
                "sentiment_label": None,
                "article_count": len(articles),
                "scored_articles": 0,
            }

        weights = [max(article.relevance_score or 0.0, 0.15) for article in scored]
        weighted_total = sum((article.signed_sentiment or 0.0) * weight for article, weight in zip(scored, weights))
        average = weighted_total / sum(weights)
        return {
            "average_sentiment": round(average, 4),
            "sentiment_label": _classify_average_sentiment(average),
            "article_count": len(articles),
            "scored_articles": len(scored),
        }

    def _aggregate_impact(self, articles: list[ScoredArticle]) -> dict[str, Any]:
        raw_articles = [article for article in articles if article.signed_impact_raw is not None]
        expected_move_articles = [article for article in articles if article.expected_next_day_move_24h is not None]

        def _weighted_average(values: list[tuple[float, float]]) -> Optional[float]:
            if not values:
                return None
            numerator = sum(value * weight for value, weight in values)
            denominator = sum(weight for _value, weight in values) or 1.0
            return round(numerator / denominator, 4)

        raw_average = _weighted_average(
            [(article.signed_impact_raw or 0.0, max(article.relevance_score or 0.0, 0.15)) for article in raw_articles]
        )
        expected_move_average = _weighted_average(
            [
                (
                    article.expected_next_day_move_24h or 0.0,
                    max(article.relevance_score or 0.0, 0.15),
                )
                for article in expected_move_articles
            ]
        )
        interval_low_average = _weighted_average(
            [
                (
                    article.predicted_move_interval_low_24h or 0.0,
                    max(article.relevance_score or 0.0, 0.15),
                )
                for article in expected_move_articles
                if article.predicted_move_interval_low_24h is not None
            ]
        )
        interval_high_average = _weighted_average(
            [
                (
                    article.predicted_move_interval_high_24h or 0.0,
                    max(article.relevance_score or 0.0, 0.15),
                )
                for article in expected_move_articles
                if article.predicted_move_interval_high_24h is not None
            ]
        )
        prediction_reliability_average = _weighted_average(
            [
                (
                    article.calibrated_confidence or 0.0,
                    max(article.relevance_score or 0.0, 0.15),
                )
                for article in expected_move_articles
                if article.calibrated_confidence is not None
            ]
        )
        interval_confidence_level = next(
            (
                article.prediction_interval_confidence_level
                for article in expected_move_articles
                if article.prediction_interval_confidence_level is not None
            ),
            None,
        )
        return {
            "average_raw_impact": raw_average,
            "average_calibrated_impact": expected_move_average,
            "average_expected_next_day_move": expected_move_average,
            "average_predicted_move_interval_low": interval_low_average,
            "average_predicted_move_interval_high": interval_high_average,
            "average_prediction_reliability": prediction_reliability_average,
            "prediction_interval_confidence_level": interval_confidence_level,
            "average_score": raw_average,
            "impact_label": _classify_impact(raw_average),
        }

    def _coverage_status(self, matched_articles: list[ScoredArticle], providers: Optional[list[ProviderRunResult]] = None) -> str:
        if providers is None:
            successful_providers = len({article.source for article in matched_articles})
        else:
            successful_providers = len([provider for provider in providers if provider.status == "ok"])
        if not matched_articles:
            return "insufficient_data"
        if len(matched_articles) < self.MIN_MATCHED_ARTICLES or successful_providers <= 1:
            return "low_coverage"
        return "ok"

    def _fetch_recent_rows(
        self,
        *,
        asset: CanonicalAsset,
        since: datetime,
        limit: int = 150,
        matched_only: bool = False,
        message_module: str = "news",
    ) -> list[dict]:
        self.ensure_runtime()
        module = normalize_message_module(message_module)
        if module == "social":
            return []
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            params: list[Any] = [since]
            where = ["cn.published_at >= %s"]

            if matched_only:
                patterns = [f"%{alias}%" for alias in asset.aliases]
                where.append(
                    "("
                    "LOWER(COALESCE(cn.coins, '')) LIKE ANY(%s) "
                    "OR LOWER(COALESCE(cn.title, '')) LIKE ANY(%s) "
                    "OR LOWER(COALESCE(cn.news_content, '')) LIKE ANY(%s)"
                    ")"
                )
                params.extend([patterns, patterns, patterns])
            else:
                where.append("LOWER(COALESCE(ds.type, 'news')) = ANY(%s)")
                params.append([item.lower() for item in source_types_for_module(module)])

            params.append(limit)
            cursor.execute(
                f"""
                SELECT
                    cn.news_id,
                    cn.raw_news_id,
                    cn.title,
                    cn.news_content,
                    cn.published_at,
                    cn.created_at,
                    cn.url,
                    cn.coins,
                    cn.crypto_ids,
                    rn.payload AS raw_payload,
                    ds.name AS source_name,
                    ds.base_url,
                    ds.type AS source_type
                FROM clean_data.clean_news cn
                LEFT JOIN raw_data.raw_news rn ON rn.news_id = cn.raw_news_id
                LEFT JOIN metadata.data_sources ds ON ds.source_id = cn.source_id
                WHERE {" AND ".join(where)}
                ORDER BY cn.published_at DESC
                LIMIT %s
                """,
                tuple(params),
            )
            return cursor.fetchall()

    def _row_to_scored_article(self, asset: CanonicalAsset, row: dict, *, message_module: str = "news") -> ScoredArticle:
        body = row.get("news_content") or row.get("content") or ""
        title = row.get("title") or ""
        source_name = row.get("source_name") or row.get("source") or ""
        summary = body[:400]
        published_at = _ensure_utc(row.get("published_at"))
        url = row.get("url") or ""
        canonical_url = normalize_canonical_url(url)
        module = normalize_message_module(message_module)
        raw_payload = _coerce_payload(row.get("raw_payload"))
        module_metadata = raw_payload.get("message_module_metadata") if isinstance(raw_payload, dict) else {}
        if module == "government":
            tuned = tune_government_article_for_asset(asset, raw_payload)
            module_metadata = tuned.get("module_metadata") or module_metadata
            raw_payload = {
                **(raw_payload or {}),
                "relevance_bonus": tuned.get("relevance_bonus"),
                "relevance_multiplier": tuned.get("relevance_multiplier"),
                "source_credibility_override": tuned.get("source_credibility_override"),
                "message_module_metadata": module_metadata,
            }
        relevance = compute_relevance(asset, title=title, body=body, summary=summary)
        relevance_bonus = float(raw_payload.get("relevance_bonus") or 0.0) if raw_payload else 0.0
        relevance_multiplier = float(raw_payload.get("relevance_multiplier") or 1.0) if raw_payload else 1.0
        adjusted_relevance = min(1.0, max(0.0, (relevance.relevance + relevance_bonus) * max(0.1, relevance_multiplier)))
        sentiment = fallback_sentiment(" ".join(part for part in [title, summary, body[:1600]] if part))
        event = detect_event_features(title, body)
        source_credibility = score_source_credibility(url, row.get("source_name") or "")
        if raw_payload.get("source_credibility_override") is not None:
            source_credibility = float(raw_payload.get("source_credibility_override") or source_credibility)
        freshness = compute_freshness_score(published_at)
        impact = compute_raw_impact(
            relevance=adjusted_relevance,
            signed_sentiment=sentiment.signed_sentiment,
            event_strength=event.event_strength,
            event_direction=event.event_direction,
            freshness=freshness,
            source_credibility=source_credibility,
        )
        return ScoredArticle(
            article_id=row.get("article_id") or row.get("news_id"),
            article_key=build_message_article_key(
                module,
                canonical_url=canonical_url,
                title=title,
                published_at=published_at,
                domain=get_domain(url),
                build_article_key_fn=build_article_key,
            ),
            asset_type=asset.asset_type,
            canonical_asset=asset.symbol,
            title=title,
            summary=summary,
            body=body,
            url=url,
            canonical_url=canonical_url,
            source=source_name or "Unknown",
            domain=get_domain(url),
            published_at=published_at,
            title_component=relevance.title_component,
            lead_component=relevance.lead_component,
            body_component=relevance.body_component,
            mention_density_component=relevance.mention_density_component,
            relevance_score=adjusted_relevance,
            mention_count=relevance.mention_count,
            matched_aliases=relevance.matched_aliases,
            positive=sentiment.positive,
            negative=sentiment.negative,
            neutral=sentiment.neutral,
            signed_sentiment=sentiment.signed_sentiment,
            sentiment_confidence=sentiment.confidence,
            sentiment_backend=sentiment.backend,
            sentiment_label=sentiment.label,
            positive_event_score=event.positive_event_score,
            negative_event_score=event.negative_event_score,
            event_strength=event.event_strength,
            event_direction=event.event_direction,
            matched_positive_events=event.matched_positive_events,
            matched_negative_events=event.matched_negative_events,
            freshness_score=freshness,
            source_credibility=source_credibility,
            impact_magnitude_raw=impact.impact_magnitude_raw,
            signed_impact_raw=impact.signed_impact_raw,
            classification_raw=impact.classification_raw,
            impact_magnitude_calibrated=None,
            signed_impact_calibrated=None,
            classification_calibrated=None,
            calibrated_confidence=None,
            expected_next_day_move_24h=None,
            regression_beta=None,
            regression_intercept=None,
            regression_r2=None,
            regression_direction_accuracy=None,
            regression_sample_count=None,
            scoring_status="partial",
            pipeline_status="partial",
            price_response_status="pending",
            calibration_status="pending",
            predicted_move_interval_low_24h=None,
            predicted_move_interval_high_24h=None,
            prediction_interval_confidence_level=None,
            price_response_market_session=None,
            price_response_timing_confidence=None,
            price_response_source=None,
            raw_news_id=row.get("raw_news_id"),
            clean_news_id=row.get("news_id"),
            message_module=module,
            module_metadata=module_metadata if isinstance(module_metadata, dict) else {},
        )

    def _dedupe_scored_articles(self, articles: list[ScoredArticle]) -> list[ScoredArticle]:
        deduped: dict[tuple[str, str], ScoredArticle] = {}
        for article in articles:
            key = (article.canonical_url, title_hash(article.title))
            current = deduped.get(key)
            if current is None:
                deduped[key] = article
                continue
            current_published = current.published_at or datetime.min.replace(tzinfo=timezone.utc)
            article_published = article.published_at or datetime.min.replace(tzinfo=timezone.utc)
            current_score = current.relevance_score or 0.0
            article_score = article.relevance_score or 0.0
            if (article_score, article_published) > (current_score, current_published):
                deduped[key] = article
        return sorted(
            deduped.values(),
            key=lambda article: ((article.relevance_score or 0.0), article.published_at or datetime.min.replace(tzinfo=timezone.utc)),
            reverse=True,
        )

    def _get_existing_dedupe_keys(self, urls: list[str], normalized_titles: list[str]) -> tuple[set[str], set[str]]:
        if not urls and not normalized_titles:
            return set(), set()

        with get_cursor() as cursor:
            where = []
            params: list[Any] = []
            if urls:
                where.append("COALESCE(url, '') = ANY(%s)")
                params.append(urls)
            if normalized_titles:
                where.append("LOWER(COALESCE(title, '')) = ANY(%s)")
                params.append(normalized_titles)
            cursor.execute(
                f"""
                SELECT COALESCE(url, ''), LOWER(COALESCE(title, ''))
                FROM raw_data.raw_news
                WHERE {" OR ".join(where)}
                """,
                tuple(params),
            )
            rows = cursor.fetchall()

        existing_urls = set()
        existing_titles = set()
        for url, title in rows:
            if url:
                existing_urls.add(normalize_canonical_url(url))
            if title:
                existing_titles.add(title_hash(title))
        return existing_urls, existing_titles

    def _ensure_source_metadata(
        self,
        source_name: str,
        homepage: Optional[str] = None,
        *,
        source_type: str = "News",
        description: Optional[str] = None,
    ) -> None:
        try:
            with get_cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE metadata.data_sources
                    SET
                        type = COALESCE(type, %s),
                        base_url = COALESCE(base_url, %s),
                        description = COALESCE(description, %s),
                        last_updated_at = NOW()
                    WHERE UPPER(name) = UPPER(%s)
                    """,
                    (
                        source_type,
                        homepage,
                        description or f"Message Intelligence {source_type.lower()} source",
                        source_name,
                    ),
                )
        except Exception as exc:  # pragma: no cover
            logger.warning("Failed to enrich data source metadata for %s: %s", source_name, exc)

    def _persist_provider_articles(
        self,
        provider: ProviderRunResult,
        asset: CanonicalAsset,
        *,
        message_module: str = "news",
    ) -> dict[str, int]:
        if not provider.items:
            return {"raw": 0, "clean": 0}

        self.ensure_runtime()
        module = normalize_message_module(message_module)
        source_id, job_id = log_ingestion_job(provider.name, datetime.now(timezone.utc), status="started")
        self._ensure_source_metadata(
            provider.name,
            provider.items[0].source_homepage if provider.items else None,
            source_type="Government" if module == "government" else "News",
            description=f"Message Intelligence {module} source",
        )

        raw_inserted = 0
        clean_inserted = 0
        try:
            urls = [normalize_canonical_url(item.url) for item in provider.items if item.url]
            normalized_titles = [" ".join((item.title or "").strip().lower().split()) for item in provider.items if item.title]
            existing_urls, existing_titles = self._get_existing_dedupe_keys(urls, normalized_titles)

            with get_cursor() as cursor:
                for item in provider.items:
                    canonical_url = normalize_canonical_url(item.url)
                    normalized_title_hash = title_hash(item.title)
                    if canonical_url in existing_urls or normalized_title_hash in existing_titles:
                        continue

                    body = item.body or item.summary or ""
                    coins = ",".join([asset.symbol] + [alias.upper() for alias in item.raw_payload.get("matched_aliases", [])][:4])
                    payload = {
                        **item.raw_payload,
                        "message_module": module,
                        "canonical_url": canonical_url,
                        "canonical_url_hash": canonical_url_hash(canonical_url),
                        "title_hash": title_hash(item.title),
                        "asset_symbol": asset.symbol,
                        "asset_type": asset.asset_type,
                        "provider_source": provider.name,
                        "discovered_via": item.discovered_via,
                        "extracted_body": body[:5000],
                    }

                    cursor.execute(
                        """
                        INSERT INTO raw_data.raw_news (
                            title,
                            content,
                            published_at,
                            source_id,
                            url,
                            coins,
                            crypto_ids,
                            payload,
                            job_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                        RETURNING news_id
                        """,
                        (
                            item.title,
                            body,
                            item.published_at or datetime.now(timezone.utc),
                            source_id,
                            item.url,
                            coins,
                            None,
                            __import__("json").dumps(payload, default=str),
                            str(job_id),
                        ),
                    )
                    raw_news_id = cursor.fetchone()[0]
                    raw_inserted += 1

                    cursor.execute(
                        """
                        INSERT INTO clean_data.clean_news (
                            title,
                            news_content,
                            published_at,
                            source_id,
                            url,
                            raw_news_id,
                            coins,
                            crypto_ids,
                            job_id
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        RETURNING news_id
                        """,
                        (
                            item.title,
                            body,
                            item.published_at or datetime.now(timezone.utc),
                            source_id,
                            item.url,
                            raw_news_id,
                            coins,
                            None,
                            str(job_id),
                        ),
                    )
                    cursor.fetchone()
                    clean_inserted += 1
                    existing_urls.add(canonical_url)
                    existing_titles.add(normalized_title_hash)

            update_ingestion_job(
                str(job_id),
                end_time=datetime.now(timezone.utc),
                record_count=raw_inserted,
                status="completed",
            )
        except Exception as exc:
            logger.exception("Failed persisting provider articles for %s", provider.name)
            update_ingestion_job(
                str(job_id),
                end_time=datetime.now(timezone.utc),
                record_count=raw_inserted,
                status="failed",
                error_message=str(exc),
            )
            provider.errors.append(str(exc))
            provider.status = "failed"

        return {"raw": raw_inserted, "clean": clean_inserted}

    def _score_discovered_articles(
        self,
        asset: CanonicalAsset,
        provider_results: list[ProviderRunResult],
        *,
        message_module: str = "news",
    ) -> list[ScoredArticle]:
        deduped: dict[tuple[str, str], ScoredArticle] = {}
        for provider in provider_results:
            for item in provider.items:
                if _is_quote_snapshot_title(item.title, provider.name):
                    continue
                candidate = self._row_to_scored_article(
                    asset,
                    {
                        "title": item.title,
                        "news_content": item.body or item.summary or "",
                        "published_at": item.published_at or datetime.now(timezone.utc),
                        "url": item.url,
                        "source_name": provider.name,
                        "raw_payload": item.raw_payload,
                    },
                    message_module=message_module,
                )
                if asset.asset_type != "market" and (candidate.relevance_score or 0.0) < MIN_RELEVANCE_THRESHOLD:
                    continue
                dedupe_key = (candidate.canonical_url, title_hash(candidate.title))
                current = deduped.get(dedupe_key)
                if current is None or (candidate.relevance_score or 0.0) > (current.relevance_score or 0.0):
                    deduped[dedupe_key] = candidate
                    item.raw_payload["matched_aliases"] = candidate.matched_aliases
        return sorted(
            deduped.values(),
            key=lambda article: ((article.relevance_score or 0.0), article.published_at or datetime.now(timezone.utc)),
            reverse=True,
        )

    def _build_article_payload(self, asset: CanonicalAsset, row: dict, *, message_module: str = "news") -> Optional[dict]:
        body = row.get("news_content") or row.get("content") or ""
        title = row.get("title") or ""
        url = row.get("url") or ""
        canonical_url = normalize_canonical_url(url)
        domain = get_domain(url)
        published_at = _ensure_utc(row.get("published_at"))
        fallback_time = _ensure_utc(row.get("created_at")) or datetime.now(timezone.utc)
        summary = body[:400]
        raw_payload = _coerce_payload(row.get("raw_payload"))
        module_metadata = raw_payload.get("message_module_metadata") if isinstance(raw_payload, dict) else {}
        if normalize_message_module(message_module) == "government":
            tuned = tune_government_article_for_asset(asset, raw_payload)
            module_metadata = tuned.get("module_metadata") or module_metadata
            raw_payload = {
                **(raw_payload or {}),
                "relevance_bonus": tuned.get("relevance_bonus"),
                "relevance_multiplier": tuned.get("relevance_multiplier"),
                "source_credibility_override": tuned.get("source_credibility_override"),
                "message_module_metadata": module_metadata,
            }
        relevance = compute_relevance(asset, title=title, body=body, summary=summary)
        relevance_bonus = float(raw_payload.get("relevance_bonus") or 0.0) if raw_payload else 0.0
        relevance_multiplier = float(raw_payload.get("relevance_multiplier") or 1.0) if raw_payload else 1.0
        adjusted_relevance = min(1.0, max(0.0, (relevance.relevance + relevance_bonus) * max(0.1, relevance_multiplier)))
        if adjusted_relevance != relevance.relevance:
            relevance = type(relevance)(
                title_component=relevance.title_component,
                lead_component=relevance.lead_component,
                body_component=relevance.body_component,
                mention_density_component=relevance.mention_density_component,
                relevance=adjusted_relevance,
                mention_count=relevance.mention_count,
                matched_aliases=relevance.matched_aliases,
            )

        fallback = fallback_sentiment(" ".join(part for part in [title, summary, body[:1600]] if part))
        event = detect_event_features(title, body)
        freshness = compute_freshness_score(published_at)
        source_credibility = score_source_credibility(url, row.get("source_name") or "")
        if raw_payload.get("source_credibility_override") is not None:
            source_credibility = float(raw_payload.get("source_credibility_override") or source_credibility)
        impact = compute_raw_impact(
            relevance=relevance.relevance,
            signed_sentiment=fallback.signed_sentiment,
            event_strength=event.event_strength,
            event_direction=event.event_direction,
            freshness=freshness,
            source_credibility=source_credibility,
        )
        article_key = build_message_article_key(
            message_module,
            canonical_url=canonical_url,
            title=title,
            published_at=published_at,
            domain=domain,
            build_article_key_fn=build_article_key,
        )

        return {
            "article_key": article_key,
            "message_module": normalize_message_module(message_module),
            "title": title,
            "body": body,
            "summary": summary,
            "url": url,
            "canonical_url": canonical_url,
            "domain": domain,
            "published_at": published_at,
            "fallback_time": fallback_time,
            "timing_confidence": "high" if published_at else "low",
            "relevance": relevance,
            "fallback_sentiment": fallback,
            "event": event,
            "impact": impact,
            "source_credibility": source_credibility,
            "freshness_score": freshness,
            "module_metadata": module_metadata if isinstance(module_metadata, dict) else {},
            "raw_payload": raw_payload,
        }

    def _bootstrap_rows(self, asset: CanonicalAsset, rows: list[dict], *, message_module: str = "news") -> None:
        if not rows:
            return
        self.ensure_runtime()
        module = normalize_message_module(message_module)
        asset_alias_version = alias_set_version(asset.aliases)
        calibration = load_calibration_snapshot(asset.asset_type, asset.symbol, message_module=module)
        now = datetime.now(timezone.utc)
        ordered_rows = sorted(
            rows,
            key=lambda row: (
                str(row.get("news_id") or ""),
                str(row.get("raw_news_id") or ""),
                (row.get("published_at") or datetime.min.replace(tzinfo=timezone.utc)).isoformat()
                if isinstance(row.get("published_at"), datetime)
                else str(row.get("published_at") or ""),
                str(row.get("title") or ""),
            ),
        )
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                _message_asset_lock_params(asset.asset_type, asset.symbol),
            )
            for row in ordered_rows:
                payload = self._build_article_payload(asset, row, message_module=module)
                if payload is None:
                    continue

                cursor.execute(
                    """
                    INSERT INTO analytics.message_news_articles (
                        article_key,
                        message_module,
                        raw_news_id,
                        clean_news_id,
                        canonical_url,
                        canonical_url_hash,
                        title_hash,
                        domain,
                        title,
                        source,
                        published_at,
                        fetched_at,
                        extracted_text,
                        extraction_status,
                        timing_confidence,
                        source_credibility,
                        module_metadata,
                        scoring_version,
                        last_updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), %s, %s, %s, %s, %s::jsonb, %s, NOW())
                    ON CONFLICT (article_key) DO UPDATE
                    SET
                        message_module = EXCLUDED.message_module,
                        raw_news_id = COALESCE(EXCLUDED.raw_news_id, analytics.message_news_articles.raw_news_id),
                        clean_news_id = COALESCE(EXCLUDED.clean_news_id, analytics.message_news_articles.clean_news_id),
                        canonical_url = COALESCE(EXCLUDED.canonical_url, analytics.message_news_articles.canonical_url),
                        domain = COALESCE(EXCLUDED.domain, analytics.message_news_articles.domain),
                        title = COALESCE(EXCLUDED.title, analytics.message_news_articles.title),
                        source = COALESCE(EXCLUDED.source, analytics.message_news_articles.source),
                        published_at = COALESCE(EXCLUDED.published_at, analytics.message_news_articles.published_at),
                        extracted_text = CASE
                            WHEN COALESCE(analytics.message_news_articles.extracted_text, '') = '' AND COALESCE(EXCLUDED.extracted_text, '') <> '' THEN EXCLUDED.extracted_text
                            ELSE analytics.message_news_articles.extracted_text
                        END,
                        extraction_status = CASE
                            WHEN analytics.message_news_articles.extraction_status = 'complete' THEN analytics.message_news_articles.extraction_status
                            ELSE EXCLUDED.extraction_status
                        END,
                        timing_confidence = COALESCE(analytics.message_news_articles.timing_confidence, EXCLUDED.timing_confidence),
                        source_credibility = COALESCE(analytics.message_news_articles.source_credibility, EXCLUDED.source_credibility),
                        module_metadata = CASE
                            WHEN COALESCE(analytics.message_news_articles.module_metadata, '{}'::jsonb) = '{}'::jsonb
                                THEN EXCLUDED.module_metadata
                            ELSE analytics.message_news_articles.module_metadata || EXCLUDED.module_metadata
                        END,
                        last_updated_at = NOW()
                    RETURNING
                        article_id,
                        extraction_status,
                        finbert_positive,
                        finbert_negative,
                        finbert_neutral,
                        finbert_backend,
                        signed_sentiment,
                        sentiment_confidence,
                        positive_event_score,
                        negative_event_score,
                        event_strength,
                        event_direction,
                        matched_positive_events,
                        matched_negative_events,
                        source_credibility,
                        extracted_text
                    """,
                    (
                        payload["article_key"],
                        module,
                        row.get("raw_news_id"),
                        row.get("news_id"),
                        payload["canonical_url"],
                        canonical_url_hash(payload["canonical_url"]),
                        title_hash(payload["title"]),
                        payload["domain"],
                        payload["title"],
                        row.get("source_name") or "Unknown",
                        payload["published_at"],
                        payload["body"] or None,
                        "complete" if payload["body"] else "pending",
                        payload["timing_confidence"],
                        payload["source_credibility"],
                        json.dumps(payload["module_metadata"]),
                        SCORING_VERSION,
                    ),
                )
                article_row = cursor.fetchone() or {}
                article_id = article_row.get("article_id")
                cache_hit_article = bool(article_row.get("finbert_backend") or article_row.get("extracted_text"))
                article_sentiment = self._sentiment_from_article_row(article_row, payload["fallback_sentiment"])
                article_event = self._event_from_article_row(article_row, payload["event"])
                article_source_credibility = float(article_row.get("source_credibility") or payload["source_credibility"])
                impact = compute_raw_impact(
                    relevance=payload["relevance"].relevance,
                    signed_sentiment=article_sentiment.signed_sentiment,
                    event_strength=article_event["event_strength"],
                    event_direction=article_event["event_direction"],
                    freshness=payload["freshness_score"],
                    source_credibility=article_source_credibility,
                )
                applied_calibration = (
                    calibration.apply(impact.signed_impact_raw)
                    if calibration is not None
                    else {
                        "impact_magnitude_calibrated": None,
                        "signed_impact_calibrated": None,
                        "classification_calibrated": None,
                        "calibrated_confidence": None,
                        "expected_next_day_move_24h": None,
                        "regression_beta": None,
                        "regression_intercept": None,
                        "regression_r2": None,
                        "regression_direction_accuracy": None,
                        "regression_sample_count": None,
                        "calibration_status": "pending",
                    }
                )

                cursor.execute(
                    """
                    INSERT INTO analytics.message_asset_scores (
                        article_id,
                        message_module,
                        canonical_asset,
                        asset_type,
                        alias_set_version,
                        title_component,
                        lead_component,
                        body_component,
                        mention_density_component,
                        relevance_score,
                        mention_count,
                        matched_aliases,
                        finbert_positive,
                        finbert_negative,
                        finbert_neutral,
                        signed_sentiment,
                        sentiment_confidence,
                        sentiment_backend,
                        sentiment_label,
                        positive_event_score,
                        negative_event_score,
                        event_strength,
                        event_direction,
                        matched_positive_events,
                        matched_negative_events,
                        freshness_score,
                        source_credibility,
                        impact_magnitude_raw,
                        signed_impact_raw,
                        classification_raw,
                        impact_magnitude_calibrated,
                        signed_impact_calibrated,
                        classification_calibrated,
                        calibrated_confidence,
                        expected_next_day_move_24h,
                        regression_beta,
                        regression_intercept,
                        regression_r2,
                        regression_direction_accuracy,
                        regression_sample_count,
                        scoring_status,
                        pipeline_status,
                        price_response_status,
                        calibration_status,
                        module_metadata,
                        scoring_version,
                        cache_hit_article,
                        cache_hit_asset,
                        last_scored_at,
                        last_updated_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, NOW(), NOW()
                    )
                    ON CONFLICT (article_id, canonical_asset, scoring_version) DO UPDATE
                    SET
                        message_module = EXCLUDED.message_module,
                        alias_set_version = EXCLUDED.alias_set_version,
                        title_component = EXCLUDED.title_component,
                        lead_component = EXCLUDED.lead_component,
                        body_component = EXCLUDED.body_component,
                        mention_density_component = EXCLUDED.mention_density_component,
                        relevance_score = EXCLUDED.relevance_score,
                        mention_count = EXCLUDED.mention_count,
                        matched_aliases = EXCLUDED.matched_aliases,
                        finbert_positive = COALESCE(EXCLUDED.finbert_positive, analytics.message_asset_scores.finbert_positive),
                        finbert_negative = COALESCE(EXCLUDED.finbert_negative, analytics.message_asset_scores.finbert_negative),
                        finbert_neutral = COALESCE(EXCLUDED.finbert_neutral, analytics.message_asset_scores.finbert_neutral),
                        signed_sentiment = COALESCE(EXCLUDED.signed_sentiment, analytics.message_asset_scores.signed_sentiment),
                        sentiment_confidence = COALESCE(EXCLUDED.sentiment_confidence, analytics.message_asset_scores.sentiment_confidence),
                        sentiment_backend = COALESCE(EXCLUDED.sentiment_backend, analytics.message_asset_scores.sentiment_backend),
                        sentiment_label = COALESCE(EXCLUDED.sentiment_label, analytics.message_asset_scores.sentiment_label),
                        positive_event_score = COALESCE(EXCLUDED.positive_event_score, analytics.message_asset_scores.positive_event_score),
                        negative_event_score = COALESCE(EXCLUDED.negative_event_score, analytics.message_asset_scores.negative_event_score),
                        event_strength = COALESCE(EXCLUDED.event_strength, analytics.message_asset_scores.event_strength),
                        event_direction = COALESCE(EXCLUDED.event_direction, analytics.message_asset_scores.event_direction),
                        matched_positive_events = EXCLUDED.matched_positive_events,
                        matched_negative_events = EXCLUDED.matched_negative_events,
                        freshness_score = EXCLUDED.freshness_score,
                        source_credibility = EXCLUDED.source_credibility,
                        impact_magnitude_raw = COALESCE(EXCLUDED.impact_magnitude_raw, analytics.message_asset_scores.impact_magnitude_raw),
                        signed_impact_raw = COALESCE(EXCLUDED.signed_impact_raw, analytics.message_asset_scores.signed_impact_raw),
                        classification_raw = COALESCE(EXCLUDED.classification_raw, analytics.message_asset_scores.classification_raw),
                        impact_magnitude_calibrated = COALESCE(EXCLUDED.impact_magnitude_calibrated, analytics.message_asset_scores.impact_magnitude_calibrated),
                        signed_impact_calibrated = COALESCE(EXCLUDED.signed_impact_calibrated, analytics.message_asset_scores.signed_impact_calibrated),
                        classification_calibrated = COALESCE(EXCLUDED.classification_calibrated, analytics.message_asset_scores.classification_calibrated),
                        calibrated_confidence = COALESCE(EXCLUDED.calibrated_confidence, analytics.message_asset_scores.calibrated_confidence),
                        expected_next_day_move_24h = COALESCE(EXCLUDED.expected_next_day_move_24h, analytics.message_asset_scores.expected_next_day_move_24h),
                        regression_beta = COALESCE(EXCLUDED.regression_beta, analytics.message_asset_scores.regression_beta),
                        regression_intercept = COALESCE(EXCLUDED.regression_intercept, analytics.message_asset_scores.regression_intercept),
                        regression_r2 = COALESCE(EXCLUDED.regression_r2, analytics.message_asset_scores.regression_r2),
                        regression_direction_accuracy = COALESCE(EXCLUDED.regression_direction_accuracy, analytics.message_asset_scores.regression_direction_accuracy),
                        regression_sample_count = COALESCE(EXCLUDED.regression_sample_count, analytics.message_asset_scores.regression_sample_count),
                        scoring_status = EXCLUDED.scoring_status,
                        pipeline_status = EXCLUDED.pipeline_status,
                        price_response_status = EXCLUDED.price_response_status,
                        calibration_status = EXCLUDED.calibration_status,
                        module_metadata = CASE
                            WHEN COALESCE(analytics.message_asset_scores.module_metadata, '{}'::jsonb) = '{}'::jsonb
                                THEN EXCLUDED.module_metadata
                            ELSE analytics.message_asset_scores.module_metadata || EXCLUDED.module_metadata
                        END,
                        cache_hit_article = EXCLUDED.cache_hit_article,
                        cache_hit_asset = EXCLUDED.cache_hit_asset,
                        last_scored_at = NOW(),
                        last_updated_at = NOW()
                    RETURNING article_score_id
                    """,
                    (
                        article_id,
                        module,
                        asset.symbol,
                        asset.asset_type,
                        asset_alias_version,
                        payload["relevance"].title_component,
                        payload["relevance"].lead_component,
                        payload["relevance"].body_component,
                        payload["relevance"].mention_density_component,
                        payload["relevance"].relevance,
                        payload["relevance"].mention_count,
                        __import__("json").dumps(payload["relevance"].matched_aliases),
                        article_sentiment.positive,
                        article_sentiment.negative,
                        article_sentiment.neutral,
                        article_sentiment.signed_sentiment,
                        article_sentiment.confidence,
                        article_sentiment.backend,
                        article_sentiment.label,
                        article_event["positive_event_score"],
                        article_event["negative_event_score"],
                        article_event["event_strength"],
                        article_event["event_direction"],
                        __import__("json").dumps(article_event["matched_positive_events"]),
                        __import__("json").dumps(article_event["matched_negative_events"]),
                        payload["freshness_score"],
                        article_source_credibility,
                        impact.impact_magnitude_raw,
                        impact.signed_impact_raw,
                        impact.classification_raw,
                        applied_calibration["impact_magnitude_calibrated"],
                        applied_calibration["signed_impact_calibrated"],
                        applied_calibration["classification_calibrated"],
                        applied_calibration["calibrated_confidence"],
                        applied_calibration["expected_next_day_move_24h"],
                        applied_calibration["regression_beta"],
                        applied_calibration["regression_intercept"],
                        applied_calibration["regression_r2"],
                        applied_calibration["regression_direction_accuracy"],
                        applied_calibration["regression_sample_count"],
                        "complete" if article_sentiment.backend.startswith("finbert") else "partial",
                        "complete" if article_sentiment.backend.startswith("finbert") else "partial",
                        "pending",
                        applied_calibration["calibration_status"],
                        json.dumps(payload["module_metadata"]),
                        SCORING_VERSION,
                        cache_hit_article,
                        cache_hit_article,
                    ),
                )

                cursor.execute(
                    """
                    INSERT INTO analytics.message_price_responses (
                        article_id,
                        message_module,
                        canonical_asset,
                        asset_type,
                        market_timestamp,
                        timing_confidence,
                        market_session,
                        label_status,
                        created_at,
                        last_updated_at
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending', NOW(), NOW())
                    ON CONFLICT (article_id, canonical_asset) DO UPDATE
                    SET
                        message_module = EXCLUDED.message_module,
                        market_timestamp = COALESCE(analytics.message_price_responses.market_timestamp, EXCLUDED.market_timestamp),
                        timing_confidence = COALESCE(analytics.message_price_responses.timing_confidence, EXCLUDED.timing_confidence),
                        last_updated_at = NOW()
                    """,
                    (
                        article_id,
                        module,
                        asset.symbol,
                        asset.asset_type,
                        payload["published_at"] or payload["fallback_time"],
                        payload["timing_confidence"],
                        self._price_response_service._market_session(asset, payload["published_at"] or payload["fallback_time"]),
                    ),
                )

                effective_event_time = payload["published_at"] or payload["fallback_time"] or now
                enrichment_available_at = now
                price_label_available_at = max(now, effective_event_time + timedelta(hours=24))
                enqueue_message_task(
                    task_type_for_module(module, "impact_enrichment"),
                    f"{task_type_for_module(module, 'impact_enrichment')}:{SCORING_VERSION}:{article_id}:{asset.symbol}",
                    {
                        "article_id": article_id,
                        "message_module": module,
                        "canonical_asset": asset.symbol,
                        "asset_type": asset.asset_type,
                        "display_name": asset.display_name,
                    },
                    available_at=enrichment_available_at,
                )
                if asset.asset_type != "market":
                    enqueue_message_task(
                        task_type_for_module(module, "price_response"),
                        f"{task_type_for_module(module, 'price_response')}:{SCORING_VERSION}:{article_id}:{asset.symbol}",
                        {
                            "article_id": article_id,
                            "message_module": module,
                            "canonical_asset": asset.symbol,
                            "asset_type": asset.asset_type,
                            "display_name": asset.display_name,
                        },
                        available_at=price_label_available_at,
                    )

    def _sentiment_from_article_row(self, article_row: dict, fallback: SentimentResult) -> SentimentResult:
        if article_row.get("finbert_backend") and article_row.get("signed_sentiment") is not None:
            signed = float(article_row.get("signed_sentiment"))
            return SentimentResult(
                positive=float(article_row.get("finbert_positive")) if article_row.get("finbert_positive") is not None else None,
                negative=float(article_row.get("finbert_negative")) if article_row.get("finbert_negative") is not None else None,
                neutral=float(article_row.get("finbert_neutral")) if article_row.get("finbert_neutral") is not None else None,
                signed_sentiment=signed,
                confidence=float(article_row.get("sentiment_confidence")) if article_row.get("sentiment_confidence") is not None else None,
                backend=article_row.get("finbert_backend"),
                label=_classify_average_sentiment(signed),
            )
        return fallback

    def _event_from_article_row(self, article_row: dict, fallback) -> dict[str, Any]:
        if article_row.get("event_strength") is not None:
            return {
                "positive_event_score": float(article_row.get("positive_event_score") or 0.0),
                "negative_event_score": float(article_row.get("negative_event_score") or 0.0),
                "event_strength": float(article_row.get("event_strength") or 0.0),
                "event_direction": int(article_row.get("event_direction") or 0),
                "matched_positive_events": list(article_row.get("matched_positive_events") or []),
                "matched_negative_events": list(article_row.get("matched_negative_events") or []),
            }
        return {
            "positive_event_score": fallback.positive_event_score,
            "negative_event_score": fallback.negative_event_score,
            "event_strength": fallback.event_strength,
            "event_direction": fallback.event_direction,
            "matched_positive_events": fallback.matched_positive_events,
            "matched_negative_events": fallback.matched_negative_events,
        }

    def _load_scored_articles(
        self,
        asset: CanonicalAsset,
        *,
        since: datetime,
        limit: int,
        matched_only: bool,
        message_module: str = "news",
        bootstrap: bool = True,
        bootstrap_rows: Optional[list[dict[str, Any]]] = None,
    ) -> list[ScoredArticle]:
        module = normalize_message_module(message_module)
        rows = bootstrap_rows
        if rows is None and bootstrap and module != "social":
            rows = self._fetch_recent_rows(
                asset=asset,
                since=since,
                limit=max(limit * 3, 50),
                matched_only=matched_only,
                message_module=module,
            )
        if rows:
            _retry_deadlock(self._bootstrap_rows, asset, rows, message_module=module)
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT
                    articles.article_id,
                    articles.article_key,
                    scores.message_module,
                    articles.raw_news_id,
                    articles.clean_news_id,
                    scores.asset_type,
                    scores.canonical_asset,
                    articles.canonical_url,
                    articles.domain,
                    articles.title,
                    articles.source,
                    articles.published_at,
                    articles.extracted_text,
                    scores.title_component,
                    scores.lead_component,
                    scores.body_component,
                    scores.mention_density_component,
                    scores.relevance_score,
                    scores.mention_count,
                    scores.matched_aliases,
                    scores.finbert_positive,
                    scores.finbert_negative,
                    scores.finbert_neutral,
                    scores.signed_sentiment,
                    scores.sentiment_confidence,
                    scores.sentiment_backend,
                    scores.sentiment_label,
                    scores.positive_event_score,
                    scores.negative_event_score,
                    scores.event_strength,
                    scores.event_direction,
                    scores.matched_positive_events,
                    scores.matched_negative_events,
                    scores.freshness_score,
                    scores.source_credibility,
                    scores.impact_magnitude_raw,
                    scores.signed_impact_raw,
                    scores.classification_raw,
                    scores.impact_magnitude_calibrated,
                    scores.signed_impact_calibrated,
                    scores.classification_calibrated,
                    scores.calibrated_confidence,
                    scores.expected_next_day_move_24h,
                    scores.regression_beta,
                    scores.regression_intercept,
                    scores.regression_r2,
                    scores.regression_direction_accuracy,
                    scores.regression_sample_count,
                    scores.scoring_status,
                    scores.pipeline_status,
                    scores.price_response_status,
                    scores.calibration_status,
                    scores.cache_hit_article,
                    scores.cache_hit_asset,
                    scores.module_metadata,
                    responses.ret_24h,
                    responses.market_session,
                    responses.timing_confidence,
                    responses.sample_source
                FROM analytics.message_asset_scores scores
                JOIN analytics.message_news_articles articles
                  ON articles.article_id = scores.article_id
                LEFT JOIN analytics.message_price_responses responses
                  ON responses.article_id = scores.article_id
                 AND responses.canonical_asset = scores.canonical_asset
                 AND responses.message_module = scores.message_module
                WHERE scores.canonical_asset = %s
                  AND scores.message_module = %s
                  AND articles.message_module = %s
                  AND scores.scoring_version = %s
                  AND articles.published_at >= %s
                  AND (%s = FALSE OR scores.relevance_score >= %s)
                ORDER BY
                    COALESCE(scores.relevance_score, 0) DESC,
                    COALESCE(articles.published_at, NOW()) DESC
                LIMIT %s
                """,
                (
                    asset.symbol,
                    module,
                    module,
                    SCORING_VERSION,
                    since,
                    matched_only and asset.asset_type != "market",
                    MIN_RELEVANCE_THRESHOLD,
                    limit,
                ),
            )
            scored_rows = cursor.fetchall()

        articles = [
            self._db_row_to_scored_article(row)
            for row in scored_rows
            if not _is_quote_snapshot_title(row.get("title"), row.get("source"))
        ]
        self._hydrate_expected_move_predictions(articles)
        if matched_only and asset.asset_type != "market":
            articles = [article for article in articles if (article.relevance_score or 0.0) >= MIN_RELEVANCE_THRESHOLD]
        return self._dedupe_scored_articles(articles)

    def _db_row_to_scored_article(self, row: dict) -> ScoredArticle:
        body = row.get("extracted_text") or ""
        summary = body[:400] if body else ""
        metadata = _coerce_payload(row.get("module_metadata"))
        article_url = row.get("canonical_url") or ""
        if (row.get("message_module") or "news") == "government" and isinstance(article_url, str) and article_url.startswith("/government"):
            country_code = str(metadata.get("country_code") or "").strip().upper()
            article_url = metadata.get("source_homepage") or _GOVERNMENT_PUBLIC_HOME_PAGES.get(country_code) or article_url
        return ScoredArticle(
            article_id=row.get("article_id"),
            article_key=row.get("article_key") or "",
            message_module=row.get("message_module") or "news",
            asset_type=row.get("asset_type") or "",
            canonical_asset=row.get("canonical_asset") or "",
            title=row.get("title") or "",
            summary=summary,
            body=body,
            url=article_url,
            canonical_url=row.get("canonical_url") or "",
            source=row.get("source") or "Unknown",
            domain=row.get("domain") or "",
            published_at=_ensure_utc(row.get("published_at")),
            title_component=float(row.get("title_component") or 0.0),
            lead_component=float(row.get("lead_component") or 0.0),
            body_component=float(row.get("body_component") or 0.0),
            mention_density_component=float(row.get("mention_density_component") or 0.0),
            relevance_score=float(row.get("relevance_score")) if row.get("relevance_score") is not None else None,
            mention_count=int(row.get("mention_count") or 0),
            matched_aliases=list(row.get("matched_aliases") or []),
            positive=float(row.get("finbert_positive")) if row.get("finbert_positive") is not None else None,
            negative=float(row.get("finbert_negative")) if row.get("finbert_negative") is not None else None,
            neutral=float(row.get("finbert_neutral")) if row.get("finbert_neutral") is not None else None,
            signed_sentiment=float(row.get("signed_sentiment")) if row.get("signed_sentiment") is not None else None,
            sentiment_confidence=float(row.get("sentiment_confidence")) if row.get("sentiment_confidence") is not None else None,
            sentiment_backend=row.get("sentiment_backend"),
            sentiment_label=row.get("sentiment_label"),
            positive_event_score=float(row.get("positive_event_score") or 0.0),
            negative_event_score=float(row.get("negative_event_score") or 0.0),
            event_strength=float(row.get("event_strength") or 0.0),
            event_direction=int(row.get("event_direction") or 0),
            matched_positive_events=list(row.get("matched_positive_events") or []),
            matched_negative_events=list(row.get("matched_negative_events") or []),
            freshness_score=float(row.get("freshness_score") or 0.0),
            source_credibility=float(row.get("source_credibility") or 0.0),
            impact_magnitude_raw=float(row.get("impact_magnitude_raw")) if row.get("impact_magnitude_raw") is not None else None,
            signed_impact_raw=float(row.get("signed_impact_raw")) if row.get("signed_impact_raw") is not None else None,
            classification_raw=row.get("classification_raw"),
            impact_magnitude_calibrated=float(row.get("impact_magnitude_calibrated")) if row.get("impact_magnitude_calibrated") is not None else None,
            signed_impact_calibrated=float(row.get("signed_impact_calibrated")) if row.get("signed_impact_calibrated") is not None else None,
            classification_calibrated=row.get("classification_calibrated"),
            calibrated_confidence=float(row.get("calibrated_confidence")) if row.get("calibrated_confidence") is not None else None,
            expected_next_day_move_24h=float(row.get("expected_next_day_move_24h")) if row.get("expected_next_day_move_24h") is not None else None,
            regression_beta=float(row.get("regression_beta")) if row.get("regression_beta") is not None else None,
            regression_intercept=float(row.get("regression_intercept")) if row.get("regression_intercept") is not None else None,
            regression_r2=float(row.get("regression_r2")) if row.get("regression_r2") is not None else None,
            regression_direction_accuracy=float(row.get("regression_direction_accuracy")) if row.get("regression_direction_accuracy") is not None else None,
            regression_sample_count=int(row.get("regression_sample_count")) if row.get("regression_sample_count") is not None else None,
            scoring_status=row.get("scoring_status") or "pending",
            pipeline_status=row.get("pipeline_status") or "pending",
            price_response_status=row.get("price_response_status") or "pending",
            calibration_status=row.get("calibration_status") or "pending",
            ret_24h=float(row.get("ret_24h")) if row.get("ret_24h") is not None else None,
            predicted_move_interval_low_24h=None,
            predicted_move_interval_high_24h=None,
            prediction_interval_confidence_level=None,
            price_response_market_session=row.get("market_session"),
            price_response_timing_confidence=row.get("timing_confidence"),
            price_response_source=row.get("sample_source"),
            cache_hit_article=bool(row.get("cache_hit_article")),
            cache_hit_asset=bool(row.get("cache_hit_asset")),
            raw_news_id=row.get("raw_news_id"),
            clean_news_id=row.get("clean_news_id"),
            module_metadata=metadata,
        )

    def _hydrate_expected_move_predictions(self, articles: list[ScoredArticle]) -> None:
        if not articles:
            return
        snapshot_cache: dict[tuple[str, str], Any] = {}
        for article in articles:
            cache_key = (article.message_module or "news", article.asset_type or "", article.canonical_asset or "")
            if not cache_key[0]:
                continue
            if cache_key not in snapshot_cache:
                snapshot_cache[cache_key] = load_calibration_snapshot(
                    cache_key[1],
                    cache_key[2],
                    message_module=cache_key[0],
                )
            snapshot = snapshot_cache.get(cache_key)
            if snapshot is None:
                continue
            applied = snapshot.apply(article.signed_impact_raw)
            article.impact_magnitude_calibrated = applied.get("impact_magnitude_calibrated")
            article.signed_impact_calibrated = applied.get("signed_impact_calibrated")
            article.classification_calibrated = applied.get("classification_calibrated")
            article.calibrated_confidence = applied.get("calibrated_confidence")
            article.expected_next_day_move_24h = applied.get("expected_next_day_move_24h")
            article.predicted_move_interval_low_24h = applied.get("predicted_move_interval_low_24h")
            article.predicted_move_interval_high_24h = applied.get("predicted_move_interval_high_24h")
            article.prediction_interval_confidence_level = applied.get("prediction_interval_confidence_level")
            article.regression_beta = applied.get("regression_beta")
            article.regression_intercept = applied.get("regression_intercept")
            article.regression_r2 = applied.get("regression_r2")
            article.regression_direction_accuracy = applied.get("regression_direction_accuracy")
            article.regression_sample_count = applied.get("regression_sample_count")
            article.calibration_status = applied.get("calibration_status") or article.calibration_status

    def _summary_payload(self, articles: list[ScoredArticle], coverage_status: str, source_count: int) -> dict[str, Any]:
        sentiment_summary = self._aggregate(articles)
        impact_summary = self._aggregate_impact(articles)
        scoring_status = "complete"
        if not articles:
            scoring_status = "pending"
        elif any(article.scoring_status != "complete" for article in articles):
            scoring_status = "partial"

        calibration_status = "complete"
        if not articles:
            calibration_status = "pending"
        elif any(article.calibration_status == "pending" for article in articles):
            calibration_status = "pending"
        elif any(article.calibration_status == "insufficient_history" for article in articles):
            calibration_status = "insufficient_history"

        price_response_status = "complete"
        if not articles:
            price_response_status = "pending"
        elif any(article.price_response_status == "pending" for article in articles):
            price_response_status = "pending"
        elif any(article.price_response_status == "unavailable" for article in articles):
            price_response_status = "unavailable"

        bullish_count = len([article for article in articles if _classify_impact(article.score) == "bullish"])
        bearish_count = len([article for article in articles if _classify_impact(article.score) == "bearish"])

        return {
            **sentiment_summary,
            **impact_summary,
            "matched_articles": len(articles),
            "coverage_status": coverage_status,
            "source_count": source_count,
            "scoring_status": scoring_status,
            "calibration_status": calibration_status,
            "price_response_status": price_response_status,
            "bullish_article_count": bullish_count,
            "bearish_article_count": bearish_count,
        }

    def _review_only_filter_reason(self) -> str:
        return (
            "Basic alias match only. This saved article stayed outside the scored set, "
            "so it is shown for review without sentiment or impact scoring."
        )

    def _match_basic_aliases(self, asset: CanonicalAsset, row: dict) -> list[str]:
        text = " ".join(
            str(part or "").lower()
            for part in (
                row.get("title"),
                row.get("news_content"),
                row.get("coins"),
                row.get("crypto_ids"),
            )
        )
        matched: list[str] = []
        for alias in asset.aliases:
            alias_text = str(alias or "").strip().lower()
            if not alias_text:
                continue
            if alias_text in text and alias not in matched:
                matched.append(alias)
        return matched[:6]

    def _row_to_review_feed_item(self, asset: CanonicalAsset, row: dict) -> dict[str, Any]:
        title = row.get("title") or ""
        if _is_quote_snapshot_title(title, row.get("source_name")):
            return {}
        body = row.get("news_content") or ""
        summary = body[:400]
        url = row.get("url") or ""
        canonical_url = normalize_canonical_url(url)
        published_at = _ensure_utc(row.get("published_at"))
        matched_aliases = self._match_basic_aliases(asset, row)
        return {
            "article_id": row.get("news_id"),
            "article_key": build_article_key(
                canonical_url=canonical_url,
                title=title,
                published_at=published_at,
                domain=get_domain(url),
            ),
            "asset_type": asset.asset_type,
            "canonical_asset": asset.symbol,
            "title": title,
            "summary": summary,
            "body": body,
            "url": url,
            "canonical_url": canonical_url,
            "source": row.get("source_name") or "Unknown source",
            "domain": get_domain(url),
            "published_at": published_at.isoformat() if published_at else None,
            "relevance": None,
            "relevance_score": None,
            "score": None,
            "matched_aliases": matched_aliases,
            "mention_count": len(matched_aliases),
            "sentiment": None,
            "backend": None,
            "positive": None,
            "negative": None,
            "neutral": None,
            "signed_sentiment": None,
            "confidence": None,
            "sentiment_confidence": None,
            "sentiment_score": None,
            "sentiment_label": None,
            "event_impact": None,
            "positive_event_score": None,
            "negative_event_score": None,
            "event_strength": None,
            "event_direction": None,
            "matched_positive_events": [],
            "matched_negative_events": [],
            "freshness_score": None,
            "source_credibility": None,
            "impact": None,
            "magnitude_raw": None,
            "signed_raw": None,
            "classification_raw": None,
            "magnitude_calibrated": None,
            "signed_calibrated": None,
            "classification_calibrated": None,
            "calibrated_confidence": None,
            "prediction_reliability": None,
            "expected_next_day_move": None,
            "predicted_move_interval_low": None,
            "predicted_move_interval_high": None,
            "prediction_interval_confidence_level": None,
            "prediction_horizon_label": None,
            "regression_beta": None,
            "regression_intercept": None,
            "regression_r2": None,
            "regression_direction_accuracy": None,
            "regression_sample_count": None,
            "realized_response": None,
            "ret_24h": None,
            "observed_move_horizon_label": None,
            "price_response_market_session": None,
            "price_response_timing_confidence": None,
            "price_response_source": None,
            "status": "review_only_unscored",
            "pipeline_status": "review_only_unscored",
            "scoring_status": "not_scored_alias_match",
            "price_response_status": "not_scored",
            "calibration_status": "not_scored",
            "cache_hit_article": False,
            "cache_hit_asset": False,
            "display_status": "suppressed",
            "filter_reason": self._review_only_filter_reason(),
        }

    def _load_display_articles(
        self,
        asset: CanonicalAsset,
        *,
        matched_articles: list[ScoredArticle],
        lookback_hours: int,
        buffered_results: Optional[dict[str, Any]] = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        effective_lookback = lookback_hours
        if buffered_results and buffered_results.get("used"):
            effective_lookback = max(lookback_hours, int(buffered_results.get("fallback_lookback_hours") or lookback_hours))
        since = datetime.now(timezone.utc) - timedelta(hours=effective_lookback)
        visible_items: list[dict[str, Any]] = []
        visible_keys: set[tuple[str, str]] = set()
        for article in matched_articles:
            feed_item = article.to_feed_item()
            feed_item["display_status"] = "visible"
            feed_item["filter_reason"] = None
            visible_items.append(feed_item)
            visible_keys.add((article.canonical_url, title_hash(article.title)))

        review_only_items: list[dict[str, Any]] = []
        seen_review_keys: set[tuple[str, str]] = set()
        try:
            review_rows = self._fetch_recent_rows(
                asset=asset,
                since=since,
                limit=max(limit * 3, 240),
                matched_only=True,
            )
        except Exception as exc:
            logger.warning("Falling back to scored-only message feed for %s after review-only load failed: %s", asset.symbol, exc)
            review_rows = []

        for row in review_rows:
            review_item = self._row_to_review_feed_item(asset, row)
            if not review_item:
                continue
            review_key = (review_item["canonical_url"], title_hash(review_item["title"]))
            if review_key in visible_keys or review_key in seen_review_keys:
                continue
            seen_review_keys.add(review_key)
            review_only_items.append(review_item)
            if len(review_only_items) >= self.REVIEW_ONLY_ALIAS_MAX_ITEMS:
                break

        def _item_sort_key(item: dict[str, Any]) -> datetime:
            published_value = item.get("published_at")
            if not published_value:
                return datetime.min.replace(tzinfo=timezone.utc)
            try:
                return _ensure_utc(datetime.fromisoformat(str(published_value).replace("Z", "+00:00"))) or datetime.min.replace(tzinfo=timezone.utc)
            except Exception:
                return datetime.min.replace(tzinfo=timezone.utc)

        display_items = sorted(
            visible_items,
            key=_item_sort_key,
            reverse=True,
        )
        review_items_sorted = sorted(
            review_only_items,
            key=_item_sort_key,
            reverse=True,
        )
        return [*display_items, *review_items_sorted]

    def _order_articles_for_module(
        self,
        articles: list[ScoredArticle],
        *,
        message_module: str,
    ) -> list[ScoredArticle]:
        module = normalize_message_module(message_module)
        if module == "government":
            def _country_rank(country_code: str) -> int:
                return _GOVERNMENT_FEED_COUNTRY_PRIORITY.get(str(country_code or "").strip().upper(), len(_GOVERNMENT_FEED_COUNTRY_PRIORITY) + 100)

            def _snapshot_ts(article: ScoredArticle) -> float:
                value = article.module_metadata.get("snapshot_as_of") if isinstance(article.module_metadata, dict) else None
                if not value:
                    return 0.0
                try:
                    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
                except Exception:
                    return 0.0

            ranked = sorted(
                articles,
                key=lambda article: (
                    0 if str((article.module_metadata or {}).get("source_kind") or "").strip().lower().startswith("official") else 1,
                    _country_rank((article.module_metadata or {}).get("country_code")),
                    _GOVERNMENT_FEED_DIRECTNESS_PRIORITY.get(str((article.module_metadata or {}).get("directness") or "").strip().lower(), 20),
                    -abs(float(article.signed_impact_raw or 0.0)),
                    -float((article.module_metadata or {}).get("asset_impact_factor") or 0.0),
                    -_snapshot_ts(article),
                    article.title,
                ),
            )
            buckets: dict[str, list[ScoredArticle]] = defaultdict(list)
            country_order: list[str] = []
            for article in ranked:
                country_code = str((article.module_metadata or {}).get("country_code") or "ZZ").strip().upper() or "ZZ"
                if country_code not in buckets:
                    country_order.append(country_code)
                buckets[country_code].append(article)
            diversified: list[ScoredArticle] = []
            while True:
                emitted = False
                for country_code in country_order:
                    bucket = buckets.get(country_code) or []
                    if not bucket:
                        continue
                    diversified.append(bucket.pop(0))
                    emitted = True
                if not emitted:
                    break
            return diversified
        if module != "social":
            return sorted(
                articles,
                key=lambda article: article.published_at or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )
        articles = self._filter_social_articles(articles)

        def _social_sort_key(article: ScoredArticle) -> tuple[float, datetime]:
            metadata = article.module_metadata if isinstance(article.module_metadata, dict) else {}
            attention = float(metadata.get("attention_pulse") or 1.0)
            engagement = float(metadata.get("engagement_score") or 0.0)
            noise = float(metadata.get("noise_penalty") or 0.0)
            cluster_size = float(metadata.get("cluster_size") or metadata.get("post_count") or 1.0)
            signed_impact = abs(
                float(
                    article.signed_impact_calibrated
                    if article.signed_impact_calibrated is not None
                    else article.signed_impact_raw or 0.0
                )
            )
            relevance = float(article.relevance_score or 0.0)
            signal = (
                signed_impact
                + relevance * 10.0
                + attention * 3.0
                + engagement * 1.5
                + min(cluster_size, 8.0) * 0.5
                - noise * 6.0
            )
            return (signal, article.published_at or datetime.min.replace(tzinfo=timezone.utc))

        return sorted(articles, key=_social_sort_key, reverse=True)

    def _filter_social_articles(self, articles: list[ScoredArticle]) -> list[ScoredArticle]:
        finance_context_patterns = (
            r"\bstock(?:s)?\b",
            r"\bshares?\b",
            r"\bearnings\b",
            r"\bguidance\b",
            r"\brevenue\b",
            r"\bmarket(?:s)?\b",
            r"\bportfolio\b",
            r"\bpositions?\b",
            r"\boptions?\b",
            r"\bvaluation\b",
            r"\bforecast\b",
            r"\bbullish\b",
            r"\bbearish\b",
            r"\bcrypto\b",
            r"\bforex\b",
            r"\bprice target\b",
            r"\bresistance\b",
            r"\bsupport level\b",
            r"\btrend(?:ing)?\b",
            r"\bpullback\b",
        )
        consumer_noise_patterns = (
            r"\bapplecare\b",
            r"\bairpods?\b",
            r"\bipad question\b",
            r"\btech support\b",
            r"\bbroken\b",
            r"\brepair\b",
            r"\bdriver issue\b",
            r"\bbattery\b",
            r"\bheadphones?\b",
            r"\bgame for apple tv\b",
        )
        consumer_subreddits = {
            "appletv",
            "ipad",
            "iphone",
            "mac",
            "applehelp",
            "buildapc",
            "pcmasterrace",
            "gpurepair",
            "techsupport",
            "teslamodely",
            "phclassifieds",
            "findareferralcode",
        }
        generic_stock_noise_patterns = (
            r"\bportfolio advice\b",
            r"\bthoughts on my portfolio\b",
            r"\bportf[oó]lio\b",
            r"\bfree fractional stock\b",
            r"\breferral code\b",
            r"\blast slot\b",
            r"\bmicrosoft 365\b",
            r"\blowering springs\b",
            r"\bsoftware- chapter\b",
            r"\bget a free\b",
            r"\btfsa\b",
        )
        filtered: list[ScoredArticle] = []
        for article in articles:
            metadata = article.module_metadata or {}
            text = " ".join(part for part in [article.title, article.summary, article.body] if part)
            text_lower = text.lower()
            relevance = float(article.relevance_score or 0.0)
            engagement = float(metadata.get("engagement_score") or 0.0)
            cashtags = {match.strip("$").lower() for match in re.findall(r"\$[A-Za-z]{2,6}\b", text)}
            finance_context = any(re.search(pattern, text_lower) for pattern in finance_context_patterns)
            consumer_noise = any(re.search(pattern, text_lower) for pattern in consumer_noise_patterns)
            subreddit = str(metadata.get("subreddit") or '').strip().lower()
            word_terms = {str(term).strip().lower() for term in metadata.get("word_terms") or [] if term}
            list_like_noise = bool(
                re.search(r"\b(?:what should i do|most trending stocks|most shorted stocks|top \d+ stocks)\b", text_lower)
            ) or (article.asset_type == "stock" and len(cashtags) >= 4)
            if article.asset_type == "stock" and not article.matched_aliases and not finance_context:
                continue
            if article.asset_type == "stock" and subreddit in consumer_subreddits:
                continue
            if article.asset_type == "stock" and not finance_context and word_terms.intersection({'applecare', 'repair', 'battery', 'controllers', 'controller', 'ipad', 'airpods'}):
                continue
            if article.asset_type == "stock" and consumer_noise and not finance_context:
                continue
            if article.asset_type == "stock" and any(re.search(pattern, text_lower) for pattern in generic_stock_noise_patterns):
                continue
            if relevance < 0.22 and list_like_noise:
                continue
            if article.asset_type == "stock" and relevance < 0.42 and engagement < 4.5 and list_like_noise:
                continue
            filtered.append(article)
        if filtered:
            return filtered
        return sorted(
            articles,
            key=lambda article: (
                float(article.relevance_score or 0.0),
                float((article.module_metadata or {}).get("engagement_score") or 0.0),
            ),
            reverse=True,
        )[:3]

    def _build_bundle(
        self,
        asset: CanonicalAsset,
        matched_articles: list[ScoredArticle],
        general_articles: list[ScoredArticle],
        display_articles: Optional[list[dict[str, Any]]] = None,
        providers: Optional[list[ProviderRunResult]] = None,
        refreshed: bool = False,
        persisted_counts: Optional[dict[str, int]] = None,
        refresh_state: Optional[dict[str, Any]] = None,
        message_module: str = "news",
        module_insights: Optional[dict[str, Any]] = None,
    ) -> dict:
        module = normalize_message_module(message_module)
        coverage_status = self._coverage_status(matched_articles, providers)
        provider_dicts = [provider.to_dict() for provider in providers or []]
        latest_asset_article_at = max((article.published_at for article in matched_articles if article.published_at), default=None)
        latest_market_article_at = max((article.published_at for article in general_articles if article.published_at), default=None)
        display_articles = display_articles or list(matched_articles)

        source_breakdown: list[dict[str, Any]] = []
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for article in display_articles:
            grouped[article.get("source") or "Unknown source"].append(article)

        for source, source_articles in sorted(grouped.items(), key=lambda entry: len(entry[1]), reverse=True):
            visible_source_articles = [article for article in matched_articles if article.source == source]
            if visible_source_articles:
                sentiment = self._aggregate(visible_source_articles)
                impact = self._aggregate_impact(visible_source_articles)
            else:
                sentiment = {"average_sentiment": None, "sentiment_label": None}
                impact = {"average_score": None, "impact_label": None}
            source_breakdown.append(
                {
                    "source": source,
                    "article_count": len(source_articles),
                    "visible_article_count": len([article for article in source_articles if article.get("display_status") != "suppressed"]),
                    "suppressed_article_count": len([article for article in source_articles if article.get("display_status") == "suppressed"]),
                    "average_sentiment": sentiment["average_sentiment"],
                    "sentiment_label": sentiment["sentiment_label"],
                    "average_score": impact["average_score"],
                    "impact_label": impact["impact_label"],
                }
            )

        asset_summary = self._summary_payload(matched_articles, coverage_status, len({article.source for article in matched_articles}))
        general_summary = self._summary_payload(
            general_articles,
            "ok" if general_articles else "insufficient_data",
            len({article.source for article in general_articles}),
        )

        return {
            "success": True,
            "module": module,
            "asset": asset.to_dict(),
            "coverage_status": coverage_status,
            "has_buffered_results": bool(matched_articles or general_articles),
            "refreshed": refreshed,
            "refreshed_at": datetime.now(timezone.utc).isoformat(),
            "latest_asset_article_at": latest_asset_article_at.isoformat() if latest_asset_article_at else None,
            "latest_market_article_at": latest_market_article_at.isoformat() if latest_market_article_at else None,
            "persisted": persisted_counts or {"raw": 0, "clean": 0},
            "refresh": refresh_state or {"status": "idle"},
            "summary": {
                "asset_sentiment": asset_summary,
                "general_news_sentiment": general_summary,
                "general_social_sentiment": {
                    "status": "complete" if module == "social" else "not_implemented",
                    "average_sentiment": None,
                    "article_count": None,
                },
                "module_insights": module_insights or {},
            },
            "coverage": {
                "coverage_status": coverage_status,
                "matched_article_count": len(matched_articles),
                "general_article_count": len(general_articles),
                "provider_count": len(provider_dicts),
                "successful_providers": len([provider for provider in provider_dicts if provider["status"] == "ok"]),
                "fallback_activated": any(provider.get("used_fallback") for provider in provider_dicts),
                "providers": provider_dicts,
                "source_breakdown": source_breakdown,
                "pipeline": {
                    "complete_scores": len([article for article in matched_articles if article.scoring_status == "complete"]),
                    "partial_scores": len([article for article in matched_articles if article.scoring_status == "partial"]),
                    "pending_price_labels": len([article for article in matched_articles if article.price_response_status == "pending"]),
                    "complete_calibrations": len([article for article in matched_articles if article.calibration_status == "complete"]),
                },
            },
            "feed_preview": display_articles[:5],
            "modules": {
                "government": {
                    "status": "complete" if module == "government" else "available",
                    "message": "Official policy and central-bank flow are mapped into the same impact pipeline as news.",
                },
                "social": {
                    "status": "complete" if module == "social" else "available",
                    "message": "Clustered social chatter, engagement, and search attention are mapped into asset-level impact.",
                },
            },
        }

    def _serialize_refresh_row(self, row: Optional[dict], *, message_module: str = "news") -> dict[str, Any]:
        module = normalize_message_module(message_module)
        if not row:
            return {"status": "idle", "task_type": task_type_for_module(module, "refresh")}

        payload = row.get("payload") or {}
        if isinstance(payload, str):
            try:
                import json

                payload = json.loads(payload)
            except Exception:
                payload = {}

        base_time = row.get("updated_at") or row.get("claimed_at") or row.get("created_at")
        age_seconds = None
        if base_time:
            age_seconds = round(max(0.0, (datetime.now(timezone.utc) - _ensure_utc(base_time)).total_seconds()), 2)

        task_status = row.get("status") or "idle"
        result = payload.get("result") if isinstance(payload, dict) else None
        status = task_status
        if task_status == "done":
            status = (result or {}).get("status") or "complete"
        return {
            "task_id": row.get("task_id"),
            "task_key": row.get("task_key"),
            "task_type": row.get("task_type"),
            "task_status": task_status,
            "status": status,
            "attempts": row.get("attempts") or 0,
            "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
            "claimed_at": row.get("claimed_at").isoformat() if row.get("claimed_at") else None,
            "updated_at": row.get("updated_at").isoformat() if row.get("updated_at") else None,
            "age_seconds": age_seconds,
            "last_error": row.get("last_error"),
            "reason": payload.get("reason") if isinstance(payload, dict) else None,
            "result": result,
        }

    def _load_refresh_state(
        self,
        asset: CanonicalAsset,
        *,
        lookback_hours: int,
        reason_prefix: Optional[str] = None,
        message_module: str = "news",
    ) -> dict[str, Any]:
        self.ensure_runtime()
        module = normalize_message_module(message_module)
        try:
            with get_cursor(cursor_factory=RealDictCursor) as cursor:
                where = [
                    "task_type = %s",
                    "payload->>'canonical_asset' = %s",
                    "COALESCE(payload->>'asset_type', '') = %s",
                    "COALESCE((payload->>'lookback_hours')::INTEGER, %s) = %s",
                ]
                params: list[Any] = [
                    task_type_for_module(module, "refresh"),
                    asset.symbol,
                    asset.asset_type or "",
                    lookback_hours,
                    lookback_hours,
                ]
                if reason_prefix:
                    where.append("COALESCE(payload->>'reason', '') LIKE %s")
                    params.append(f"{reason_prefix}%")
                cursor.execute(
                    f"""
                    SELECT
                        task_id,
                        task_type,
                        task_key,
                        status,
                        attempts,
                        created_at,
                        claimed_at,
                        updated_at,
                        last_error,
                        payload
                    FROM analytics.message_task_queue
                    WHERE {" AND ".join(where)}
                    ORDER BY
                        CASE
                            WHEN status = 'running'
                                 AND claimed_at IS NOT NULL
                                 AND claimed_at >= NOW() - (%s || ' minutes')::interval THEN 0
                            WHEN status = 'queued' THEN 1
                            WHEN status = 'running' THEN 2
                            ELSE 3
                        END ASC,
                        COALESCE(updated_at, claimed_at, created_at) DESC,
                        created_at DESC
                    LIMIT 1
                    """,
                    tuple([*params, DEFAULT_TASK_STALE_MINUTES]),
                )
                row = cursor.fetchone()
        except Exception:
            return {"status": "idle", "task_type": task_type_for_module(module, "refresh")}
        return self._serialize_refresh_row(row, message_module=module)

    def _load_auto_refresh_state(
        self,
        asset: CanonicalAsset,
        *,
        lookback_hours: int,
        message_module: str = "news",
    ) -> dict[str, Any]:
        refresh_state = self._load_refresh_state(
            asset,
            lookback_hours=lookback_hours,
            reason_prefix="auto_daily:",
            message_module=message_module,
        )
        local_now = self._local_now()
        today_key = self._auto_refresh_day_key(local_now)
        reason = refresh_state.get("reason") or ""
        attempted_today = reason == f"auto_daily:{today_key}"
        window_open = local_now.hour >= self._auto_refresh_hour
        next_window_at = self._next_auto_refresh_window(local_now).isoformat()

        if refresh_state.get("status") in {"queued", "running"} and attempted_today:
            status = refresh_state.get("status")
        elif attempted_today:
            status = refresh_state.get("status") or "complete"
        else:
            status = "waiting_for_window" if not window_open else "idle"

        return {
            **refresh_state,
            "status": status,
            "window_open": window_open,
            "today_attempted": attempted_today,
            "window_day": today_key,
            "next_window_at": next_window_at,
            "timezone": getattr(self._auto_refresh_tz, "key", "UTC"),
            "hour": self._auto_refresh_hour,
        }

    def _should_queue_daily_auto_refresh(self, auto_refresh_state: dict[str, Any]) -> bool:
        if not auto_refresh_state.get("window_open"):
            return False
        if auto_refresh_state.get("today_attempted"):
            return False
        return auto_refresh_state.get("status") in {"idle", "waiting_for_window"}

    def _should_queue_empty_bootstrap_refresh(
        self,
        *,
        bundle: dict[str, Any],
        refresh_state: dict[str, Any],
        message_module: str,
    ) -> bool:
        module = normalize_message_module(message_module)
        if module == "news":
            return False
        if bundle.get("items") or bundle.get("count") or bundle.get("coverage_status") not in {"insufficient_data", "low_coverage"}:
            return False
        if refresh_state.get("status") in {"queued", "running"}:
            return False
        reason = str(refresh_state.get("reason") or "")
        today_key = self._auto_refresh_day_key()
        return reason != f"bootstrap_empty:{today_key}"

    def request_news_refresh(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
        reason: str = "manual",
        message_module: str = "news",
    ) -> dict[str, Any]:
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        module = normalize_message_module(message_module)
        reason_bucket = reason or "manual"
        if reason_bucket.startswith("manual"):
            reason_bucket = "manual"
        task_type = task_type_for_module(module, "refresh")
        enqueue_message_task(
            task_type,
            f"{task_type}:{SCORING_VERSION}:{canonical_asset.symbol}:{canonical_asset.asset_type}:{lookback_hours}:{reason_bucket}",
            {
                "message_module": module,
                "canonical_asset": canonical_asset.symbol,
                "asset_type": canonical_asset.asset_type,
                "display_name": canonical_asset.display_name,
                "lookback_hours": lookback_hours,
                "reason": reason,
                "requested_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return {
            "success": True,
            "queued": True,
            "module": module,
            "asset": canonical_asset.to_dict(),
            "refresh": self._load_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module=module),
            "auto_refresh": self._load_auto_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module=module),
        }

    def _request_calibration_refresh(
        self,
        asset_type: str,
        canonical_asset: Optional[str] = None,
        *,
        message_module: str = "news",
    ) -> None:
        if not asset_type or asset_type == "market":
            return
        asset_symbol = (canonical_asset or "").upper().strip()
        module = normalize_message_module(message_module)
        task_type = task_type_for_module(module, "calibration_refresh")
        enqueue_message_task(
            task_type,
            f"{task_type}:{SCORING_VERSION}:{asset_type}:{asset_symbol or 'ALL'}",
            {"message_module": module, "asset_type": asset_type, "canonical_asset": asset_symbol},
        )

    def _load_best_available_matched_articles(
        self,
        asset: CanonicalAsset,
        *,
        lookback_hours: int,
        limit: int,
        message_module: str = "news",
    ) -> tuple[list[ScoredArticle], dict[str, Any]]:
        now = datetime.now(timezone.utc)
        primary_since = now - timedelta(hours=lookback_hours)
        primary_articles = self._load_scored_articles(
            asset,
            since=primary_since,
            limit=limit,
            matched_only=True,
            message_module=message_module,
            bootstrap=message_module == "news",
        )
        metadata = {
            "used": False,
            "primary_lookback_hours": int(lookback_hours),
            "fallback_lookback_hours": None,
            "fresh_article_count": len(primary_articles),
            "buffered_article_count": 0,
            "latest_buffered_article_at": None,
        }
        if primary_articles or asset.asset_type == "market":
            return primary_articles, metadata

        fallback_hours = max(int(lookback_hours), int(self.BUFFER_LOOKBACK_HOURS))
        if fallback_hours <= lookback_hours:
            return primary_articles, metadata

        buffered_since = now - timedelta(hours=fallback_hours)
        buffered_articles = self._load_scored_articles(
            asset,
            since=buffered_since,
            limit=limit,
            matched_only=True,
            message_module=message_module,
            bootstrap=False,
        )
        if buffered_articles:
            latest_buffered_article_at = max(
                (article.published_at for article in buffered_articles if article.published_at),
                default=None,
            )
            metadata.update(
                {
                    "used": True,
                    "fallback_lookback_hours": fallback_hours,
                    "buffered_article_count": len(buffered_articles),
                    "latest_buffered_article_at": latest_buffered_article_at.isoformat() if latest_buffered_article_at else None,
                }
            )
            return buffered_articles, metadata

        metadata["fallback_lookback_hours"] = fallback_hours
        return primary_articles, metadata

    def _load_from_store(self, asset: CanonicalAsset, *, lookback_hours: int, message_module: str = "news") -> dict:
        since = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
        matched_articles, buffered_results = self._load_best_available_matched_articles(
            asset,
            lookback_hours=lookback_hours,
            limit=150,
            message_module=message_module,
        )
        if message_module == "social":
            matched_articles = self._filter_social_articles(matched_articles)
        ordered_articles = self._order_articles_for_module(matched_articles, message_module=message_module)
        display_articles = (
            self._load_display_articles(
                asset,
                matched_articles=ordered_articles,
                lookback_hours=lookback_hours,
                buffered_results=buffered_results,
            )
            if message_module == "news"
            else [article.to_feed_item() for article in ordered_articles]
        )
        market_asset = normalize_asset_query("MARKET", asset_type="market")
        general_articles = self._load_scored_articles(
            market_asset,
            since=since,
            limit=150,
            matched_only=False,
            message_module=message_module,
            bootstrap=message_module == "news",
        )
        if message_module != "news" and not general_articles:
            general_articles = matched_articles
        module_insights = (
            build_social_module_insights(matched_articles)
            if message_module == "social"
            else build_government_module_insights(matched_articles, asset=asset)
            if message_module == "government"
            else {}
        )
        refresh_state = self._load_refresh_state(asset, lookback_hours=lookback_hours, message_module=message_module)
        bundle = self._build_bundle(
            asset,
            matched_articles,
            general_articles,
            display_articles=display_articles,
            providers=None,
            refreshed=False,
            refresh_state=refresh_state,
            message_module=message_module,
            module_insights=module_insights,
        )
        bundle["buffered_results"] = buffered_results
        return bundle

    def _queue_daily_auto_refresh_if_needed(
        self,
        *,
        asset: CanonicalAsset,
        lookback_hours: int,
        bundle: dict[str, Any],
        message_module: str = "news",
    ) -> dict[str, Any]:
        module = normalize_message_module(message_module)
        refresh_state = bundle.get("refresh") or self._load_refresh_state(asset, lookback_hours=lookback_hours, message_module=module)
        auto_refresh_state = self._load_auto_refresh_state(asset, lookback_hours=lookback_hours, message_module=message_module)
        if self._should_queue_daily_auto_refresh(auto_refresh_state):
            refresh_request = self.request_news_refresh(
                asset=asset.symbol,
                asset_type=asset.asset_type,
                display_name=asset.display_name,
                lookback_hours=lookback_hours,
                reason=f"auto_daily:{self._auto_refresh_day_key()}",
                message_module=module,
            )
            bundle["refresh"] = refresh_request.get("refresh") or bundle.get("refresh") or {"status": "idle"}
            refresh_state = bundle["refresh"]
            auto_refresh_state = refresh_request.get("auto_refresh") or self._load_auto_refresh_state(
                asset,
                lookback_hours=lookback_hours,
                message_module=module,
            )
        elif self._should_queue_empty_bootstrap_refresh(bundle=bundle, refresh_state=refresh_state, message_module=module):
            refresh_request = self.request_news_refresh(
                asset=asset.symbol,
                asset_type=asset.asset_type,
                display_name=asset.display_name,
                lookback_hours=lookback_hours,
                reason=f"bootstrap_empty:{self._auto_refresh_day_key()}",
                message_module=module,
            )
            bundle["refresh"] = refresh_request.get("refresh") or bundle.get("refresh") or {"status": "idle"}
        bundle["auto_refresh"] = auto_refresh_state
        return bundle

    def _load_page_bundle(
        self,
        *,
        asset: CanonicalAsset,
        lookback_hours: int,
        limit: int,
        auto_refresh: bool,
        message_module: str = "news",
    ) -> dict[str, Any]:
        since = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
        matched_articles, buffered_results = self._load_best_available_matched_articles(
            asset,
            lookback_hours=lookback_hours,
            limit=max(limit, 120),
            message_module=message_module,
        )
        if message_module == "social":
            matched_articles = self._filter_social_articles(matched_articles)
        ordered_articles = self._order_articles_for_module(matched_articles, message_module=message_module)
        market_asset = normalize_asset_query("MARKET", asset_type="market")
        general_articles = self._load_scored_articles(
            market_asset,
            since=since,
            limit=80,
            matched_only=False,
            message_module=message_module,
            bootstrap=message_module == "news",
        )
        if message_module != "news" and not general_articles:
            general_articles = matched_articles
        display_articles = (
            self._load_display_articles(
                asset,
                matched_articles=ordered_articles,
                lookback_hours=lookback_hours,
                buffered_results=buffered_results,
                limit=max(limit, 200),
            )
            if message_module == "news"
            else [article.to_feed_item() for article in self._order_articles_for_module(general_articles, message_module=message_module)]
            if message_module == "government" and general_articles
            else [article.to_feed_item() for article in ordered_articles]
        )
        module_insights = (
            build_social_module_insights(matched_articles)
            if message_module == "social"
            else build_government_module_insights(matched_articles, asset=asset)
            if message_module == "government"
            else {}
        )
        bundle = self._build_bundle(
            asset,
            matched_articles,
            general_articles,
            display_articles=display_articles,
            providers=None,
            refreshed=False,
            refresh_state=self._load_refresh_state(asset, lookback_hours=lookback_hours, message_module=message_module),
            message_module=message_module,
            module_insights=module_insights,
        )
        bundle["buffered_results"] = buffered_results
        bundle["items"] = display_articles[:limit]
        bundle["count"] = len(bundle["items"])
        if auto_refresh:
            bundle = self._queue_daily_auto_refresh_if_needed(
                asset=asset,
                lookback_hours=lookback_hours,
                bundle=bundle,
                message_module=message_module,
            )
        else:
            bundle["auto_refresh"] = self._load_auto_refresh_state(
                asset,
                lookback_hours=lookback_hours,
                message_module=message_module,
            )
        return bundle

    def _get_module_bundle(
        self,
        *,
        message_module: str,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
        auto_refresh: bool = True,
    ) -> dict:
        module = normalize_message_module(message_module)
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        bundle = self._load_from_store(canonical_asset, lookback_hours=lookback_hours, message_module=module)

        if not auto_refresh:
            return bundle

        asset_summary = bundle.get("summary", {}).get("asset_sentiment", {})
        if asset_summary.get("calibration_status") in {"pending", "insufficient_history"}:
            self._request_calibration_refresh(canonical_asset.asset_type, canonical_asset.symbol, message_module=module)

        return bundle

    def get_news_bundle(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
        auto_refresh: bool = True,
    ) -> dict:
        return self._get_module_bundle(
            message_module="news",
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
            auto_refresh=auto_refresh,
        )

    def _get_module_page(
        self,
        *,
        message_module: str,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
        limit: int = DEFAULT_PAGE_FEED_LIMIT,
        auto_refresh: bool = True,
    ) -> dict:
        module = normalize_message_module(message_module)
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        bundle = self._load_page_bundle(
            asset=canonical_asset,
            lookback_hours=lookback_hours,
            limit=limit,
            auto_refresh=auto_refresh,
            message_module=module,
        )
        asset_summary = bundle.get("summary", {}).get("asset_sentiment", {})
        if asset_summary.get("calibration_status") in {"pending", "insufficient_history"}:
            self._request_calibration_refresh(canonical_asset.asset_type, canonical_asset.symbol, message_module=module)
        return bundle

    def get_news_page(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
        limit: int = DEFAULT_PAGE_FEED_LIMIT,
        auto_refresh: bool = True,
    ) -> dict:
        return self._get_module_page(
            message_module="news",
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
            limit=limit,
            auto_refresh=auto_refresh,
        )

    def refresh_news(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    ) -> dict:
        return self._refresh_news_now(
            message_module="news",
            asset=asset,
            asset_type=asset_type,
            display_name=display_name,
            lookback_hours=lookback_hours,
        )

    def _refresh_news_now(
        self,
        *,
        message_module: str = "news",
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    ) -> dict:
        module = normalize_message_module(message_module)
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        before_since = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
        try:
            before_articles = _retry_deadlock(
                self._load_scored_articles,
                canonical_asset,
                since=before_since,
                limit=150,
                matched_only=True,
                message_module=module,
                bootstrap=False,
            )
        except Exception:
            before_articles = []
        before_keys = {article.article_key for article in before_articles}
        persisted = {"raw": 0, "clean": 0}
        provider_results: list[ProviderRunResult] = []

        if module == "government":
            provider_results = fetch_government_articles(canonical_asset, lookback_hours=lookback_hours)
            for provider in provider_results:
                for item in provider.items:
                    item.raw_payload["message_display_status"] = "visible"
                    item.raw_payload["message_filter_reason"] = None
                counts = self._persist_provider_articles(provider, canonical_asset, message_module=module)
                persisted["raw"] += counts["raw"]
                persisted["clean"] += counts["clean"]
            bootstrap_rows = [
                {
                    "title": item.title,
                    "news_content": item.body or item.summary or "",
                    "content": item.body or item.summary or "",
                    "published_at": item.published_at,
                    "created_at": item.published_at or datetime.now(timezone.utc),
                    "url": item.url,
                    "source_name": provider.name,
                    "raw_payload": item.raw_payload,
                }
                for provider in provider_results
                for item in provider.items
            ]
            if bootstrap_rows:
                market_asset = normalize_asset_query("MARKET", asset_type="market")
                _retry_deadlock(self._bootstrap_rows, market_asset, bootstrap_rows, message_module=module)
                _retry_deadlock(self._bootstrap_rows, canonical_asset, bootstrap_rows, message_module=module)
        elif module == "social":
            social_rows, social_summary = build_social_signal_rows(
                canonical_asset,
                since=before_since,
                limit=max(40, min(120, int(lookback_hours // 2))),
            )
            if social_rows:
                _retry_deadlock(self._bootstrap_rows, canonical_asset, social_rows, message_module=module)
            provider_results = [
                ProviderRunResult(
                    name="Social Signal Engine",
                    status="ok" if social_rows else "failed",
                    items=[],
                    errors=[] if social_rows else ["No social clusters matched this asset in the selected window."],
                    used_fallback=False,
                    deduped_count=max(0, int(social_summary.get("candidate_posts", 0)) - len(social_rows)),
                )
            ]
            persisted = {"raw": int(social_summary.get("candidate_posts") or 0), "clean": len(social_rows)}
        else:
            provider_results = fetch_news_from_publishers(canonical_asset, lookback_hours=lookback_hours)
            scored_articles = self._score_discovered_articles(canonical_asset, provider_results, message_module=module)
            provider_items: dict[str, set[tuple[str, str]]] = defaultdict(set)
            for article in scored_articles:
                provider_items[article.source].add((article.canonical_url, title_hash(article.title)))

            for provider in provider_results:
                visible_keys = provider_items.get(provider.name, set())
                visible_count = 0
                for item in provider.items:
                    article_key = (normalize_canonical_url(item.url), title_hash(item.title))
                    if article_key in visible_keys:
                        item.raw_payload["message_display_status"] = "visible"
                        item.raw_payload["message_filter_reason"] = None
                        visible_count += 1
                    else:
                        item.raw_payload["message_display_status"] = "suppressed"
                        item.raw_payload["message_filter_reason"] = (
                            f"Filtered before the primary feed because relevance stayed below {MIN_RELEVANCE_THRESHOLD:.2f} "
                            "or a stronger duplicate from another source took priority."
                        )
                if visible_count == 0 and provider.status == "ok":
                    provider.status = "failed"
                    provider.errors.append("No relevant articles survived relevance scoring.")
                counts = self._persist_provider_articles(provider, canonical_asset, message_module=module)
                persisted["raw"] += counts["raw"]
                persisted["clean"] += counts["clean"]

        refreshed_bundle = _retry_deadlock(
            self._load_after_refresh,
            canonical_asset,
            provider_results,
            persisted,
            lookback_hours=lookback_hours,
            message_module=module,
        )
        try:
            after_articles = _retry_deadlock(
                self._load_scored_articles,
                canonical_asset,
                since=before_since,
                limit=150,
                matched_only=True,
                message_module=module,
                bootstrap=False,
            )
        except Exception:
            after_articles = []
        after_keys = {article.article_key for article in after_articles}
        new_preview_count = len([key for key in after_keys if key not in before_keys])
        refreshed_bundle["refresh"] = {
            "status": "complete",
            "reason": "manual_refresh",
            "new_matched_articles": new_preview_count,
            "result": {
                "status": "updated" if persisted["raw"] > 0 or persisted["clean"] > 0 or new_preview_count > 0 else "no_new_messages",
                "persisted": persisted,
                "new_matched_articles": new_preview_count,
            },
        }
        return refreshed_bundle

    def _load_after_refresh(
        self,
        asset: CanonicalAsset,
        providers: list[ProviderRunResult],
        persisted: dict[str, int],
        *,
        lookback_hours: int,
        message_module: str = "news",
    ) -> dict:
        module = normalize_message_module(message_module)
        since = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
        matched_articles, buffered_results = self._load_best_available_matched_articles(
            asset,
            lookback_hours=lookback_hours,
            limit=150,
            message_module=module,
        )
        if module == "social":
            matched_articles = self._filter_social_articles(matched_articles)
        ordered_articles = self._order_articles_for_module(matched_articles, message_module=module)
        market_asset = normalize_asset_query("MARKET", asset_type="market")
        general_articles = self._load_scored_articles(
            market_asset,
            since=since,
            limit=150,
            matched_only=False,
            message_module=module,
            bootstrap=False,
        )
        if module != "news" and not general_articles:
            general_articles = matched_articles
        display_articles = (
            self._load_display_articles(
                asset,
                matched_articles=ordered_articles,
                lookback_hours=lookback_hours,
                buffered_results=buffered_results,
            )
            if module == "news"
            else [article.to_feed_item() for article in self._order_articles_for_module(general_articles, message_module=module)]
            if module == "government" and general_articles
            else [article.to_feed_item() for article in ordered_articles]
        )
        module_insights = (
            build_social_module_insights(matched_articles)
            if module == "social"
            else build_government_module_insights(matched_articles, asset=asset)
            if module == "government"
            else {}
        )
        bundle = self._build_bundle(
            asset,
            matched_articles,
            general_articles,
            display_articles=display_articles,
            providers=providers,
            refreshed=True,
            persisted_counts=persisted,
            refresh_state={
                "status": "complete",
                "reason": f"refresh_{module}",
                "result": {
                    "status": "updated" if (persisted.get("raw", 0) or persisted.get("clean", 0)) else "no_new_messages",
                    "persisted": persisted,
                },
            },
            message_module=module,
            module_insights=module_insights,
        )
        bundle["buffered_results"] = buffered_results
        return bundle

    def get_news_summary(self, **kwargs) -> dict:
        return self.get_news_bundle(**kwargs)

    def get_news_feed(self, *, limit: int = 25, **kwargs) -> dict:
        asset = self._resolve_asset_query(
            asset=kwargs.get("asset"),
            asset_type=kwargs.get("asset_type"),
            display_name=kwargs.get("display_name"),
        )
        bundle = self.get_news_bundle(**kwargs)
        matched_articles, buffered_results = self._load_best_available_matched_articles(
            asset,
            lookback_hours=int(kwargs.get("lookback_hours", self.DEFAULT_LOOKBACK_HOURS)),
            limit=limit,
            message_module="news",
        )
        return {
            "success": True,
            "module": "news",
            "asset": asset.to_dict(),
            "coverage_status": bundle["coverage_status"],
            "count": len(matched_articles),
            "items": [article.to_feed_item() for article in matched_articles],
            "buffered_results": bundle.get("buffered_results") or buffered_results,
            "module_status": bundle["modules"],
            "refresh": bundle.get("refresh") or {"status": "idle"},
        }

    def get_news_coverage(self, **kwargs) -> dict:
        bundle = self.get_news_bundle(**kwargs)
        return {
            "success": True,
            "module": "news",
            "asset": bundle["asset"],
            "coverage_status": bundle["coverage_status"],
            "coverage": bundle["coverage"],
            "refresh": bundle.get("refresh") or {"status": "idle"},
        }

    def get_news_refresh_status(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    ) -> dict:
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        return {
            "success": True,
            "module": "news",
            "asset": canonical_asset.to_dict(),
            "refresh": self._load_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module="news"),
            "auto_refresh": self._load_auto_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module="news"),
        }

    def get_government_page(self, **kwargs) -> dict:
        return self._get_module_page(message_module="government", **kwargs)

    def get_government_summary(self, **kwargs) -> dict:
        return self._get_module_bundle(message_module="government", **kwargs)

    def get_government_feed(self, *, limit: int = 25, **kwargs) -> dict:
        bundle = self._get_module_page(message_module="government", limit=limit, **kwargs)
        return {
            "success": True,
            "module": "government",
            "asset": bundle["asset"],
            "coverage_status": bundle["coverage_status"],
            "count": bundle.get("count", len(bundle.get("items") or [])),
            "items": bundle.get("items") or [],
            "refresh": bundle.get("refresh") or {"status": "idle"},
            "module_status": bundle.get("modules") or {},
        }

    def refresh_government(self, **kwargs) -> dict:
        return self._refresh_news_now(message_module="government", **kwargs)

    def request_government_refresh(self, **kwargs) -> dict:
        return self.request_news_refresh(message_module="government", **kwargs)

    def get_government_refresh_status(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    ) -> dict:
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        return {
            "success": True,
            "module": "government",
            "asset": canonical_asset.to_dict(),
            "refresh": self._load_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module="government"),
            "auto_refresh": self._load_auto_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module="government"),
        }

    def get_social_page(self, **kwargs) -> dict:
        return self._get_module_page(message_module="social", **kwargs)

    def get_social_summary(self, **kwargs) -> dict:
        return self._get_module_bundle(message_module="social", **kwargs)

    def get_social_feed(self, *, limit: int = 25, **kwargs) -> dict:
        bundle = self._get_module_page(message_module="social", limit=limit, **kwargs)
        return {
            "success": True,
            "module": "social",
            "asset": bundle["asset"],
            "coverage_status": bundle["coverage_status"],
            "count": bundle.get("count", len(bundle.get("items") or [])),
            "items": bundle.get("items") or [],
            "refresh": bundle.get("refresh") or {"status": "idle"},
            "module_status": bundle.get("modules") or {},
        }

    def refresh_social(self, **kwargs) -> dict:
        return self._refresh_news_now(message_module="social", **kwargs)

    def request_social_refresh(self, **kwargs) -> dict:
        return self.request_news_refresh(message_module="social", **kwargs)

    def get_social_refresh_status(
        self,
        *,
        asset: str,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    ) -> dict:
        canonical_asset = self._resolve_asset_query(asset=asset, asset_type=asset_type, display_name=display_name)
        return {
            "success": True,
            "module": "social",
            "asset": canonical_asset.to_dict(),
            "refresh": self._load_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module="social"),
            "auto_refresh": self._load_auto_refresh_state(canonical_asset, lookback_hours=lookback_hours, message_module="social"),
        }

    def get_pipeline_status(self, *, limit: int = 40) -> dict:
        self.ensure_runtime()
        stale_seconds = DEFAULT_TASK_STALE_MINUTES * 60
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status = 'running') AS running_tasks,
                    COUNT(*) FILTER (WHERE status = 'queued' AND available_at <= NOW()) AS ready_queue_tasks,
                    COUNT(*) FILTER (WHERE status = 'queued' AND available_at > NOW()) AS scheduled_tasks,
                    COUNT(*) FILTER (
                        WHERE status = 'queued'
                          AND available_at <= NOW()
                          AND created_at < NOW() - (%s || ' seconds')::interval
                    ) AS stale_backlog_tasks,
                    COUNT(*) FILTER (
                        WHERE status = 'running'
                          AND claimed_at < NOW() - (%s || ' seconds')::interval
                    ) AS stale_running_tasks,
                    COUNT(*) FILTER (WHERE status = 'failed') AS failed_tasks,
                    COUNT(*) FILTER (
                        WHERE status = 'queued'
                          AND available_at <= NOW()
                          AND task_type IN ('price_response', 'government_price_response', 'social_price_response')
                    ) AS ready_price_response_tasks,
                    COUNT(*) FILTER (
                        WHERE status = 'queued'
                          AND available_at <= NOW()
                          AND task_type IN ('news_refresh', 'government_refresh', 'social_refresh')
                    ) AS ready_refresh_tasks
                FROM analytics.message_task_queue
                """,
                (stale_seconds, stale_seconds),
            )
            task_summary = cursor.fetchone() or {}
            cursor.execute(
                """
                SELECT
                    task_id,
                    task_type,
                    task_key,
                    status,
                    attempts,
                    created_at,
                    available_at,
                    claimed_at,
                    updated_at,
                    last_error,
                    payload,
                    CASE
                        WHEN status = 'running' THEN 'running'
                        WHEN status = 'queued' AND available_at > NOW() THEN 'scheduled'
                        WHEN status = 'queued' AND created_at < NOW() - (%s || ' seconds')::interval THEN 'stale_backlog'
                        WHEN status = 'queued' THEN 'ready'
                        ELSE status
                    END AS queue_state,
                    EXTRACT(EPOCH FROM (NOW() - COALESCE(claimed_at, created_at))) AS age_seconds
                FROM analytics.message_task_queue
                WHERE status IN ('queued', 'running', 'failed')
                ORDER BY
                    CASE
                        WHEN status = 'running' THEN 0
                        WHEN status = 'queued' AND available_at <= NOW() THEN 1
                        WHEN status = 'queued' AND available_at > NOW() THEN 2
                        ELSE 3
                    END,
                    COALESCE(claimed_at, created_at) ASC
                LIMIT %s
                """,
                (stale_seconds, limit),
            )
            task_rows = cursor.fetchall()
            cursor.execute(
                """
                SELECT
                    message_module,
                    canonical_asset,
                    asset_type,
                    COUNT(*) FILTER (WHERE scoring_status <> 'complete') AS pending_scores,
                    COUNT(*) FILTER (WHERE price_response_status = 'pending') AS pending_price_labels,
                    COUNT(*) FILTER (WHERE calibration_status IN ('pending', 'insufficient_history')) AS pending_calibrations,
                    COUNT(*) FILTER (WHERE calibration_status = 'insufficient_history') AS insufficient_history_items,
                    MAX(last_updated_at) AS last_updated_at,
                    MIN(created_at) AS oldest_created_at
                FROM analytics.message_asset_scores
                WHERE scoring_version = %s
                GROUP BY message_module, canonical_asset, asset_type
                HAVING
                    COUNT(*) FILTER (WHERE scoring_status <> 'complete') > 0
                    OR COUNT(*) FILTER (WHERE price_response_status = 'pending') > 0
                    OR COUNT(*) FILTER (WHERE calibration_status IN ('pending', 'insufficient_history')) > 0
                ORDER BY pending_price_labels DESC, pending_scores DESC, pending_calibrations DESC, oldest_created_at ASC
                LIMIT %s
                """,
                (SCORING_VERSION, limit),
            )
            score_rows = cursor.fetchall()

        tasks = []
        for row in task_rows or []:
            payload = row.get("payload") or {}
            if isinstance(payload, str):
                try:
                    import json

                    payload = json.loads(payload)
                except Exception:
                    payload = {}
            tasks.append(
                {
                    "task_id": row.get("task_id"),
                    "task_type": row.get("task_type"),
                    "message_module": payload.get("message_module")
                    or ("government" if str(row.get("task_type") or "").startswith("government_") else "social" if str(row.get("task_type") or "").startswith("social_") else "news"),
                    "task_key": row.get("task_key"),
                    "status": row.get("status"),
                    "queue_state": row.get("queue_state"),
                    "attempts": row.get("attempts") or 0,
                    "created_at": row.get("created_at").isoformat() if row.get("created_at") else None,
                    "available_at": row.get("available_at").isoformat() if row.get("available_at") else None,
                    "claimed_at": row.get("claimed_at").isoformat() if row.get("claimed_at") else None,
                    "updated_at": row.get("updated_at").isoformat() if row.get("updated_at") else None,
                    "age_seconds": round(float(row.get("age_seconds") or 0.0), 2),
                    "last_error": row.get("last_error"),
                    "payload": payload,
                }
            )

        pending_scores = []
        for row in score_rows or []:
            oldest_created = _ensure_utc(row.get("oldest_created_at"))
            pending_scores.append(
                {
                    "message_module": row.get("message_module") or "news",
                    "canonical_asset": row.get("canonical_asset"),
                    "asset_type": row.get("asset_type"),
                    "pending_scores": int(row.get("pending_scores") or 0),
                    "pending_price_labels": int(row.get("pending_price_labels") or 0),
                    "pending_calibrations": int(row.get("pending_calibrations") or 0),
                    "insufficient_history_items": int(row.get("insufficient_history_items") or 0),
                    "last_updated_at": row.get("last_updated_at").isoformat() if row.get("last_updated_at") else None,
                    "oldest_age_seconds": round(
                        max(0.0, (datetime.now(timezone.utc) - oldest_created).total_seconds()),
                        2,
                    )
                    if oldest_created
                    else None,
                }
            )

        active_pending_assets = len(
            [
                item
                for item in pending_scores
                if item["pending_scores"] > 0
                or item["pending_price_labels"] > 0
                or (item["pending_calibrations"] - item["insufficient_history_items"]) > 0
            ]
        )
        module_summary: dict[str, dict[str, int]] = defaultdict(lambda: {"tasks": 0, "pending_assets": 0})
        for task in tasks:
            module_summary[task["message_module"]]["tasks"] += 1
        for item in pending_scores:
            module_summary[item["message_module"]]["pending_assets"] += 1

        return {
            "success": True,
            "module": "message_pipeline",
            "summary": {
                "queued_or_running_tasks": int(task_summary.get("running_tasks") or 0) + int(task_summary.get("ready_queue_tasks") or 0),
                "running_tasks": int(task_summary.get("running_tasks") or 0),
                "ready_queue_tasks": int(task_summary.get("ready_queue_tasks") or 0),
                "scheduled_tasks": int(task_summary.get("scheduled_tasks") or 0),
                "stale_backlog_tasks": int(task_summary.get("stale_backlog_tasks") or 0),
                "stale_running_tasks": int(task_summary.get("stale_running_tasks") or 0),
                "ready_price_response_tasks": int(task_summary.get("ready_price_response_tasks") or 0),
                "ready_refresh_tasks": int(task_summary.get("ready_refresh_tasks") or 0),
                "failed_tasks": int(task_summary.get("failed_tasks") or 0),
                "assets_with_pending_work": active_pending_assets,
            },
            "modules": dict(module_summary),
            "tasks": tasks,
            "pending_scores": pending_scores,
        }

    def _legacy_social_feed_preview(
        self,
        *,
        asset: Optional[str] = None,
        asset_type: Optional[str] = None,
        display_name: Optional[str] = None,
        limit: int = 25,
        subreddit: Optional[str] = None,
    ) -> dict:
        import html
        import json
        import re
        import urllib.error
        import urllib.request

        canonical = self._resolve_asset_query(asset=asset or "MARKET", asset_type=asset_type, display_name=display_name)
        lim = max(1, min(int(limit), 100))
        raw_sub = (subreddit or "wallstreetbets").strip()
        sub = re.sub(r"[^A-Za-z0-9_]", "", raw_sub) or "wallstreetbets"
        sub = sub[:50]
        fallback_path = REPO_ROOT / "data" / "social_public_feed_fallback.json"

        def _clean_social_text(value: Optional[str], *, collapse_whitespace: bool = False) -> str:
            if value is None:
                return ""
            s = html.unescape(str(value)).strip()
            if not s:
                return ""
            s = re.sub(r"\*{2,}", "", s)
            s = re.sub(r"_{2,}", "", s)
            if collapse_whitespace:
                s = re.sub(r"\s+", " ", s).strip()
            else:
                s = re.sub(r"[ \t]+", " ", s).strip()
            return s

        def _social_item_dict(
            *,
            title: str,
            summary: str,
            url: str,
            canonical_url: str,
            source: str,
            published_at: Optional[str],
        ) -> dict:
            clean_title = _clean_social_text(title, collapse_whitespace=False) or "Social post"
            clean_summary = _clean_social_text(summary, collapse_whitespace=True) or "No preview text."
            return {
                "title": clean_title,
                "summary": clean_summary[:2000],
                "url": url,
                "canonical_url": canonical_url,
                "source": source,
                "domain": "reddit.com" if "reddit" in source.lower() else "",
                "published_at": published_at,
                "asset_type": canonical.asset_type,
                "canonical_asset": canonical.symbol,
                "matched_aliases": [canonical.symbol],
                "signed_raw": None,
                "impact": None,
                "sentiment_confidence": None,
                "prediction_reliability": None,
                "predicted_move_interval_low": None,
                "predicted_move_interval_high": None,
                "prediction_interval_confidence_level": None,
                "calibration_status": "unavailable",
                "price_response_status": "unavailable",
            }

        def _load_fallback(reason: str) -> dict:
            items: list[dict] = []
            try:
                if fallback_path.is_file():
                    with open(fallback_path, encoding="utf-8") as handle:
                        payload = json.load(handle)
                    raw_items = payload.get("items") if isinstance(payload, dict) else payload
                    if isinstance(raw_items, list):
                        for entry in raw_items[:lim]:
                            if not isinstance(entry, dict):
                                continue
                            title = (entry.get("title") or "Social post").strip()
                            summary = (entry.get("summary") or "").strip()
                            url = (entry.get("url") or "https://www.reddit.com").strip()
                            source = (entry.get("source") or "Social").strip()
                            published = entry.get("published_at")
                            items.append(
                                _social_item_dict(
                                    title=title,
                                    summary=summary or "No preview text.",
                                    url=url,
                                    canonical_url=url,
                                    source=source,
                                    published_at=published if isinstance(published, str) else None,
                                )
                            )
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Social feed fallback read failed: %s", exc)
            return {
                "success": True,
                "module": "social",
                "asset": canonical.to_dict(),
                "coverage_status": "ok" if items else "low_coverage",
                "count": len(items),
                "items": items,
                "data_origin": "fallback_json",
                "fallback_reason": reason,
                "subreddit": sub,
                "module_status": {"government": {"status": "not_implemented"}, "social": {"status": "preview"}},
                "refresh": {"status": "idle"},
            }

        def _fetch_reddit() -> Optional[list[dict]]:
            url = f"https://www.reddit.com/r/{sub}/new.json?limit={lim}"
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "SafeCapitAI/1.0 (MessageIntelligence; educational preview)"},
            )
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError, TypeError) as exc:
                logger.info("Reddit public JSON fetch skipped: %s", exc)
                return None
            children = (data.get("data") or {}).get("children") or []
            out: list[dict] = []
            for child in children:
                if not isinstance(child, dict) or child.get("kind") != "t3":
                    continue
                d = child.get("data") or {}
                if not isinstance(d, dict):
                    continue
                title = (d.get("title") or "").strip()
                if not title:
                    continue
                created = d.get("created_utc")
                try:
                    pub = (
                        datetime.fromtimestamp(float(created), tz=timezone.utc).isoformat()
                        if created is not None
                        else None
                    )
                except (TypeError, ValueError, OSError):
                    pub = None
                is_self = bool(d.get("is_self"))
                permalink_path = d.get("permalink") or ""
                permalink = f"https://www.reddit.com{permalink_path}"
                link_url = (d.get("url_overridden_by_dest") or d.get("url") or permalink).strip()
                dest_url = permalink if is_self else link_url
                selftext = (d.get("selftext") or "").strip()
                score = int(d.get("score") or 0)
                ncom = int(d.get("num_comments") or 0)
                preview = selftext if selftext else f"{score} score · {ncom} comments"
                out.append(
                    _social_item_dict(
                        title=title,
                        summary=preview,
                        url=dest_url,
                        canonical_url=permalink,
                        source=f"reddit/r/{sub}",
                        published_at=pub,
                    )
                )
                if len(out) >= lim:
                    break
            return out or None

        reddit_items = _fetch_reddit()
        if reddit_items:
            return {
                "success": True,
                "module": "social",
                "asset": canonical.to_dict(),
                "coverage_status": "ok",
                "count": len(reddit_items),
                "items": reddit_items,
                "data_origin": "reddit_public_json",
                "subreddit": sub,
                "module_status": {"government": {"status": "not_implemented"}, "social": {"status": "preview"}},
                "refresh": {"status": "idle"},
            }
        return _load_fallback("reddit_unavailable")

    def _legacy_get_stub_summary(self, module: str) -> dict:
        if module == "social":
            return {
                "success": True,
                "module": "social",
                "status": "preview",
                "message": "Public Reddit JSON preview (no API key). Posts load in the feed below; FinBERT-style impact scores are not applied to social yet.",
                "summary": None,
            }
        return {
            "success": True,
            "module": module,
            "status": "not_implemented",
            "message": f"{module.title()} message intelligence is not implemented in phase 1.",
            "summary": None,
        }

    def handle_background_task(self, task: MessageTask | list[MessageTask]) -> None:
        tasks = task if isinstance(task, list) else [task]
        if not tasks:
            return
        task_type = tasks[0].task_type
        if any(entry.task_type != task_type for entry in tasks):
            raise ValueError("Mixed message task batches are not supported")
        if task_type in {"news_refresh", "government_refresh", "social_refresh"}:
            for entry in tasks:
                self._process_news_refresh_task(entry)
            return
        if task_type in {"impact_enrichment", "government_impact_enrichment", "social_impact_enrichment"}:
            self._process_impact_enrichment_batch([entry.payload for entry in tasks])
            return
        if task_type in {"price_response", "government_price_response", "social_price_response"}:
            for entry in tasks:
                _retry_deadlock(self._process_price_response, entry.payload)
            return
        if task_type in {"calibration_refresh", "government_calibration_refresh", "social_calibration_refresh"}:
            for entry in tasks:
                _retry_deadlock(self._process_calibration_refresh, entry.payload)
            return
        raise ValueError(f"Unknown message task type: {task_type}")

    def _process_news_refresh_task(self, task: MessageTask) -> None:
        payload = task.payload or {}
        result = self._refresh_news_now(
            message_module=payload.get("message_module") or ("government" if task.task_type.startswith("government_") else "social" if task.task_type.startswith("social_") else "news"),
            asset=payload.get("canonical_asset") or payload.get("asset") or "MARKET",
            asset_type=payload.get("asset_type"),
            display_name=payload.get("display_name"),
            lookback_hours=int(payload.get("lookback_hours") or self.DEFAULT_LOOKBACK_HOURS),
        )
        refresh_payload = result.get("refresh") or {}
        update_message_task_result(
            task.task_id,
            {
                "status": refresh_payload.get("result", {}).get("status", "updated"),
                "persisted": result.get("persisted", {}),
                "coverage_status": result.get("coverage_status"),
                "matched_articles": result.get("summary", {}).get("asset_sentiment", {}).get("matched_articles"),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    def process_pending_tasks(self, limit: int = 8) -> None:
        from application.services.messages.cache import claim_message_task, mark_message_task_done, mark_message_task_failed

        for index in range(limit):
            task = claim_message_task(f"manual-message-impact-{index}")
            if task is None:
                break
            try:
                self.handle_background_task(task)
                mark_message_task_done(task.task_id)
            except Exception as exc:  # pragma: no cover
                mark_message_task_failed(task.task_id, str(exc), task.attempts)

    def _process_impact_enrichment(self, payload: dict[str, Any]) -> None:
        self._process_impact_enrichment_batch([payload])

    def _empty_calibration_payload(self, status: str = "pending") -> dict[str, Any]:
        return {
            "impact_magnitude_calibrated": None,
            "signed_impact_calibrated": None,
            "classification_calibrated": None,
            "calibrated_confidence": None,
            "expected_next_day_move_24h": None,
            "regression_beta": None,
            "regression_intercept": None,
            "regression_r2": None,
            "regression_direction_accuracy": None,
            "regression_sample_count": None,
            "calibration_status": status,
        }

    def _load_impact_enrichment_item(self, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
        self.ensure_runtime()
        article_id = payload["article_id"]
        message_module = normalize_message_module(payload.get("message_module") or "news")
        asset = normalize_asset_query(
            payload.get("canonical_asset"),
            asset_type=payload.get("asset_type"),
            display_name=payload.get("display_name"),
        )
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT
                    articles.article_id,
                    articles.title,
                    articles.canonical_url,
                    articles.source,
                    articles.published_at,
                    articles.fetched_at,
                    articles.extracted_text,
                    articles.extraction_status,
                    scores.relevance_score,
                    scores.message_module,
                    scores.module_metadata,
                    articles.module_metadata AS article_module_metadata
                FROM analytics.message_news_articles articles
                JOIN analytics.message_asset_scores scores
                  ON scores.article_id = articles.article_id
                 AND scores.canonical_asset = %s
                 AND scores.message_module = %s
                 AND scores.scoring_version = %s
                WHERE articles.article_id = %s
                  AND articles.message_module = %s
                """,
                (asset.symbol, message_module, SCORING_VERSION, article_id, message_module),
            )
            row = cursor.fetchone()
        if not row:
            return None

        text = row.get("extracted_text") or ""
        extraction_status = row.get("extraction_status") or "pending"
        if not text and row.get("canonical_url"):
            text = extract_article_text(row.get("canonical_url") or "")
            extraction_status = "complete" if text else "failed"

        return {
            "article_id": article_id,
            "asset": asset,
            "message_module": message_module,
            "row": row,
            "text": text,
            "extraction_status": extraction_status,
            "sentiment_text": " ".join(part for part in [row.get("title") or "", text[:3000]] if part),
        }

    def _persist_impact_enrichment_item(
        self,
        item: dict[str, Any],
        sentiment: SentimentResult,
        calibration_cache: dict[str, Any],
    ) -> None:
        asset: CanonicalAsset = item["asset"]
        message_module = normalize_message_module(item.get("message_module") or "news")
        row = item["row"]
        text = item["text"]
        extraction_status = item["extraction_status"]
        article_id = item["article_id"]
        event = detect_event_features(row.get("title") or "", text)
        source_credibility = score_source_credibility(row.get("canonical_url") or "", row.get("source") or "")
        module_metadata = _coerce_payload(row.get("module_metadata")) or _coerce_payload(row.get("article_module_metadata"))
        if module_metadata.get("source_credibility_override") is not None:
            source_credibility = float(module_metadata.get("source_credibility_override") or source_credibility)
        freshness = compute_freshness_score(_ensure_utc(row.get("published_at")))
        impact = compute_raw_impact(
            relevance=float(row.get("relevance_score") or 0.0),
            signed_sentiment=sentiment.signed_sentiment,
            event_strength=event.event_strength,
            event_direction=event.event_direction,
            freshness=freshness,
            source_credibility=source_credibility,
        )

        calibration_key = (message_module, asset.asset_type, asset.symbol)
        calibration = calibration_cache.get(calibration_key)
        if calibration_key not in calibration_cache:
            calibration = load_calibration_snapshot(asset.asset_type, asset.symbol, message_module=message_module)
            calibration_cache[calibration_key] = calibration
        applied_calibration = calibration.apply(impact.signed_impact_raw) if calibration is not None else self._empty_calibration_payload()

        with get_cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                _message_asset_lock_params(asset.asset_type, asset.symbol),
            )
            cursor.execute(
                """
                UPDATE analytics.message_news_articles
                SET
                    extracted_text = COALESCE(%s, extracted_text),
                    extraction_status = %s,
                    finbert_positive = %s,
                    finbert_negative = %s,
                    finbert_neutral = %s,
                    finbert_backend = %s,
                    finbert_model = %s,
                    finbert_device = %s,
                    signed_sentiment = %s,
                    sentiment_confidence = %s,
                    positive_event_score = %s,
                    negative_event_score = %s,
                    event_strength = %s,
                    event_direction = %s,
                    matched_positive_events = %s::jsonb,
                    matched_negative_events = %s::jsonb,
                    source_credibility = %s,
                    last_enriched_at = NOW(),
                    last_updated_at = NOW()
                WHERE article_id = %s
                """,
                (
                    text or None,
                    extraction_status,
                    sentiment.positive,
                    sentiment.negative,
                    sentiment.neutral,
                    sentiment.backend,
                    "ProsusAI/finbert" if sentiment.backend.startswith("finbert") else None,
                    sentiment.backend.split(":")[-1] if sentiment.backend.startswith("finbert") else None,
                    sentiment.signed_sentiment,
                    sentiment.confidence,
                    event.positive_event_score,
                    event.negative_event_score,
                    event.event_strength,
                    event.event_direction,
                    __import__("json").dumps(event.matched_positive_events),
                    __import__("json").dumps(event.matched_negative_events),
                    source_credibility,
                    article_id,
                ),
            )
            cursor.execute(
                """
                UPDATE analytics.message_asset_scores
                SET
                    finbert_positive = %s,
                    finbert_negative = %s,
                    finbert_neutral = %s,
                    signed_sentiment = %s,
                    sentiment_confidence = %s,
                    sentiment_backend = %s,
                    sentiment_label = %s,
                    positive_event_score = %s,
                    negative_event_score = %s,
                    event_strength = %s,
                    event_direction = %s,
                    matched_positive_events = %s::jsonb,
                    matched_negative_events = %s::jsonb,
                    freshness_score = %s,
                    source_credibility = %s,
                    impact_magnitude_raw = %s,
                    signed_impact_raw = %s,
                    classification_raw = %s,
                    impact_magnitude_calibrated = %s,
                    signed_impact_calibrated = %s,
                    classification_calibrated = %s,
                    calibrated_confidence = %s,
                    expected_next_day_move_24h = %s,
                    regression_beta = %s,
                    regression_intercept = %s,
                    regression_r2 = %s,
                    regression_direction_accuracy = %s,
                    regression_sample_count = %s,
                    scoring_status = %s,
                    pipeline_status = CASE
                        WHEN %s = 'complete' AND price_response_status = 'complete' THEN 'complete'
                        ELSE 'partial'
                    END,
                    calibration_status = %s,
                    last_scored_at = NOW(),
                    last_updated_at = NOW()
                WHERE article_id = %s
                  AND message_module = %s
                  AND canonical_asset = %s
                  AND scoring_version = %s
                """,
                (
                    sentiment.positive,
                    sentiment.negative,
                    sentiment.neutral,
                    sentiment.signed_sentiment,
                    sentiment.confidence,
                    sentiment.backend,
                    sentiment.label,
                    event.positive_event_score,
                    event.negative_event_score,
                    event.event_strength,
                    event.event_direction,
                    __import__("json").dumps(event.matched_positive_events),
                    __import__("json").dumps(event.matched_negative_events),
                    freshness,
                    source_credibility,
                    impact.impact_magnitude_raw,
                    impact.signed_impact_raw,
                    impact.classification_raw,
                    applied_calibration["impact_magnitude_calibrated"],
                    applied_calibration["signed_impact_calibrated"],
                    applied_calibration["classification_calibrated"],
                    applied_calibration["calibrated_confidence"],
                    applied_calibration["expected_next_day_move_24h"],
                    applied_calibration["regression_beta"],
                    applied_calibration["regression_intercept"],
                    applied_calibration["regression_r2"],
                    applied_calibration["regression_direction_accuracy"],
                    applied_calibration["regression_sample_count"],
                    "complete" if sentiment.backend.startswith("finbert") else "partial",
                    "complete" if sentiment.backend.startswith("finbert") else "partial",
                    applied_calibration["calibration_status"],
                    article_id,
                    message_module,
                    asset.symbol,
                    SCORING_VERSION,
                ),
            )

        published_at = _ensure_utc(row.get("published_at")) or _ensure_utc(row.get("fetched_at")) or datetime.now(timezone.utc)
        enqueue_message_task(
            task_type_for_module(message_module, "price_response"),
            f"{task_type_for_module(message_module, 'price_response')}:{SCORING_VERSION}:{article_id}:{asset.symbol}",
            {
                "article_id": article_id,
                "message_module": message_module,
                "canonical_asset": asset.symbol,
                "asset_type": asset.asset_type,
                "display_name": asset.display_name,
            },
            available_at=published_at + timedelta(hours=24),
        )

    def _process_impact_enrichment_batch(self, payloads: list[dict[str, Any]]) -> None:
        self.ensure_runtime()
        work_items = [item for item in (self._load_impact_enrichment_item(payload) for payload in payloads) if item]
        if not work_items:
            return

        sentiments: list[Optional[SentimentResult]] = [None] * len(work_items)
        sentiment_inputs: list[str] = []
        sentiment_positions: list[int] = []
        for index, item in enumerate(work_items):
            sentiment_text = item.get("sentiment_text") or ""
            if sentiment_text:
                sentiment_inputs.append(sentiment_text)
                sentiment_positions.append(index)
            else:
                sentiments[index] = fallback_sentiment("")

        if sentiment_inputs:
            predicted = get_finbert_scorer().predict(sentiment_inputs)
            for index, sentiment in zip(sentiment_positions, predicted):
                sentiments[index] = sentiment

        calibration_cache: dict[str, Any] = {}
        for item, sentiment in zip(work_items, sentiments):
            self._persist_impact_enrichment_item(item, sentiment or fallback_sentiment(""), calibration_cache)

    def _process_price_response(self, payload: dict[str, Any]) -> None:
        self.ensure_runtime()
        article_id = payload["article_id"]
        message_module = normalize_message_module(payload.get("message_module") or "news")
        asset = normalize_asset_query(
            payload.get("canonical_asset"),
            asset_type=payload.get("asset_type"),
            display_name=payload.get("display_name"),
        )
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT
                    articles.published_at,
                    articles.fetched_at,
                    scores.signed_impact_raw
                FROM analytics.message_news_articles articles
                JOIN analytics.message_asset_scores scores
                  ON scores.article_id = articles.article_id
                 AND scores.canonical_asset = %s
                 AND scores.message_module = %s
                 AND scores.scoring_version = %s
                WHERE articles.article_id = %s
                  AND articles.message_module = %s
                """,
                (asset.symbol, message_module, SCORING_VERSION, article_id, message_module),
            )
            row = cursor.fetchone()
        if not row:
            return

        label = self._price_response_service.compute_24h_response(
            asset,
            _ensure_utc(row.get("published_at")),
            fallback_time=_ensure_utc(row.get("fetched_at")),
        )
        direction_hit = None
        raw_score = row.get("signed_impact_raw")
        if raw_score is not None and label.dir_24h is not None and label.dir_24h != 0:
            direction_hit = int(raw_score > 0) == int(label.dir_24h > 0)

        with get_cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                _message_asset_lock_params(asset.asset_type, asset.symbol),
            )
            cursor.execute(
                """
                UPDATE analytics.message_price_responses
                SET
                    market_timestamp = %s,
                    timing_confidence = %s,
                    market_session = %s,
                    start_price = %s,
                    end_price_24h = %s,
                    ret_24h = %s,
                    abs_ret_24h = %s,
                    dir_24h = %s,
                    direction_hit = %s,
                    label_status = %s,
                    sample_source = %s,
                    computed_at = NOW(),
                    last_updated_at = NOW()
                WHERE article_id = %s
                  AND message_module = %s
                  AND canonical_asset = %s
                """,
                (
                    label.market_timestamp,
                    label.timing_confidence,
                    label.market_session,
                    label.start_price,
                    label.end_price_24h,
                    label.ret_24h,
                    label.abs_ret_24h,
                    label.dir_24h,
                    direction_hit,
                    label.label_status,
                    label.sample_source,
                    article_id,
                    message_module,
                    asset.symbol,
                ),
            )
            cursor.execute(
                """
                UPDATE analytics.message_asset_scores
                SET
                    price_response_status = %s,
                    pipeline_status = CASE
                        WHEN scoring_status = 'complete' AND %s = 'complete' THEN 'complete'
                        WHEN scoring_status IN ('complete', 'partial') THEN 'partial'
                        ELSE pipeline_status
                    END,
                    last_updated_at = NOW()
                WHERE article_id = %s
                  AND message_module = %s
                  AND canonical_asset = %s
                  AND scoring_version = %s
                """,
                (label.label_status, label.label_status, article_id, message_module, asset.symbol, SCORING_VERSION),
            )

        enqueue_message_task(
            task_type_for_module(message_module, "calibration_refresh"),
            f"{task_type_for_module(message_module, 'calibration_refresh')}:{SCORING_VERSION}:{asset.asset_type}:{asset.symbol}",
            {"message_module": message_module, "asset_type": asset.asset_type, "canonical_asset": asset.symbol},
            available_at=datetime.now(timezone.utc),
        )

    def _process_calibration_refresh(self, payload: dict[str, Any]) -> None:
        self.ensure_runtime()
        message_module = normalize_message_module(payload.get("message_module") or "news")
        asset_type = payload["asset_type"]
        canonical_asset = (payload.get("canonical_asset") or "").upper().strip()
        if not asset_type or asset_type == "market":
            # Market-wide calibration can explode in size and is not required for
            # the user-facing asset workflow. Skipping it prevents low-value
            # backlog from blocking interactive refresh jobs.
            logger.info("Skipping calibration refresh for asset_type=%s canonical_asset=%s", asset_type, canonical_asset or "*")
            return
        snapshot = fit_and_store_calibration(asset_type, canonical_asset=canonical_asset or None, message_module=message_module)

        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            if canonical_asset:
                cursor.execute(
                    """
                    SELECT article_id, canonical_asset, signed_impact_raw
                    FROM analytics.message_asset_scores
                    WHERE asset_type = %s
                      AND message_module = %s
                      AND canonical_asset = %s
                      AND scoring_version = %s
                      AND signed_impact_raw IS NOT NULL
                    """,
                    (asset_type, message_module, canonical_asset, SCORING_VERSION),
                )
            else:
                cursor.execute(
                    """
                    SELECT article_id, canonical_asset, signed_impact_raw
                    FROM analytics.message_asset_scores
                    WHERE asset_type = %s
                      AND message_module = %s
                      AND scoring_version = %s
                      AND signed_impact_raw IS NOT NULL
                    """,
                    (asset_type, message_module, SCORING_VERSION),
                )
            rows = cursor.fetchall()

        with get_cursor() as cursor:
            cursor.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                _message_asset_lock_params(asset_type, canonical_asset or "*"),
            )
            rows = sorted(rows, key=lambda row: (str(row["canonical_asset"]), int(row["article_id"])))
            for row in rows:
                applied = snapshot.apply(float(row["signed_impact_raw"]))
                cursor.execute(
                    """
                    UPDATE analytics.message_asset_scores
                    SET
                        impact_magnitude_calibrated = %s,
                        signed_impact_calibrated = %s,
                        classification_calibrated = %s,
                        calibrated_confidence = %s,
                        expected_next_day_move_24h = %s,
                        regression_beta = %s,
                        regression_intercept = %s,
                        regression_r2 = %s,
                        regression_direction_accuracy = %s,
                        regression_sample_count = %s,
                        calibration_status = %s,
                        last_updated_at = NOW()
                    WHERE article_id = %s
                      AND message_module = %s
                      AND canonical_asset = %s
                      AND scoring_version = %s
                    """,
                    (
                        applied["impact_magnitude_calibrated"],
                        applied["signed_impact_calibrated"],
                        applied["classification_calibrated"],
                        applied["calibrated_confidence"],
                        applied["expected_next_day_move_24h"],
                        applied["regression_beta"],
                        applied["regression_intercept"],
                        applied["regression_r2"],
                        applied["regression_direction_accuracy"],
                        applied["regression_sample_count"],
                        applied["calibration_status"],
                        row["article_id"],
                        message_module,
                        row["canonical_asset"],
                        SCORING_VERSION,
                    ),
                )
