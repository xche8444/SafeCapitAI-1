from __future__ import annotations

import re
from typing import Any, Optional

from database.db_pool import get_cursor

try:
    from psycopg2.extras import RealDictCursor
except Exception:  # pragma: no cover
    RealDictCursor = None  # type: ignore


_PROVIDER_ALIASES = {
    "fmp": "fmp",
    "financialmodelingprep": "fmp",
    "financial modeling prep": "fmp",
}

_CATEGORY_ALIASES = {
    "stock": "stock",
    "stocks": "stock",
    "equity": "stock",
    "equities": "stock",
    "crypto": "crypto",
    "cryptocurrency": "crypto",
    "forex": "forex",
    "fx": "forex",
    "futures": "futures",
    "commodity": "futures",
    "commodities": "futures",
    "market": "market",
    "markets": "market",
    "index": "market",
    "indices": "market",
}

_FMP_COMMODITY_SYMBOLS = {
    "GOLD": "GCUSD",
    "XAUUSD": "GCUSD",
    "GC": "GCUSD",
    "SILVER": "SIUSD",
    "XAGUSD": "SIUSD",
    "SI": "SIUSD",
}

_FMP_MARKET_SYMBOLS = {
    "MARKET": "^GSPC",
    "SP500": "^GSPC",
    "SPX": "^GSPC",
    "NASDAQ": "^IXIC",
    "IXIC": "^IXIC",
    "DOW": "^DJI",
    "DJI": "^DJI",
}


def normalize_provider_name(provider: Optional[str]) -> str:
    raw = str(provider or "").strip().lower()
    return _PROVIDER_ALIASES.get(raw, raw)


def normalize_asset_category(asset_category: Optional[str]) -> str:
    raw = str(asset_category or "stock").strip().lower()
    return _CATEGORY_ALIASES.get(raw, raw)


def normalize_lookup_symbol(symbol: Optional[str], *, asset_category: Optional[str] = None) -> str:
    raw = str(symbol or "").strip().upper()
    raw = raw.replace("CRYPTO:", "").replace("FOREX:", "")
    raw = raw.replace("X:", "").replace("C:", "")
    category = normalize_asset_category(asset_category)
    if category == "stock":
        return re.sub(r"\s+", "", raw)
    return re.sub(r"[^A-Z0-9^.\-]", "", raw)


def default_fmp_provider_symbol(canonical_symbol: str, *, asset_category: str) -> str:
    category = normalize_asset_category(asset_category)
    compact = normalize_lookup_symbol(canonical_symbol, asset_category=category)

    if category == "crypto":
        base_symbol = re.sub(r"(USDT|USDC|BUSD|USD)$", "", compact)
        return f"{base_symbol}USD"
    if category == "forex":
        return compact
    if category == "futures":
        return _FMP_COMMODITY_SYMBOLS.get(compact, compact)
    if category == "market":
        return _FMP_MARKET_SYMBOLS.get(compact, compact)
    return compact


def resolve_provider_symbol(
    canonical_symbol: str,
    *,
    asset_category: str,
    provider: str = "fmp",
) -> Optional[str]:
    normalized_provider = normalize_provider_name(provider)
    normalized_category = normalize_asset_category(asset_category)
    raw_symbol = str(canonical_symbol or "").strip().upper()
    normalized_symbol = normalize_lookup_symbol(canonical_symbol, asset_category=normalized_category)

    try:
        with get_cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT provider_symbol
                FROM reference.asset_provider_symbols
                WHERE provider = %s
                  AND asset_category = %s
                  AND (
                        UPPER(canonical_symbol) = %s
                        OR regexp_replace(UPPER(canonical_symbol), '[^A-Z0-9^.\-]', '', 'g') = %s
                  )
                ORDER BY is_primary DESC, asset_id NULLS LAST, canonical_symbol ASC
                LIMIT 1
                """,
                (normalized_provider, normalized_category, raw_symbol, normalized_symbol),
            )
            row = cursor.fetchone()
    except Exception:
        return None

    if isinstance(row, dict):
        return row.get("provider_symbol")
    if isinstance(row, (list, tuple)) and row:
        return row[0]
    return None


def list_provider_symbols(
    *,
    provider: str = "fmp",
    asset_category: Optional[str] = None,
    primary_only: bool = False,
) -> list[dict[str, Any]]:
    normalized_provider = normalize_provider_name(provider)
    normalized_category = normalize_asset_category(asset_category) if asset_category else None
    where = ["provider = %s"]
    params: list[Any] = [normalized_provider]

    if normalized_category:
        where.append("asset_category = %s")
        params.append(normalized_category)
    if primary_only:
        where.append("is_primary = TRUE")

    with get_cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            f"""
            SELECT
                mapping_id,
                asset_id,
                canonical_symbol,
                asset_category,
                provider,
                provider_symbol,
                provider_type,
                is_primary,
                metadata,
                created_at,
                last_updated_at
            FROM reference.asset_provider_symbols
            WHERE {" AND ".join(where)}
            ORDER BY asset_category ASC, canonical_symbol ASC
            """,
            tuple(params),
        )
        rows = cursor.fetchall() or []
    return [dict(row) for row in rows]
