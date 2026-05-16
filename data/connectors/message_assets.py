from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Optional


_CATEGORY_ALIASES = {
    "crypto": "crypto",
    "cryptocurrency": "crypto",
    "stock": "stock",
    "stocks": "stock",
    "equity": "stock",
    "equities": "stock",
    "forex": "forex",
    "fx": "forex",
    "currency": "forex",
    "currencies": "forex",
    "futures": "futures",
    "commodity": "futures",
    "commodities": "futures",
    "market": "market",
    "markets": "market",
}


@dataclass(frozen=True)
class CanonicalAsset:
    symbol: str
    display_name: str
    asset_type: str
    aliases: tuple[str, ...]
    query_terms: tuple[str, ...]
    general_topic: str
    topic_slug: str

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "display_name": self.display_name,
            "asset_type": self.asset_type,
            "aliases": list(self.aliases),
            "query_terms": list(self.query_terms),
            "general_topic": self.general_topic,
            "topic_slug": self.topic_slug,
        }


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _normalize_text(value: Optional[str]) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def _normalize_symbol(value: str) -> str:
    normalized = _normalize_text(value).upper()
    normalized = normalized.replace("CRYPTO:", "").replace("FOREX:", "")
    normalized = normalized.replace("X:", "").replace("C:", "")
    normalized = normalized.replace("/", "").replace("-", "").replace(" ", "")
    return normalized


