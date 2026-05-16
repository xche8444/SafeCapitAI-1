from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable, Optional

from application.cache.price_cache import price_cache
from application.cache.price_queue import PriceRefreshQueue
from database.db_pool import get_cursor

logger = logging.getLogger(__name__)


def _upsert_snapshot(cache_key: str, asset_type: str, data: Any) -> None:
    try:
        with get_cursor() as cur:
            cur.execute(
                """
                INSERT INTO cache.price_snapshot (cache_key, asset_type, data, last_updated_at)
                VALUES (%s, %s, %s::jsonb, NOW())
                ON CONFLICT (cache_key) DO UPDATE
                    SET asset_type = EXCLUDED.asset_type,
                        data = EXCLUDED.data,
                        last_updated_at = EXCLUDED.last_updated_at
                """,
                (cache_key, asset_type, json.dumps(data, default=str)),
            )
    except Exception as exc:
        logger.warning("[CacheService] L3 DB write failed for '%s': %s", cache_key, exc)


def _read_snapshot(cache_key: str):
    try:
        with get_cursor() as cur:
            cur.execute(
                """
                SELECT data, last_updated_at
                FROM cache.price_snapshot
                WHERE cache_key = %s
                """,
                (cache_key,),
            )
            return cur.fetchone()
    except Exception as exc:
        logger.warning("[CacheService] L3 DB read failed for '%s': %s", cache_key, exc)
        return None


async def cache_first(
    cache_key: str,
    asset_type: str,
    fetch_fn: Callable[[], Awaitable[Any]],
    refresh_queue: Optional[PriceRefreshQueue] = None,
) -> Any:
    entry = await price_cache.get(cache_key)
    if entry and price_cache.is_fresh(entry):
        return entry.data

    if entry and refresh_queue is not None and not price_cache.is_refreshing(cache_key):
        claimed = await price_cache.claim_refresh(cache_key)
        if claimed:
            await refresh_queue.enqueue(cache_key)
        return entry.data

    row = await asyncio.to_thread(_read_snapshot, cache_key)
    if row:
        data, updated_at = row
        updated_at_ts = updated_at.timestamp() if updated_at is not None else None
        await price_cache.set(cache_key, asset_type, data, updated_at=updated_at_ts)
        entry = await price_cache.get(cache_key)
        if entry and not price_cache.is_fresh(entry) and refresh_queue is not None and not price_cache.is_refreshing(cache_key):
            claimed = await price_cache.claim_refresh(cache_key)
            if claimed:
                await refresh_queue.enqueue(cache_key)
        return data

    data = await fetch_fn()
    await price_cache.set(cache_key, asset_type, data)
    await asyncio.to_thread(_upsert_snapshot, cache_key, asset_type, data)
    return data


async def refresh_and_persist(
    cache_key: str,
    asset_type: str,
    fetch_fn: Callable[[], Awaitable[Any]],
    *,
    log_prefix: str = "CacheRefresh",
) -> None:
    try:
        data = await fetch_fn()
        await price_cache.set(cache_key, asset_type, data)
        await asyncio.to_thread(_upsert_snapshot, cache_key, asset_type, data)
        logger.info("[%s] Refreshed '%s'", log_prefix, cache_key)
    except Exception as exc:
        logger.error("[%s] Error refreshing '%s': %s", log_prefix, cache_key, exc)
    finally:
        await price_cache.release_refresh(cache_key)
