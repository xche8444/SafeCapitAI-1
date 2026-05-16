from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
import re
from typing import Any, Optional
from urllib.parse import urlparse, urlunparse

try:
    from psycopg2.extras import Json, RealDictCursor
except Exception:  # pragma: no cover
    Json = None  # type: ignore
    RealDictCursor = None  # type: ignore

try:
    from database.db_pool import get_cursor
except Exception:  # pragma: no cover
    def get_cursor(cursor_factory=None):  # type: ignore
        raise RuntimeError("Database dependencies are unavailable")


logger = logging.getLogger(__name__)

SCORING_VERSION = "message_impact_v1"
CALIBRATION_MODEL_VERSION = "message_impact_calibration_v2"
DEFAULT_TASK_RETRY_LIMIT = 5
DEFAULT_TASK_STALE_MINUTES = 20
_SCHEMA_READY = False


MESSAGE_IMPACT_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS analytics.message_news_articles (
    article_id BIGSERIAL PRIMARY KEY,
    article_key TEXT NOT NULL UNIQUE,
    message_module TEXT NOT NULL DEFAULT 'news',
    raw_news_id BIGINT NULL,
    clean_news_id BIGINT NULL,
    canonical_url TEXT,
    canonical_url_hash TEXT NOT NULL,
    title_hash TEXT NOT NULL,
    domain TEXT,
    title TEXT,
    source TEXT,
    published_at TIMESTAMPTZ,
    fetched_at TIMESTAMPTZ DEFAULT NOW(),
    extracted_text TEXT,
    extraction_status TEXT NOT NULL DEFAULT 'pending',
    timing_confidence TEXT NOT NULL DEFAULT 'high',
    finbert_positive DOUBLE PRECISION NULL,
    finbert_negative DOUBLE PRECISION NULL,
    finbert_neutral DOUBLE PRECISION NULL,
    finbert_backend TEXT,
    finbert_model TEXT,
    finbert_device TEXT,
    signed_sentiment DOUBLE PRECISION NULL,
    sentiment_confidence DOUBLE PRECISION NULL,
    positive_event_score DOUBLE PRECISION NULL,
    negative_event_score DOUBLE PRECISION NULL,
    event_strength DOUBLE PRECISION NULL,
    event_direction INTEGER NULL,
    matched_positive_events JSONB NOT NULL DEFAULT '[]'::jsonb,
    matched_negative_events JSONB NOT NULL DEFAULT '[]'::jsonb,
    source_credibility DOUBLE PRECISION NULL,
    module_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    scoring_version TEXT NOT NULL DEFAULT 'message_impact_v1',
    last_enriched_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_message_news_articles_published
    ON analytics.message_news_articles (published_at DESC);

CREATE INDEX IF NOT EXISTS idx_message_news_articles_domain
    ON analytics.message_news_articles (domain);

CREATE TABLE IF NOT EXISTS analytics.message_asset_scores (
    article_score_id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL REFERENCES analytics.message_news_articles(article_id) ON DELETE CASCADE,
    message_module TEXT NOT NULL DEFAULT 'news',
    canonical_asset TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    alias_set_version TEXT NOT NULL,
    title_component DOUBLE PRECISION NULL,
    lead_component DOUBLE PRECISION NULL,
    body_component DOUBLE PRECISION NULL,
    mention_density_component DOUBLE PRECISION NULL,
    relevance_score DOUBLE PRECISION NULL,
    mention_count INTEGER NULL,
    matched_aliases JSONB NOT NULL DEFAULT '[]'::jsonb,
    finbert_positive DOUBLE PRECISION NULL,
    finbert_negative DOUBLE PRECISION NULL,
    finbert_neutral DOUBLE PRECISION NULL,
    signed_sentiment DOUBLE PRECISION NULL,
    sentiment_confidence DOUBLE PRECISION NULL,
    sentiment_backend TEXT,
    sentiment_label TEXT,
    positive_event_score DOUBLE PRECISION NULL,
    negative_event_score DOUBLE PRECISION NULL,
    event_strength DOUBLE PRECISION NULL,
    event_direction INTEGER NULL,
    matched_positive_events JSONB NOT NULL DEFAULT '[]'::jsonb,
    matched_negative_events JSONB NOT NULL DEFAULT '[]'::jsonb,
    freshness_score DOUBLE PRECISION NULL,
    source_credibility DOUBLE PRECISION NULL,
    impact_magnitude_raw DOUBLE PRECISION NULL,
    signed_impact_raw DOUBLE PRECISION NULL,
    classification_raw TEXT,
    impact_magnitude_calibrated DOUBLE PRECISION NULL,
    signed_impact_calibrated DOUBLE PRECISION NULL,
    classification_calibrated TEXT,
    calibrated_confidence DOUBLE PRECISION NULL,
    expected_next_day_move_24h DOUBLE PRECISION NULL,
    regression_beta DOUBLE PRECISION NULL,
    regression_intercept DOUBLE PRECISION NULL,
    regression_r2 DOUBLE PRECISION NULL,
    regression_direction_accuracy DOUBLE PRECISION NULL,
    regression_sample_count INTEGER NULL,
    scoring_status TEXT NOT NULL DEFAULT 'pending',
    pipeline_status TEXT NOT NULL DEFAULT 'pending',
    price_response_status TEXT NOT NULL DEFAULT 'pending',
    calibration_status TEXT NOT NULL DEFAULT 'pending',
    module_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    scoring_version TEXT NOT NULL DEFAULT 'message_impact_v1',
    cache_hit_article BOOLEAN NOT NULL DEFAULT FALSE,
    cache_hit_asset BOOLEAN NOT NULL DEFAULT FALSE,
    last_scored_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (article_id, canonical_asset, scoring_version)
);

CREATE INDEX IF NOT EXISTS idx_message_asset_scores_asset
    ON analytics.message_asset_scores (canonical_asset, asset_type, last_updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_message_asset_scores_status
    ON analytics.message_asset_scores (scoring_status, calibration_status, price_response_status);

CREATE TABLE IF NOT EXISTS analytics.message_price_responses (
    response_id BIGSERIAL PRIMARY KEY,
    article_id BIGINT NOT NULL REFERENCES analytics.message_news_articles(article_id) ON DELETE CASCADE,
    message_module TEXT NOT NULL DEFAULT 'news',
    canonical_asset TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    market_timestamp TIMESTAMPTZ,
    timing_confidence TEXT NOT NULL DEFAULT 'high',
    market_session TEXT,
    start_price DOUBLE PRECISION NULL,
    end_price_24h DOUBLE PRECISION NULL,
    ret_24h DOUBLE PRECISION NULL,
    abs_ret_24h DOUBLE PRECISION NULL,
    dir_24h INTEGER NULL,
    direction_hit BOOLEAN NULL,
    label_status TEXT NOT NULL DEFAULT 'pending',
    sample_source TEXT,
    computed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (article_id, canonical_asset)
);

CREATE INDEX IF NOT EXISTS idx_message_price_responses_asset
    ON analytics.message_price_responses (canonical_asset, asset_type, computed_at DESC);

CREATE TABLE IF NOT EXISTS analytics.message_calibration_models (
    calibration_id BIGSERIAL PRIMARY KEY,
    message_module TEXT NOT NULL DEFAULT 'news',
    scope_type TEXT NOT NULL DEFAULT 'asset_type',
    asset_type TEXT NOT NULL,
    canonical_asset TEXT NOT NULL DEFAULT '',
    model_version TEXT NOT NULL,
    scoring_version TEXT NOT NULL,
    calibrator_type TEXT NOT NULL,
    sample_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    magnitude_x JSONB NOT NULL DEFAULT '[]'::jsonb,
    magnitude_y JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence_x JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence_y JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS analytics.message_task_queue (
    task_id BIGSERIAL PRIMARY KEY,
    task_type TEXT NOT NULL,
    task_key TEXT NOT NULL UNIQUE,
    payload JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    attempts INTEGER NOT NULL DEFAULT 0,
    available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    claimed_by TEXT,
    claimed_at TIMESTAMPTZ,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_message_task_queue_poll
    ON analytics.message_task_queue (status, available_at, created_at);

ALTER TABLE analytics.message_news_articles
    ADD COLUMN IF NOT EXISTS message_module TEXT NOT NULL DEFAULT 'news';

ALTER TABLE analytics.message_news_articles
    ADD COLUMN IF NOT EXISTS module_metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS message_module TEXT NOT NULL DEFAULT 'news';

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS module_metadata JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE analytics.message_price_responses
    ADD COLUMN IF NOT EXISTS message_module TEXT NOT NULL DEFAULT 'news';

ALTER TABLE analytics.message_calibration_models
    ADD COLUMN IF NOT EXISTS message_module TEXT NOT NULL DEFAULT 'news';

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS expected_next_day_move_24h DOUBLE PRECISION NULL;

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS regression_beta DOUBLE PRECISION NULL;

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS regression_intercept DOUBLE PRECISION NULL;

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS regression_r2 DOUBLE PRECISION NULL;

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS regression_direction_accuracy DOUBLE PRECISION NULL;

ALTER TABLE analytics.message_asset_scores
    ADD COLUMN IF NOT EXISTS regression_sample_count INTEGER NULL;

ALTER TABLE analytics.message_calibration_models
    ADD COLUMN IF NOT EXISTS scope_type TEXT NOT NULL DEFAULT 'asset_type';

ALTER TABLE analytics.message_calibration_models
    ADD COLUMN IF NOT EXISTS canonical_asset TEXT NOT NULL DEFAULT '';

ALTER TABLE analytics.message_calibration_models
    DROP CONSTRAINT IF EXISTS message_calibration_models_asset_type_model_version_scoring_ver_key;

ALTER TABLE analytics.message_calibration_models
    DROP CONSTRAINT IF EXISTS message_calibration_models_asset_type_model_version_scoring_key;

CREATE INDEX IF NOT EXISTS idx_message_news_articles_module
    ON analytics.message_news_articles (message_module, published_at DESC);

CREATE INDEX IF NOT EXISTS idx_message_asset_scores_module
    ON analytics.message_asset_scores (message_module, canonical_asset, asset_type, last_updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_message_price_responses_module
    ON analytics.message_price_responses (message_module, canonical_asset, asset_type, computed_at DESC);

DROP INDEX IF EXISTS analytics.idx_message_calibration_models_scope;

CREATE UNIQUE INDEX IF NOT EXISTS idx_message_calibration_models_scope
    ON analytics.message_calibration_models (message_module, scope_type, asset_type, canonical_asset, model_version, scoring_version);
"""


@dataclass(frozen=True)
class MessageTask:
    task_id: int
    task_type: str
    task_key: str
    payload: dict[str, Any]
    attempts: int


def json_value(value: Any):
    if Json is None:  # pragma: no cover
        return value
    return Json(value)


def ensure_message_impact_schema(force: bool = False) -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY and not force:
        return
    try:
        with get_cursor() as cursor:
            cursor.execute(MESSAGE_IMPACT_SCHEMA_SQL)
        _SCHEMA_READY = True
    except Exception as exc:  # pragma: no cover - DB dependent
        logger.warning("Unable to ensure message impact schema: %s", exc)


def normalize_canonical_url(url: str) -> str:
    parsed = urlparse(url or "")
    sanitized_query_parts = []
    if parsed.query:
        for part in parsed.query.split("&"):
            if not part.lower().startswith(("utm_", "ref=", "source=")):
                sanitized_query_parts.append(part)
    sanitized_query = "&".join(part for part in sanitized_query_parts if part)
    return urlunparse(parsed._replace(query=sanitized_query, fragment="")).rstrip("/")


def normalized_title(title: str) -> str:
    return re.sub(r"\s+", " ", (title or "").strip().lower())


def title_hash(title: str) -> str:
    return hashlib.sha256(normalized_title(title).encode("utf-8")).hexdigest()


def canonical_url_hash(url: str) -> str:
    return hashlib.sha256(normalize_canonical_url(url).encode("utf-8")).hexdigest()


def get_domain(url: str) -> str:
    host = (urlparse(url or "").hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def build_article_key(*, canonical_url: str, title: str, published_at: Optional[datetime], domain: str) -> str:
    published_key = ""
    if published_at:
        normalized_published = published_at.astimezone(timezone.utc).replace(microsecond=0)
        published_key = normalized_published.isoformat()
    stable = "||".join(
        [
            normalize_canonical_url(canonical_url),
            title_hash(title),
            (domain or "").lower(),
            published_key,
        ]
    )
    return hashlib.sha256(stable.encode("utf-8")).hexdigest()


def alias_set_version(aliases: tuple[str, ...]) -> str:
    payload = "||".join(sorted({(alias or "").strip().lower() for alias in aliases if alias}))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def enqueue_message_task(
    task_type: str,
    task_key: str,
    payload: dict[str, Any],
    *,
    available_at: Optional[datetime] = None,
) -> None:
    ensure_message_impact_schema()
    try:
        with get_cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO analytics.message_task_queue (
                    task_type,
                    task_key,
                    payload,
                    status,
                    available_at,
                    attempts,
                    updated_at
                )
                VALUES (%s, %s, %s::jsonb, 'queued', COALESCE(%s, NOW()), 0, NOW())
                ON CONFLICT (task_key) DO UPDATE
                SET
                    payload = EXCLUDED.payload,
                    task_type = EXCLUDED.task_type,
                    status = CASE
                        WHEN analytics.message_task_queue.status = 'running'
                             AND analytics.message_task_queue.claimed_at IS NOT NULL
                             AND analytics.message_task_queue.claimed_at >= NOW() - (%s || ' minutes')::interval
                        THEN analytics.message_task_queue.status
                        ELSE 'queued'
                    END,
                    claimed_by = CASE
                        WHEN analytics.message_task_queue.status = 'running'
                             AND analytics.message_task_queue.claimed_at IS NOT NULL
                             AND analytics.message_task_queue.claimed_at >= NOW() - (%s || ' minutes')::interval
                        THEN analytics.message_task_queue.claimed_by
                        ELSE NULL
                    END,
                    claimed_at = CASE
                        WHEN analytics.message_task_queue.status = 'running'
                             AND analytics.message_task_queue.claimed_at IS NOT NULL
                             AND analytics.message_task_queue.claimed_at >= NOW() - (%s || ' minutes')::interval
                        THEN analytics.message_task_queue.claimed_at
                        ELSE NULL
                    END,
                    available_at = CASE
                        WHEN analytics.message_task_queue.status = 'running'
                             AND analytics.message_task_queue.claimed_at IS NOT NULL
                             AND analytics.message_task_queue.claimed_at >= NOW() - (%s || ' minutes')::interval
                        THEN analytics.message_task_queue.available_at
                        ELSE LEAST(analytics.message_task_queue.available_at, COALESCE(EXCLUDED.available_at, NOW()), NOW())
                    END,
                    updated_at = NOW()
                """,
                (
                    task_type,
                    task_key,
                    json.dumps(payload, default=str),
                    available_at,
                    DEFAULT_TASK_STALE_MINUTES,
                    DEFAULT_TASK_STALE_MINUTES,
                    DEFAULT_TASK_STALE_MINUTES,
                    DEFAULT_TASK_STALE_MINUTES,
                ),
            )
    except Exception as exc:  # pragma: no cover - DB dependent
        logger.warning("Unable to enqueue message task %s: %s", task_key, exc)


def claim_message_task(worker_name: str, *, task_type: Optional[str] = None) -> Optional[MessageTask]:
    tasks = claim_message_tasks(worker_name, limit=1, task_type=task_type)
    return tasks[0] if tasks else None


def claim_message_tasks(
    worker_name: str,
    *,
    limit: int = 1,
    task_type: Optional[str] = None,
) -> list[MessageTask]:
    ensure_message_impact_schema()
    safe_limit = max(1, min(int(limit or 1), 64))
    try:
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            _recover_stale_message_tasks(cursor)
            cursor.execute(
                """
                WITH next_tasks AS (
                    SELECT task_id
                    FROM analytics.message_task_queue
                    WHERE status = 'queued'
                      AND available_at <= NOW()
                      AND (%s IS NULL OR task_type = %s)
                    ORDER BY
                        CASE task_type
                            WHEN 'news_refresh' THEN 0
                            WHEN 'government_refresh' THEN 0
                            WHEN 'social_refresh' THEN 0
                            WHEN 'impact_enrichment' THEN 1
                            WHEN 'government_impact_enrichment' THEN 1
                            WHEN 'social_impact_enrichment' THEN 1
                            WHEN 'calibration_refresh' THEN 2
                            WHEN 'government_calibration_refresh' THEN 2
                            WHEN 'social_calibration_refresh' THEN 2
                            WHEN 'price_response' THEN 3
                            WHEN 'government_price_response' THEN 3
                            WHEN 'social_price_response' THEN 3
                            ELSE 9
                        END ASC,
                        available_at ASC,
                        created_at ASC
                    FOR UPDATE SKIP LOCKED
                    LIMIT %s
                )
                UPDATE analytics.message_task_queue AS queue
                SET
                    status = 'running',
                    attempts = attempts + 1,
                    claimed_by = %s,
                    claimed_at = NOW(),
                    updated_at = NOW()
                FROM next_tasks
                WHERE queue.task_id = next_tasks.task_id
                RETURNING queue.task_id, queue.task_type, queue.task_key, queue.payload, queue.attempts
                """,
                (task_type, task_type, safe_limit, worker_name),
            )
            rows = cursor.fetchall()
        tasks: list[MessageTask] = []
        for row in rows or []:
            payload = row.get("payload") or {}
            if isinstance(payload, str):
                payload = json.loads(payload)
            tasks.append(
                MessageTask(
                    task_id=row["task_id"],
                    task_type=row["task_type"],
                    task_key=row["task_key"],
                    payload=payload,
                    attempts=row["attempts"],
                )
            )
        return tasks
    except Exception as exc:  # pragma: no cover
        logger.warning("Unable to claim message task: %s", exc)
        return []


def _recover_stale_message_tasks(cursor, *, force_all: bool = False) -> None:
    if force_all:
        cursor.execute(
            """
            UPDATE analytics.message_task_queue
            SET
                status = 'queued',
                claimed_by = NULL,
                claimed_at = NULL,
                available_at = NOW(),
                last_error = COALESCE(last_error, '') || CASE WHEN COALESCE(last_error, '') = '' THEN '' ELSE E'\n' END || 'Recovered startup-orphaned running task',
                updated_at = NOW()
            WHERE status = 'running'
            """
        )
        return

    cursor.execute(
        """
        UPDATE analytics.message_task_queue
        SET
            status = 'queued',
            claimed_by = NULL,
            claimed_at = NULL,
            available_at = NOW(),
            last_error = COALESCE(last_error, '') || CASE WHEN COALESCE(last_error, '') = '' THEN '' ELSE E'\n' END || 'Recovered stale running task',
            updated_at = NOW()
        WHERE status = 'running'
          AND claimed_at IS NOT NULL
          AND claimed_at < NOW() - (%s || ' minutes')::interval
        """,
        (DEFAULT_TASK_STALE_MINUTES,),
    )


def recover_stale_message_tasks(*, force_all: bool = False) -> None:
    ensure_message_impact_schema()
    try:
        with get_cursor() as cursor:
            _recover_stale_message_tasks(cursor, force_all=force_all)
    except Exception as exc:  # pragma: no cover
        logger.warning("Unable to recover stale message tasks: %s", exc)


def has_queued_message_task(task_type: str) -> bool:
    ensure_message_impact_schema()
    try:
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT 1
                FROM analytics.message_task_queue
                WHERE task_type = %s
                  AND status = 'queued'
                  AND available_at <= NOW()
                LIMIT 1
                """,
                (task_type,),
            )
            return cursor.fetchone() is not None
    except Exception as exc:  # pragma: no cover
        logger.warning("Unable to inspect queued message tasks for %s: %s", task_type, exc)
        return False


def mark_message_task_done(task_id: int) -> None:
    try:
        with get_cursor() as cursor:
            cursor.execute(
                """
                UPDATE analytics.message_task_queue
                SET
                    status = 'done',
                    claimed_by = NULL,
                    claimed_at = NULL,
                    last_error = NULL,
                    updated_at = NOW()
                WHERE task_id = %s
                """,
                (task_id,),
            )
    except Exception as exc:  # pragma: no cover
        logger.warning("Unable to mark message task %s done: %s", task_id, exc)


def update_message_task_result(task_id: int, result: dict[str, Any]) -> None:
    try:
        with get_cursor() as cursor:
            cursor.execute(
                """
                UPDATE analytics.message_task_queue
                SET
                    payload = COALESCE(payload, '{}'::jsonb) || %s::jsonb,
                    updated_at = NOW()
                WHERE task_id = %s
                """,
                (json.dumps({"result": result}, default=str), task_id),
            )
    except Exception as exc:  # pragma: no cover
        logger.warning("Unable to update message task %s result: %s", task_id, exc)


def mark_message_task_failed(task_id: int, error: str, attempts: int, retry_limit: int = DEFAULT_TASK_RETRY_LIMIT) -> None:
    status = "failed" if attempts >= retry_limit else "queued"
    retry_seconds = min(600, 30 * max(attempts, 1))
    try:
        with get_cursor() as cursor:
            cursor.execute(
                """
                UPDATE analytics.message_task_queue
                SET
                    status = %s,
                    available_at = CASE
                        WHEN %s = 'queued' THEN NOW() + (%s || ' seconds')::interval
                        ELSE available_at
                    END,
                    last_error = %s,
                    claimed_by = NULL,
                    claimed_at = NULL,
                    updated_at = NOW()
                WHERE task_id = %s
                """,
                (status, status, retry_seconds, error[:4000], task_id),
            )
    except Exception as exc:  # pragma: no cover
        logger.warning("Unable to mark message task %s failed: %s", task_id, exc)