def _unique_terms(*groups: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for group in groups:
        for raw_term in group:
            term = _normalize_text(raw_term).lower()
            if not term or term in seen:
                continue
            seen.add(term)
            ordered.append(term)
    return tuple(ordered)


def _infer_asset_type(symbol: str, asset_type: Optional[str], display_name: Optional[str]) -> str:
    normalized_type = _CATEGORY_ALIASES.get(_normalize_text(asset_type).lower())
    if normalized_type:
        return normalized_type

    normalized_name = _normalize_text(display_name).lower()
    if symbol in {"BTC", "ETH", "SOL", "XRP", "DOGE"} or normalized_name in {"bitcoin", "ethereum"}:
        return "crypto"
    if symbol in {"EURUSD", "USDJPY", "GBPUSD", "AUDUSD"}:
        return "forex"
    if symbol in {"GOLD", "XAUUSD", "GC", "SILVER", "XAGUSD"}:
        return "futures"
    if symbol in {"MARKET", "SP500", "SPX", "NASDAQ", "DOW"}:
        return "market"
    return "stock"


def _build_known_asset(
    symbol: str,
    display_name: str,
    asset_type: str,
    aliases: Iterable[str],
    query_terms: Iterable[str],
    general_topic: str,
) -> CanonicalAsset:
    return CanonicalAsset(
        symbol=symbol,
        display_name=display_name,
        asset_type=asset_type,
        aliases=_unique_terms(aliases, [symbol, display_name]),
        query_terms=_unique_terms(query_terms, aliases, [display_name, symbol]),
        general_topic=general_topic,
        topic_slug=_slugify(symbol),
    )


_KNOWN_ASSETS: dict[str, CanonicalAsset] = {
    "AAPL": _build_known_asset(
        symbol="AAPL",
        display_name="Apple",
        asset_type="stock",
        aliases=("apple", "apple inc", "apple stock", "nasdaq aapl"),
        query_terms=("aapl", "apple", "apple inc", "iphone maker"),
        general_topic="equities",
    ),
    "BTC": _build_known_asset(
        symbol="BTC",
        display_name="Bitcoin",
        asset_type="crypto",
        aliases=("bitcoin", "btc", "xbt", "btcusd", "digital gold"),
        query_terms=("bitcoin", "btc", "xbt", "btcusd", "crypto"),
        general_topic="digital assets",
    ),
    "EURUSD": _build_known_asset(
        symbol="EURUSD",
        display_name="EUR/USD",
        asset_type="forex",
        aliases=("eur/usd", "eur usd", "euro dollar", "euro versus dollar"),
        query_terms=("eurusd", "eur/usd", "euro", "us dollar"),
        general_topic="currencies",
    ),
    "GOLD": _build_known_asset(
        symbol="GOLD",
        display_name="Gold",
        asset_type="futures",
        aliases=("gold", "xauusd", "spot gold", "bullion", "gold futures"),
        query_terms=("gold", "xauusd", "bullion", "precious metals"),
        general_topic="commodities",
    ),
    "MARKET": _build_known_asset(
        symbol="MARKET",
        display_name="General Market",
        asset_type="market",
        aliases=("market", "markets", "wall street", "risk sentiment", "global markets"),
        query_terms=("markets", "wall street", "stocks", "economy", "risk sentiment"),
        general_topic="markets",
    ),
}

_KNOWN_ALIASES = {
    "APPLE": "AAPL",
    "APPLEINC": "AAPL",
    "BITCOIN": "BTC",
    "XBT": "BTC",
    "BTCUSD": "BTC",
    "XBTCUSD": "BTC",
    "EUR/USD": "EURUSD",
    "EURUSD": "EURUSD",
    "XAUUSD": "GOLD",
    "GC": "GOLD",
    "BULLION": "GOLD",
    "MARKETS": "MARKET",
    "MARKET": "MARKET",
}


def normalize_asset_query(
    asset: Optional[str],
    asset_type: Optional[str] = None,
    display_name: Optional[str] = None,
) -> CanonicalAsset:
    raw_asset = _normalize_text(asset or display_name or "MARKET")
    normalized_symbol = _normalize_symbol(raw_asset or "MARKET")
    known_key = _KNOWN_ALIASES.get(raw_asset.upper()) or _KNOWN_ALIASES.get(normalized_symbol) or normalized_symbol
    if known_key in _KNOWN_ASSETS:
        known_asset = _KNOWN_ASSETS[known_key]
        if display_name and display_name.strip() and display_name.strip().lower() != known_asset.display_name.lower():
            extra_aliases = _unique_terms(known_asset.aliases, [display_name])
            extra_query_terms = _unique_terms(known_asset.query_terms, [display_name])
            return CanonicalAsset(
                symbol=known_asset.symbol,
                display_name=display_name.strip(),
                asset_type=known_asset.asset_type,
                aliases=extra_aliases,
                query_terms=extra_query_terms,
                general_topic=known_asset.general_topic,
                topic_slug=known_asset.topic_slug,
            )
        return known_asset

    inferred_type = _infer_asset_type(normalized_symbol, asset_type, display_name)
    normalized_name = _normalize_text(display_name)

    if inferred_type == "forex" and len(normalized_symbol) == 6:
        base, quote = normalized_symbol[:3], normalized_symbol[3:]
        display = normalized_name or f"{base}/{quote}"
        aliases = [normalized_symbol, f"{base}/{quote}", f"{base} {quote}", f"{base.lower()} {quote.lower()}"]
        query_terms = aliases + [base.lower(), quote.lower(), "forex", "currency"]
        return CanonicalAsset(
            symbol=normalized_symbol,
            display_name=display,
            asset_type="forex",
            aliases=_unique_terms(aliases, [display]),
            query_terms=_unique_terms(query_terms, [display]),
            general_topic="currencies",
            topic_slug=_slugify(normalized_symbol),
        )

    if inferred_type == "crypto" and normalized_symbol.endswith("USD") and len(normalized_symbol) > 3:
        base_symbol = normalized_symbol[:-3]
        display = normalized_name or base_symbol
        aliases = [normalized_symbol, base_symbol, f"{base_symbol}/USD", f"{base_symbol} USD"]
        query_terms = aliases + [display, "crypto", "digital asset"]
        return CanonicalAsset(
            symbol=base_symbol,
            display_name=display,
            asset_type="crypto",
            aliases=_unique_terms(aliases, [display]),
            query_terms=_unique_terms(query_terms, [display]),
            general_topic="digital assets",
            topic_slug=_slugify(base_symbol),
        )

    display = normalized_name or raw_asset or normalized_symbol or "General Market"
    aliases = [normalized_symbol, raw_asset, display]
    query_terms = list(aliases)
    general_topic = {
        "crypto": "digital assets",
        "forex": "currencies",
        "futures": "commodities",
        "market": "markets",
    }.get(inferred_type, "equities")

    if inferred_type == "market":
        aliases.extend(["market", "markets", "wall street", "global markets"])
        query_terms.extend(["market", "markets", "economy", "stocks"])

    return CanonicalAsset(
        symbol=normalized_symbol or "MARKET",
        display_name=display,
        asset_type=inferred_type,
        aliases=_unique_terms(aliases),
        query_terms=_unique_terms(query_terms),
        general_topic=general_topic,
        topic_slug=_slugify(normalized_symbol or display or "market"),
    )
