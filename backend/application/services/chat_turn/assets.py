"""Asset resolution: text -> {asset | disambiguation choices | macro | clarify}.

Resolution order:
  1. context.selected_choice (user tapped a disambiguation card) — wins.
  2. Preset map (chat_logic.ALL_ASSETS — zero-cost exact/alias matching).
  3. Injected search_assets callable (the /api/assets/search resolver).
  4. Conversation carry-over (last assistant turn's asset) for follow-ups.
  5. Macro keywords with no asset -> macro intent; otherwise clarify.
"""

import re
from typing import Any, Awaitable, Callable, Dict, List, Optional

# chat_logic only imports stdlib — safe, keeps this package import-light.
from application.clients.chat_logic import ALL_ASSETS

_MARKET_NORMALIZE = {"stocks": "stock", "stock": "stock", "crypto": "crypto", "forex": "forex", "futures": "futures"}

# Well-known names that the tiny preset list may miss but are unambiguous.
_COMMON_ALIASES = {
    "bitcoin": {"symbol": "BTC", "market": "crypto", "name": "Bitcoin"},
    "btc": {"symbol": "BTC", "market": "crypto", "name": "Bitcoin"},
    "ethereum": {"symbol": "ETH", "market": "crypto", "name": "Ethereum"},
    "eth": {"symbol": "ETH", "market": "crypto", "name": "Ethereum"},
    "gold": {"symbol": "XAU/USD", "market": "futures", "name": "Gold"},
    "xau": {"symbol": "XAU/USD", "market": "futures", "name": "Gold"},
    "apple": {"symbol": "AAPL", "market": "stock", "name": "Apple Inc"},
    "tesla": {"symbol": "TSLA", "market": "stock", "name": "Tesla Inc"},
    "nvidia": {"symbol": "NVDA", "market": "stock", "name": "NVIDIA Corp"},
    "google": {"symbol": "GOOGL", "market": "stock", "name": "Alphabet Inc"},
    "amazon": {"symbol": "AMZN", "market": "stock", "name": "Amazon.com Inc"},
    "microsoft": {"symbol": "MSFT", "market": "stock", "name": "Microsoft Corp"},
    "s&p": {"symbol": "SPY", "market": "stock", "name": "S&P 500 (SPY)"},
    "sp500": {"symbol": "SPY", "market": "stock", "name": "S&P 500 (SPY)"},
    "spy": {"symbol": "SPY", "market": "stock", "name": "S&P 500 (SPY)"},
}

_MACRO_WORDS = (
    "market", "economy", "economic", "inflation", "rates", "interest rate",
    "fed", "central bank", "macro", "stocks today", "crypto market",
    "宏观", "大盘", "经济", "央行",
)

# Ticker-looking tokens: BTC, AAPL, EUR/USD, EURUSD
_TICKER_RE = re.compile(r"\b([A-Z]{2,6})(?:/([A-Z]{3}))?\b")
_PAIR_RE = re.compile(r"\b([A-Z]{3})[/\-]?([A-Z]{3})\b")

_STOPWORD_TICKERS = {
    "THE", "AND", "FOR", "WHAT", "WHY", "HOW", "NOW", "TODAY", "NEWS",
    "BUY", "SELL", "CAN", "ALL", "ANY", "ETF", "USD", "GET", "LOW", "HIGH",
    "RSI", "ARE", "YOU", "HAS", "WAS", "DID", "ITS", "NOT", "TOP",
}

# Greetings / common words that must never be treated as a bare ticker.
_BARE_TOKEN_STOPWORDS = _STOPWORD_TICKERS | {
    "HI", "HEY", "HELLO", "YO", "SUP", "OK", "OKAY", "YES", "NO", "NOPE",
    "YEP", "THX", "THANKS", "PLS", "PLEASE", "HELP", "WHO", "WHEN", "WHERE",
    "HMM", "LOL", "BYE", "WOW", "NICE", "COOL", "TEST", "INFO", "SHOW",
    "TELL", "GIVE", "SEE", "GOOD", "BAD", "HEYA", "HIYA",
    "WHATS", "WASSUP", "MARKET", "STOCK", "CRYPTO", "PRICE",
}


def _normalize_market(market: Optional[str]) -> str:
    return _MARKET_NORMALIZE.get((market or "").strip().lower(), "stock")


def _preset_lookup(lowered: str) -> Optional[Dict[str, str]]:
    for alias, ref in _COMMON_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", lowered):
            return dict(ref)
    for a in ALL_ASSETS:
        key = (a.get("key") or "").lower()
        if key and len(key) >= 3 and re.search(rf"\b{re.escape(key)}\b", lowered):
            return {
                "symbol": a.get("ticker") or "",
                "market": _normalize_market(a.get("market")),
                "name": a.get("label") or a.get("key") or "",
            }
    return None


_CURRENCY_CODES = {
    "USD", "EUR", "GBP", "JPY", "CNY", "AUD", "CAD", "CHF", "NZD", "HKD",
    "SGD", "KRW", "INR", "TRY", "MXN", "BRL", "ZAR", "SEK", "NOK", "DKK",
    "PLN", "THB", "BTC", "ETH", "XAU", "XAG",
}


