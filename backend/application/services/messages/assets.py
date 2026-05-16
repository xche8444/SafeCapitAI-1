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

_CRYPTO_NAME_HINTS = {
    "BTC": "Bitcoin",
    "ETH": "Ethereum",
    "SOL": "Solana",
    "XRP": "XRP",
    "DOGE": "Dogecoin",
    "BNB": "BNB",
    "ADA": "Cardano",
    "AVAX": "Avalanche",
    "LINK": "Chainlink",
}

_FOREX_CURRENCY_NAMES = {
    "USD": "U.S. Dollar",
    "CAD": "Canadian Dollar",
    "JPY": "Japanese Yen",
    "EUR": "Euro",
    "GBP": "British Pound",
    "CHF": "Swiss Franc",
    "AUD": "Australian Dollar",
    "NZD": "New Zealand Dollar",
}

_FOREX_CENTRAL_BANK_HINTS = {
    "USD": ("federal reserve", "fed"),
    "CAD": ("bank of canada", "boc"),
    "JPY": ("bank of japan", "boj"),
    "EUR": ("european central bank", "ecb"),
    "GBP": ("bank of england", "boe"),
    "CHF": ("swiss national bank", "snb"),
    "AUD": ("reserve bank of australia", "rba"),
    "NZD": ("reserve bank of new zealand", "rbnz"),
}

_COMMODITY_METADATA = {
    "GOLD": {"display_name": "Gold", "aliases": ("gold", "xauusd", "xau/usd", "spot gold", "bullion", "gold futures")},
    "SILVER": {"display_name": "Silver", "aliases": ("silver", "xagusd", "xag/usd", "spot silver", "silver futures")},
}