def extract_ticker_candidates(message: str) -> List[str]:
    """Uppercase ticker-looking tokens from the raw (non-lowered) message."""
    candidates: List[str] = []
    for match in _PAIR_RE.finditer(message):
        has_separator = "/" in match.group(0) or "-" in match.group(0)
        # Separator-less 6-letter tokens (e.g. "MARKET") are only pairs when
        # both halves are real currency codes ("EURUSD").
        if not has_separator and not (
            match.group(1) in _CURRENCY_CODES and match.group(2) in _CURRENCY_CODES
        ):
            continue
        pair = f"{match.group(1)}/{match.group(2)}"
        if pair not in candidates:
            candidates.append(pair)
    for match in _TICKER_RE.finditer(message):
        token = match.group(1)
        if token in _STOPWORD_TICKERS or len(token) < 2:
            continue
        if match.group(2):  # already captured as a pair
            continue
        if token not in candidates:
            candidates.append(token)
    return candidates[:4]


def has_macro_focus(message: str) -> bool:
    lowered = (message or "").lower()
    return any(w in lowered for w in _MACRO_WORDS)


_COMPARISON_CUES = (
    "compare", "comparison", "versus", " vs ", " vs.", "vs ", "compared to",
    "better than", "worse than", "riskier than", "stronger than",
    "对比", "比较", "哪个更", "和.*比",
)


def has_comparison_cue(message: str) -> bool:
    lowered = f" {(message or '').lower()} "
    return any(cue in lowered for cue in _COMPARISON_CUES)


def carry_over_asset(history: List[Dict[str, Any]]) -> Optional[Dict[str, str]]:
    for item in reversed(history):
        asset = item.get("asset")
        if asset and asset.get("symbol"):
            return {
                "symbol": asset["symbol"],
                "market": _normalize_market(asset.get("market")),
                "name": asset.get("name") or asset["symbol"],
            }
    return None


_FOLLOW_UP_HINTS_EN = ("it", "this", "that", "they", "them", "its")
_FOLLOW_UP_HINTS_ZH = ("它", "他", "这个", "那个", "再", "还")


def looks_like_follow_up(message: str) -> bool:
    lowered = (message or "").lower().strip()
    if len(lowered.split()) > 6:
        return False
    # Word-boundary match for English pronouns ("it" must not match "with").
    words = set(re.findall(r"[a-z]+", lowered))
    if words & set(_FOLLOW_UP_HINTS_EN):
        return True
    return any(h in lowered for h in _FOLLOW_UP_HINTS_ZH)


async def resolve(
    message: str,
    context: Dict[str, Any],
    history: List[Dict[str, Any]],
    search_assets: Callable[[str, Optional[str], int], Awaitable[Dict[str, Any]]],
) -> Dict[str, Any]:
    """Returns one of:
    {"kind": "asset", "asset": {...}}
    {"kind": "disambiguation", "choices": [{...}, ...]}
    {"kind": "macro"}
    {"kind": "clarify"}
    """
    selected = (context or {}).get("selected_choice")
    if selected and selected.get("symbol"):
        return {
            "kind": "asset",
            "asset": {
                "symbol": selected["symbol"],
                "market": _normalize_market(selected.get("market")),
                "name": selected.get("name") or selected["symbol"],
            },
        }

    lowered = (message or "").lower()

    preset = _preset_lookup(lowered)
    if preset and preset.get("symbol"):
        return {"kind": "asset", "asset": preset}

    tickers = extract_ticker_candidates(message or "")
    if not tickers:
        # A bare single token like "nvda" / "tsla" — case-insensitive ticker.
        # But never treat a greeting / common word ("hi", "ok", "help") as one.
        stripped = (message or "").strip()
        if re.fullmatch(r"[A-Za-z]{2,6}", stripped) and stripped.upper() not in _BARE_TOKEN_STOPWORDS:
            tickers = [stripped.upper()]
    search_failed = False
    if tickers:
        # Probe the asset registry for the first ticker-looking token.
        try:
            result = await search_assets(tickers[0], None, 6)
        except Exception:
            result = {}
            search_failed = True
        rows = (result or {}).get("results") or (result or {}).get("assets") or []
        normalized: List[Dict[str, str]] = []
        seen = set()
        for row in rows:
            symbol = (row.get("symbol") or row.get("ticker") or "").strip()
            market = _normalize_market(row.get("category") or row.get("market"))
            if not symbol:
                continue
            dedupe_key = (symbol.upper(), market)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            normalized.append(
                {
                    "symbol": symbol.upper(),
                    "market": market,
                    "name": row.get("name") or row.get("label") or symbol,
                }
            )
        if len(normalized) == 1:
            return {"kind": "asset", "asset": normalized[0]}
        if len(normalized) > 1:
            distinct_markets = {c["market"] for c in normalized}
            if len(distinct_markets) > 1:
                return {"kind": "disambiguation", "choices": normalized[:4]}
            return {"kind": "asset", "asset": normalized[0]}
        if search_failed:
            # Registry unreachable — trust the ticker-looking token as a stock.
            return {
                "kind": "asset",
                "asset": {"symbol": tickers[0].upper(), "market": "forex" if "/" in tickers[0] else "stock", "name": tickers[0].upper()},
            }

    # Follow-up referencing the previous asset ("why did it drop?")
    active = (context or {}).get("active_asset")
    if active and active.get("symbol") and looks_like_follow_up(message):
        return {
            "kind": "asset",
            "asset": {
                "symbol": active["symbol"],
                "market": _normalize_market(active.get("market")),
                "name": active.get("name") or active["symbol"],
            },
        }
    carried = carry_over_asset(history)
    if carried and looks_like_follow_up(message):
        return {"kind": "asset", "asset": carried}

    if has_macro_focus(message):
        return {"kind": "macro"}

    # No asset, no follow-up cue, no macro intent → ask, don't guess.
    # (Deliberately NOT inheriting the previous asset for arbitrary short
    # messages like "can u chat with me" — that produced wrong snapshots.)
    return {"kind": "clarify"}