_CORPORATE_SUFFIX_PATTERN = re.compile(
    r"(?:,?\s+\b(?:incorporated|inc|corp|corporation|company|co|holdings?|class a|class b|plc|limited|ltd)\b\.?)+$",
    re.IGNORECASE,
)
_TRAILING_COMPANY_DESCRIPTOR_PATTERN = re.compile(
    r"(?:,?\s+\b(?:technologies|technology|systems|group|platforms?|labs?|laboratories|financials?|"
    r"therapeutics|pharmaceuticals|pharma|energy|software|solutions|devices|industries|international)\b\.?)+$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class CanonicalAsset:
    symbol: str
    display_name: str
    asset_type: str
    aliases: tuple[str, ...]
    query_terms: tuple[str, ...]
    general_topic: str
    topic_slug: str
    ambiguous_aliases: tuple[str, ...] = ()
    context_terms: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "display_name": self.display_name,
            "asset_type": self.asset_type,
            "aliases": list(self.aliases),
            "query_terms": list(self.query_terms),
            "general_topic": self.general_topic,
            "topic_slug": self.topic_slug,
            "ambiguous_aliases": list(self.ambiguous_aliases),
            "context_terms": list(self.context_terms),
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


def _phrase_variants(value: Optional[str]) -> tuple[str, ...]:
    raw = _normalize_text(value)
    if not raw:
        return ()

    variants = {raw}
    replacements = [
        raw.replace("&", " and "),
        raw.replace("@", " at "),
        raw.replace("/", " "),
        raw.replace("-", " "),
        raw.replace(".", " "),
        raw.replace(".", ""),
    ]
    for candidate in replacements:
        cleaned = _normalize_text(candidate)
        if cleaned:
            variants.add(cleaned)

    punctuation_normalized = re.sub(r"[()]", " ", raw)
    punctuation_normalized = re.sub(r"[,']", "", punctuation_normalized)
    punctuation_normalized = _normalize_text(punctuation_normalized)
    if punctuation_normalized:
        variants.add(punctuation_normalized)

    compact_spaces = _normalize_text(re.sub(r"[^A-Za-z0-9]+", " ", raw))
    if compact_spaces:
        variants.add(compact_spaces)

    return _unique_terms(variants)


def _strip_corporate_suffixes(value: Optional[str]) -> str:
    cleaned = _normalize_text(value)
    while cleaned:
        updated = _CORPORATE_SUFFIX_PATTERN.sub("", cleaned).strip(" ,.-")
        if updated == cleaned:
            return cleaned
        cleaned = updated
    return cleaned


def _short_company_name(value: Optional[str]) -> str:
    cleaned = _strip_corporate_suffixes(value)
    while cleaned:
        updated = _TRAILING_COMPANY_DESCRIPTOR_PATTERN.sub("", cleaned).strip(" ,.-")
        if updated == cleaned:
            return cleaned
        cleaned = updated
    return cleaned


def _infer_asset_type(symbol: str, asset_type: Optional[str], display_name: Optional[str]) -> str:
    normalized_type = _CATEGORY_ALIASES.get(_normalize_text(asset_type).lower())
    if normalized_type:
        return normalized_type

    normalized_name = _normalize_text(display_name).lower()
    if symbol in {"BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "ADA", "AVAX", "LINK"} or normalized_name in {
        "bitcoin",
        "ethereum",
        "solana",
        "dogecoin",
    }:
        return "crypto"
    if symbol in {"EURUSD", "USDJPY", "GBPUSD", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"}:
        return "forex"
    if symbol in {"GOLD", "XAUUSD", "GC", "SILVER", "XAGUSD"}:
        return "futures"
    if symbol in {"MARKET", "SP500", "SPX", "NASDAQ", "DOW"}:
        return "market"
    return "stock"


def _default_general_topic(asset_type: str) -> str:
    return {
        "crypto": "digital assets",
        "forex": "currencies",
        "futures": "commodities",
        "market": "markets",
    }.get(asset_type, "equities")


def _build_stock_terms(symbol: str, display_name: str) -> dict[str, tuple[str, ...] | str]:
    base_variants = _phrase_variants(display_name)
    stripped_name = _strip_corporate_suffixes(display_name)
    stripped_variants = _phrase_variants(stripped_name)
    short_name = _short_company_name(display_name)
    short_variants = _phrase_variants(short_name)

    aliases: list[str] = [
        symbol,
        f"{symbol} stock",
        f"{symbol} shares",
        f"{symbol} earnings",
    ]
    query_terms: list[str] = [
        symbol,
        f"nasdaq {symbol.lower()}",
        f"nyse {symbol.lower()}",
        f"{symbol.lower()} stock",
        f"{symbol.lower()} shares",
        f"{symbol.lower()} earnings",
        f"{symbol.lower()} guidance",
    ]

    for name_variant in _unique_terms(base_variants, stripped_variants, short_variants):
        aliases.extend([name_variant, f"{name_variant} stock", f"{name_variant} shares"])
        query_terms.extend([name_variant, f"{name_variant} earnings", f"{name_variant} guidance"])

    ambiguous_aliases: list[str] = []
    if short_name and len(short_name.split()) == 1:
        ambiguous_aliases.extend(short_variants)
    elif stripped_name and len(stripped_name.split()) == 1:
        ambiguous_aliases.extend(stripped_variants)

    ambiguous_set = {value.lower() for value in ambiguous_aliases}
    context_terms = [
        symbol.lower(),
        "shares",
        "stock",
        "earnings",
        "guidance",
        "analyst",
        "forecast",
        "revenue",
        "outlook",
    ]
    for name_variant in _unique_terms(base_variants, stripped_variants):
        if name_variant.lower() not in ambiguous_set:
            context_terms.append(name_variant)

    return {
        "aliases": _unique_terms(aliases),
        "query_terms": _unique_terms(query_terms, aliases),
        "ambiguous_aliases": _unique_terms(ambiguous_aliases),
        "context_terms": _unique_terms(context_terms),
        "general_topic": _default_general_topic("stock"),
    }


def _build_crypto_terms(symbol: str, display_name: str) -> dict[str, tuple[str, ...] | str]:
    name_variants = _phrase_variants(display_name or _CRYPTO_NAME_HINTS.get(symbol, symbol))
    aliases = [
        symbol,
        f"{symbol}USD",
        f"{symbol}/USD",
        f"{symbol} USD",
        f"{symbol}-USD",
        f"{symbol}USDT",
        f"{symbol}/USDT",
        f"{symbol} USDT",
        f"{symbol}-USDT",
    ]
    query_terms = list(aliases)
    for name_variant in name_variants:
        aliases.append(name_variant)
        query_terms.extend([name_variant, f"{name_variant} crypto", f"{name_variant} token", f"{name_variant} coin"])

    context_terms = [
        "crypto",
        "cryptocurrency",
        "digital asset",
        "token",
        "coin",
        "blockchain",
    ]
    for name_variant in name_variants:
        if name_variant.lower() != symbol.lower():
            context_terms.append(name_variant)

    return {
        "aliases": _unique_terms(aliases),
        "query_terms": _unique_terms(query_terms, aliases),
        "ambiguous_aliases": (),
        "context_terms": _unique_terms(context_terms),
        "general_topic": _default_general_topic("crypto"),
    }


def _build_forex_terms(symbol: str, display_name: str) -> dict[str, tuple[str, ...] | str]:
    compact = _normalize_symbol(symbol)
    base, quote = compact[:3], compact[3:]
    pair_display = f"{base}/{quote}"
    base_name = _FOREX_CURRENCY_NAMES.get(base, base)
    quote_name = _FOREX_CURRENCY_NAMES.get(quote, quote)
    readable_display = _normalize_text(display_name) or f"{base_name} / {quote_name}"
    base_central_bank = _FOREX_CENTRAL_BANK_HINTS.get(base, ())
    quote_central_bank = _FOREX_CENTRAL_BANK_HINTS.get(quote, ())

    aliases = [
        compact,
        pair_display,
        f"{base} {quote}",
        f"{base_name} {quote_name}",
        f"{base_name} / {quote_name}",
        f"{base_name} versus {quote_name}",
        f"{base_name} vs {quote_name}",
        f"{base} {quote} pair",
    ]
    query_terms = aliases + [
        base.lower(),
        quote.lower(),
        base_name,
        quote_name,
        "forex",
        "fx",
        "currency",
        f"{base_name} forecast",
        f"{pair_display} forecast",
    ]
    query_terms.extend(base_central_bank)
    query_terms.extend(quote_central_bank)
    context_terms = [base_name, quote_name, "forex", "fx", "currency"]
    context_terms.extend(base_central_bank)
    context_terms.extend(quote_central_bank)

    return {
        "aliases": _unique_terms(aliases, _phrase_variants(readable_display)),
        "query_terms": _unique_terms(query_terms, aliases, _phrase_variants(readable_display)),
        "ambiguous_aliases": (),
        "context_terms": _unique_terms(context_terms),
        "general_topic": _default_general_topic("forex"),
    }


def _build_futures_terms(symbol: str, display_name: str) -> dict[str, tuple[str, ...] | str]:
    metadata = _COMMODITY_METADATA.get(symbol, {})
    name_variants = _phrase_variants(display_name or metadata.get("display_name") or symbol)
    commodity_aliases = metadata.get("aliases") or ()
    aliases = [symbol, *commodity_aliases]
    query_terms = [symbol, *commodity_aliases, "futures", "commodity"]
    if symbol in {"GOLD", "SILVER"}:
        query_terms.extend(["precious metals", "metals"])

    return {
        "aliases": _unique_terms(aliases, name_variants),
        "query_terms": _unique_terms(query_terms, aliases, name_variants),
        "ambiguous_aliases": (),
        "context_terms": _unique_terms(name_variants, ["futures", "commodity", "metals"] if symbol in {"GOLD", "SILVER"} else ["futures", "commodity"]),
        "general_topic": _default_general_topic("futures"),
    }


def _build_market_terms(symbol: str, display_name: str) -> dict[str, tuple[str, ...] | str]:
    aliases = [
        symbol,
        "market",
        "markets",
        "wall street",
        "global markets",
        "risk sentiment",
        "s&p 500",
        "sp500",
        "spx",
        "nasdaq",
        "dow jones",
        "dow",
    ]
    query_terms = aliases + ["stocks", "equities", "economy", "indexes", "index futures"]
    context_terms = ["stocks", "equities", "indexes", "wall street", "market breadth"]
    return {
        "aliases": _unique_terms(aliases, _phrase_variants(display_name)),
        "query_terms": _unique_terms(query_terms, aliases, _phrase_variants(display_name)),
        "ambiguous_aliases": (),
        "context_terms": _unique_terms(context_terms),
        "general_topic": _default_general_topic("market"),
    }


def _build_default_asset_terms(symbol: str, display_name: str, asset_type: str) -> dict[str, tuple[str, ...] | str]:
    if asset_type == "stock":
        return _build_stock_terms(symbol, display_name)
    if asset_type == "crypto":
        return _build_crypto_terms(symbol, display_name)
    if asset_type == "forex":
        return _build_forex_terms(symbol, display_name)
    if asset_type == "futures":
        return _build_futures_terms(symbol, display_name)
    return _build_market_terms(symbol, display_name)


def _build_known_asset(
    symbol: str,
    display_name: str,
    asset_type: str,
    aliases: Iterable[str] = (),
    query_terms: Iterable[str] = (),
    general_topic: Optional[str] = None,
    ambiguous_aliases: Iterable[str] = (),
    context_terms: Iterable[str] = (),
) -> CanonicalAsset:
    default_terms = _build_default_asset_terms(symbol, display_name, asset_type)
    return CanonicalAsset(
        symbol=symbol,
        display_name=display_name,
        asset_type=asset_type,
        aliases=_unique_terms(default_terms["aliases"], aliases, [symbol, display_name]),
        query_terms=_unique_terms(default_terms["query_terms"], query_terms, aliases, [display_name, symbol]),
        general_topic=general_topic or str(default_terms["general_topic"]),
        topic_slug=_slugify(symbol),
        ambiguous_aliases=_unique_terms(default_terms["ambiguous_aliases"], ambiguous_aliases),
        context_terms=_unique_terms(default_terms["context_terms"], context_terms),
    )


_KNOWN_ASSETS: dict[str, CanonicalAsset] = {
    "AAPL": _build_known_asset(
        symbol="AAPL",
        display_name="Apple",
        asset_type="stock",
        aliases=("apple inc", "iphone maker"),
        query_terms=("iphone", "ipad", "mac", "ios", "app store"),
        ambiguous_aliases=("apple",),
        context_terms=("aapl", "apple inc", "iphone", "ipad", "mac", "ios", "tim cook", "cupertino"),
    ),
    "TSLA": _build_known_asset(
        symbol="TSLA",
        display_name="Tesla",
        asset_type="stock",
        aliases=("tesla inc", "tesla shares"),
        query_terms=("elon musk", "ev maker", "electric vehicle maker", "model 3", "model y", "gigafactory"),
        ambiguous_aliases=("tesla",),
        context_terms=("tsla", "tesla inc", "elon musk", "model 3", "model y", "ev", "electric vehicle", "autopilot", "gigafactory"),
    ),
    "MSFT": _build_known_asset(
        symbol="MSFT",
        display_name="Microsoft",
        asset_type="stock",
        aliases=("microsoft corp", "microsoft corporation"),
        query_terms=("azure", "windows maker", "software giant", "copilot", "xbox"),
        ambiguous_aliases=("microsoft",),
        context_terms=("msft", "microsoft corporation", "azure", "windows", "office", "copilot", "xbox", "satya nadella"),
    ),
    "NVDA": _build_known_asset(
        symbol="NVDA",
        display_name="NVIDIA",
        asset_type="stock",
        aliases=("nvidia corporation", "nvidia corp"),
        query_terms=("gpu maker", "chip designer", "ai chipmaker", "cuda", "geforce", "h100", "blackwell"),
        ambiguous_aliases=("nvidia",),
        context_terms=("nvda", "nvidia corporation", "gpu", "graphics chip", "ai chip", "cuda", "geforce", "jensen huang", "data center"),
    ),
    "AMZN": _build_known_asset(
        symbol="AMZN",
        display_name="Amazon",
        asset_type="stock",
        aliases=("amazon.com", "amazon com", "amazon.com inc"),
        query_terms=("aws", "prime", "e-commerce giant", "cloud giant"),
        ambiguous_aliases=("amazon",),
        context_terms=("amzn", "amazon.com", "aws", "prime", "e-commerce", "cloud", "andy jassy"),
    ),
    "BTC": _build_known_asset(
        symbol="BTC",
        display_name="Bitcoin",
        asset_type="crypto",
        aliases=("xbt", "btcusd", "btc/usd", "btc-usd", "bitcoin price"),
        query_terms=("digital gold", "spot bitcoin", "bitcoin etf"),
        context_terms=("bitcoin", "btc", "crypto", "etf", "blockchain"),
    ),
    "ETH": _build_known_asset(
        symbol="ETH",
        display_name="Ethereum",
        asset_type="crypto",
        aliases=("ethusd", "eth/usd", "ether"),
        query_terms=("smart contract platform", "ether token", "ethereum network"),
        context_terms=("ethereum", "ether", "eth", "crypto", "staking", "smart contract"),
    ),
    "SOL": _build_known_asset(
        symbol="SOL",
        display_name="Solana",
        asset_type="crypto",
        aliases=("solusd", "sol/usd"),
        query_terms=("solana network", "solana token"),
        context_terms=("solana", "sol", "validator", "blockchain", "crypto"),
    ),
    "XRP": _build_known_asset(
        symbol="XRP",
        display_name="XRP",
        asset_type="crypto",
        aliases=("ripple", "xrpusd", "xrp/usd"),
        query_terms=("ripple token", "ripple labs"),
        context_terms=("xrp", "ripple", "crypto", "token"),
    ),
    "DOGE": _build_known_asset(
        symbol="DOGE",
        display_name="Dogecoin",
        asset_type="crypto",
        aliases=("dogeusd", "doge/usd", "dogecoin token"),
        query_terms=("meme coin", "dogecoin crypto"),
        context_terms=("dogecoin", "doge", "meme coin", "crypto"),
    ),
    "EURUSD": _build_known_asset(
        symbol="EURUSD",
        display_name="EUR/USD",
        asset_type="forex",
        aliases=("euro dollar", "euro versus dollar"),
        query_terms=("euro", "u.s. dollar"),
        context_terms=("euro", "u.s. dollar", "forex", "currency"),
    ),
    "USDJPY": _build_known_asset(
        symbol="USDJPY",
        display_name="USD/JPY",
        asset_type="forex",
        aliases=("dollar yen", "u.s. dollar japanese yen"),
        query_terms=("u.s. dollar", "japanese yen", "yen"),
        context_terms=("u.s. dollar", "japanese yen", "yen", "forex", "currency"),
    ),
    "GBPUSD": _build_known_asset(
        symbol="GBPUSD",
        display_name="GBP/USD",
        asset_type="forex",
        aliases=("pound dollar", "british pound u.s. dollar"),
        query_terms=("british pound", "u.s. dollar", "sterling"),
        context_terms=("british pound", "sterling", "u.s. dollar", "forex", "currency"),
    ),
    "AUDUSD": _build_known_asset(
        symbol="AUDUSD",
        display_name="AUD/USD",
        asset_type="forex",
        aliases=("australian dollar u.s. dollar", "aussie dollar"),
        query_terms=("australian dollar", "u.s. dollar", "aussie"),
        context_terms=("australian dollar", "aussie", "u.s. dollar", "forex", "currency"),
    ),
    "USDCAD": _build_known_asset(
        symbol="USDCAD",
        display_name="USD/CAD",
        asset_type="forex",
        aliases=("u.s. dollar canadian dollar", "dollar cad"),
        query_terms=("u.s. dollar", "canadian dollar", "loonie"),
        context_terms=("u.s. dollar", "canadian dollar", "loonie", "forex", "currency"),
    ),
    "GOLD": _build_known_asset(
        symbol="GOLD",
        display_name="Gold",
        asset_type="futures",
        aliases=("xauusd", "xau/usd", "spot gold", "bullion", "gold futures"),
        query_terms=("precious metals", "gold price"),
        context_terms=("gold", "bullion", "xauusd", "precious metals"),
    ),
    "MARKET": _build_known_asset(
        symbol="MARKET",
        display_name="General Market",
        asset_type="market",
        aliases=("markets", "wall street", "risk sentiment", "global markets", "s&p 500", "sp500", "spx", "nasdaq", "dow jones"),
        query_terms=("stocks", "equities", "indexes", "economy"),
        context_terms=("wall street", "stocks", "equities", "indexes", "market breadth"),
    ),
}

_KNOWN_ALIASES = {
    "AAPL": "AAPL",
    "APPLE": "AAPL",
    "APPLEINC": "AAPL",
    "APPLEINCORPORATED": "AAPL",
    "TSLA": "TSLA",
    "TESLA": "TSLA",
    "TESLAINC": "TSLA",
    "MSFT": "MSFT",
    "MICROSOFT": "MSFT",
    "MICROSOFTCORPORATION": "MSFT",
    "NVDA": "NVDA",
    "NVIDIA": "NVDA",
    "NVIDIACORPORATION": "NVDA",
    "NVIDIACORP": "NVDA",
    "AMZN": "AMZN",
    "AMAZON": "AMZN",
    "AMAZONCOM": "AMZN",
    "AMAZONCOMINC": "AMZN",
    "BTC": "BTC",
    "BITCOIN": "BTC",
    "XBT": "BTC",
    "BTCUSD": "BTC",
    "BTCUSDT": "BTC",
    "XBTCUSD": "BTC",
    "ETH": "ETH",
    "ETHEREUM": "ETH",
    "ETHER": "ETH",
    "ETHUSD": "ETH",
    "ETHUSDT": "ETH",
    "SOL": "SOL",
    "SOLANA": "SOL",
    "SOLUSD": "SOL",
    "SOLUSDT": "SOL",
    "XRP": "XRP",
    "RIPPLE": "XRP",
    "XRPUSD": "XRP",
    "XRPUSDT": "XRP",
    "DOGE": "DOGE",
    "DOGECOIN": "DOGE",
    "DOGEUSD": "DOGE",
    "DOGEUSDT": "DOGE",
    "EUR/USD": "EURUSD",
    "EURUSD": "EURUSD",
    "USD/JPY": "USDJPY",
    "USDJPY": "USDJPY",
    "GBP/USD": "GBPUSD",
    "GBPUSD": "GBPUSD",
    "AUD/USD": "AUDUSD",
    "AUDUSD": "AUDUSD",
    "USD/CAD": "USDCAD",
    "USDCAD": "USDCAD",
    "XAUUSD": "GOLD",
    "XAU/USD": "GOLD",
    "GC": "GOLD",
    "GOLD": "GOLD",
    "BULLION": "GOLD",
    "MARKETS": "MARKET",
    "MARKET": "MARKET",
    "SP500": "MARKET",
    "SPX": "MARKET",
    "NASDAQ": "MARKET",
    "DOW": "MARKET",
    "S&P500": "MARKET",
}


def _merge_custom_display_name(known_asset: CanonicalAsset, display_name: str) -> CanonicalAsset:
    custom_display = _normalize_text(display_name)
    if not custom_display:
        return known_asset

    custom_terms = _build_default_asset_terms(known_asset.symbol, custom_display, known_asset.asset_type)
    return CanonicalAsset(
        symbol=known_asset.symbol,
        display_name=custom_display,
        asset_type=known_asset.asset_type,
        aliases=_unique_terms(known_asset.aliases, custom_terms["aliases"], [custom_display]),
        query_terms=_unique_terms(known_asset.query_terms, custom_terms["query_terms"], [custom_display]),
        general_topic=known_asset.general_topic,
        topic_slug=known_asset.topic_slug,
        ambiguous_aliases=_unique_terms(known_asset.ambiguous_aliases, custom_terms["ambiguous_aliases"]),
        context_terms=_unique_terms(known_asset.context_terms, custom_terms["context_terms"]),
    )


def is_curated_asset_query(
    asset: Optional[str],
    display_name: Optional[str] = None,
) -> bool:
    raw_asset = _normalize_text(asset)
    normalized_symbol = _normalize_symbol(raw_asset)
    if raw_asset and (
        _KNOWN_ALIASES.get(raw_asset.upper())
        or _KNOWN_ALIASES.get(normalized_symbol)
        or normalized_symbol in _KNOWN_ASSETS
    ):
        return True

    raw_display = _normalize_text(display_name)
    normalized_display = _normalize_symbol(raw_display)
    if raw_display and (
        _KNOWN_ALIASES.get(raw_display.upper())
        or _KNOWN_ALIASES.get(normalized_display)
        or normalized_display in _KNOWN_ASSETS
    ):
        return True

    return False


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
            return _merge_custom_display_name(known_asset, display_name)
        return known_asset

    inferred_type = _infer_asset_type(normalized_symbol, asset_type, display_name)
    normalized_name = _normalize_text(display_name)

    if inferred_type == "forex" and len(normalized_symbol) == 6:
        base, quote = normalized_symbol[:3], normalized_symbol[3:]
        display = normalized_name or f"{base}/{quote}"
        terms = _build_default_asset_terms(normalized_symbol, display, "forex")
        return CanonicalAsset(
            symbol=normalized_symbol,
            display_name=display,
            asset_type="forex",
            aliases=terms["aliases"],
            query_terms=terms["query_terms"],
            general_topic=str(terms["general_topic"]),
            topic_slug=_slugify(normalized_symbol),
            ambiguous_aliases=terms["ambiguous_aliases"],
            context_terms=terms["context_terms"],
        )

    if inferred_type == "crypto" and normalized_symbol.endswith(("USD", "USDT", "USDC")) and len(normalized_symbol) > 4:
        base_symbol = re.sub(r"(USDT|USDC|USD)$", "", normalized_symbol)
        display = normalized_name or _CRYPTO_NAME_HINTS.get(base_symbol, base_symbol)
        terms = _build_default_asset_terms(base_symbol, display, "crypto")
        return CanonicalAsset(
            symbol=base_symbol,
            display_name=display,
            asset_type="crypto",
            aliases=terms["aliases"],
            query_terms=terms["query_terms"],
            general_topic=str(terms["general_topic"]),
            topic_slug=_slugify(base_symbol),
            ambiguous_aliases=terms["ambiguous_aliases"],
            context_terms=terms["context_terms"],
        )

    symbol = normalized_symbol or "MARKET"
    display = normalized_name or raw_asset or symbol or "General Market"
    terms = _build_default_asset_terms(symbol, display, inferred_type)

    return CanonicalAsset(
        symbol=symbol,
        display_name=display,
        asset_type=inferred_type,
        aliases=terms["aliases"],
        query_terms=terms["query_terms"],
        general_topic=str(terms["general_topic"]),
        topic_slug=_slugify(symbol or display or "market"),
        ambiguous_aliases=terms["ambiguous_aliases"],
        context_terms=terms["context_terms"],
    )
