from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
import os
import re
from typing import Optional
from urllib.parse import parse_qs, quote_plus, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

try:
    import feedparser
except Exception:  # pragma: no cover
    feedparser = None

try:
    import trafilatura
except Exception:  # pragma: no cover
    trafilatura = None

try:  # Best-effort only. The runtime may not have Fundus installed yet.
    import fundus  # type: ignore
except Exception:  # pragma: no cover
    fundus = None

from application.services.messages.assets import CanonicalAsset
from application.services.news import MarketAuxClient, parse_marketaux_datetime


logger = logging.getLogger(__name__)
marketaux_client = MarketAuxClient()

_DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
_GOOGLE_NEWS_HOSTS = {"news.google.com", "google.com"}
_GOOGLE_NEWS_HOMEPAGE = "https://news.google.com/"


@dataclass(frozen=True)
class PublisherConfig:
    name: str
    homepage: str
    asset_types: tuple[str, ...]
    feed_urls: tuple[str, ...] = ()


@dataclass
class DiscoveredArticle:
    source_name: str
    source_homepage: str
    title: str
    url: str
    summary: str = ""
    published_at: Optional[datetime] = None
    body: str = ""
    discovered_via: str = "rss"
    raw_payload: dict = field(default_factory=dict)

    @property
    def canonical_url(self) -> str:
        parsed = urlparse(self.url)
        return parsed._replace(query="", fragment="").geturl().rstrip("/")


@dataclass
class ProviderRunResult:
    name: str
    status: str
    items: list[DiscoveredArticle] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    used_fallback: bool = False
    discovered_via: str = "rss"
    deduped_count: int = 0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "article_count": len(self.items),
            "errors": list(self.errors),
            "used_fallback": self.used_fallback,
            "discovered_via": self.discovered_via,
            "deduped_count": self.deduped_count,
        }


PUBLISHER_WHITELIST: tuple[PublisherConfig, ...] = (
    PublisherConfig(
        name="Reuters Markets",
        homepage="https://www.reuters.com/markets/",
        asset_types=("stock", "forex", "futures", "market"),
        feed_urls=("https://feeds.reuters.com/reuters/businessNews",),
    ),
    PublisherConfig(
        name="MarketWatch",
        homepage="https://www.marketwatch.com/latest-news",
        asset_types=("stock", "forex", "futures", "market"),
        feed_urls=("http://feeds.marketwatch.com/marketwatch/topstories/",),
    ),
    PublisherConfig(
        name="Yahoo Finance",
        homepage="https://finance.yahoo.com/news/",
        asset_types=("stock", "market"),
        feed_urls=("https://finance.yahoo.com/rss/topstories",),
    ),
    PublisherConfig(
        name="CNBC Finance",
        homepage="https://www.cnbc.com/finance/",
        asset_types=("stock", "market"),
        feed_urls=("https://www.cnbc.com/id/10000664/device/rss/rss.html",),
    ),
    PublisherConfig(
        name="Nasdaq Markets",
        homepage="https://www.nasdaq.com/market-activity",
        asset_types=("stock", "market"),
        feed_urls=("https://www.nasdaq.com/feed/rssoutbound?category=Markets",),
    ),
    PublisherConfig(
        name="Federal Reserve Press Releases",
        homepage="https://www.federalreserve.gov/newsevents/pressreleases.htm",
        asset_types=("stock", "forex", "futures", "market"),
        feed_urls=("https://www.federalreserve.gov/feeds/press_all.xml",),
    ),
    PublisherConfig(
        name="Federal Reserve Monetary Policy",
        homepage="https://www.federalreserve.gov/newsevents/pressreleases/monetary2026.htm",
        asset_types=("forex", "futures", "market"),
        feed_urls=("https://www.federalreserve.gov/feeds/press_monetary.xml",),
    ),
    PublisherConfig(
        name="FXStreet",
        homepage="https://www.fxstreet.com/news",
        asset_types=("forex", "futures", "market"),
        feed_urls=("https://www.fxstreet.com/rss/news",),
    ),
    PublisherConfig(
        name="CoinDesk",
        homepage="https://www.coindesk.com/",
        asset_types=("crypto",),
        feed_urls=("https://www.coindesk.com/arc/outboundfeeds/rss/",),
    ),
    PublisherConfig(
        name="Cointelegraph",
        homepage="https://cointelegraph.com/",
        asset_types=("crypto",),
        feed_urls=("https://cointelegraph.com/rss",),
    ),
    PublisherConfig(
        name="CryptoSlate",
        homepage="https://cryptoslate.com/",
        asset_types=("crypto",),
        feed_urls=("https://cryptoslate.com/feed/",),
    ),
    PublisherConfig(
        name="Decrypt",
        homepage="https://decrypt.co/",
        asset_types=("crypto",),
        feed_urls=("https://decrypt.co/feed",),
    ),
    PublisherConfig(
        name="The Block",
        homepage="https://www.theblock.co/",
        asset_types=("crypto",),
        feed_urls=("https://www.theblock.co/rss.xml",),
    ),
    PublisherConfig(
        name="Kitco News",
        homepage="https://www.kitco.com/news",
        asset_types=("futures", "market"),
    ),
)


def _ensure_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse_entry_datetime(entry: object) -> Optional[datetime]:
    for field_name in ("published_parsed", "updated_parsed"):
        parsed_value = getattr(entry, field_name, None)
        if parsed_value:
            try:
                return datetime(*parsed_value[:6], tzinfo=timezone.utc)
            except Exception:
                continue
    for field_name in ("published", "updated"):
        value = getattr(entry, field_name, None)
        if isinstance(value, str):
            for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ"):
                try:
                    return _ensure_utc(datetime.strptime(value, fmt))
                except ValueError:
                    continue
    return None


def _contains_term(text: str, term: str) -> bool:
    normalized_text = f" {text.lower()} "
    normalized_term = term.lower().strip()
    if not normalized_term:
        return False
    if len(normalized_term) <= 4 and normalized_term.isalnum():
        return f" {normalized_term} " in normalized_text
    return normalized_term in normalized_text


def _initial_relevance(asset: CanonicalAsset, title: str, summary: str) -> float:
    text_title = (title or "").lower()
    text_summary = (summary or "").lower()
    combined_text = f"{text_title} {text_summary}".strip()
    score = 0.0

    for term in asset.aliases:
        if _contains_term(text_title, term):
            score += 0.55
        if _contains_term(text_summary, term):
            score += 0.25

    for term in asset.query_terms:
        if term in asset.aliases:
            continue
        if _contains_term(text_title, term):
            score += 0.28
        if _contains_term(text_summary, term):
            score += 0.12

    if asset.general_topic and _contains_term(combined_text, asset.general_topic):
        score += 0.08

    if asset.context_terms:
        context_hits = sum(1 for term in asset.context_terms if _contains_term(combined_text, term))
        score += min(0.14, context_hits * 0.03)

    return min(score, 1.0)


def _is_google_news_url(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return host in _GOOGLE_NEWS_HOSTS or host.endswith(".google.com")


def _extract_redirect_target(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    for key in ("url", "u", "q"):
        for value in query.get(key, []):
            candidate = unquote(str(value or "")).strip()
            if candidate.startswith("http"):
                return candidate
    return ""


def _resolve_google_news_link(url: str, timeout: int = 10) -> str:
    if not _is_google_news_url(url):
        return url

    redirect_target = _extract_redirect_target(url)
    if redirect_target and not _is_google_news_url(redirect_target):
        return redirect_target

    try:
        response = requests.get(
            url,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": _DEFAULT_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        )
        response.raise_for_status()
        if response.url and not _is_google_news_url(response.url):
            return response.url
    except Exception as exc:  # pragma: no cover
        logger.debug("Google News link resolution failed for %s: %s", url, exc)
    return url


def _parse_feed(feed_url: str, timeout: int = 8):
    if feedparser is None:  # pragma: no cover
        raise RuntimeError("feedparser is unavailable")

    response = requests.get(
        feed_url,
        timeout=timeout,
        headers={"User-Agent": _DEFAULT_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    )
    response.raise_for_status()
    return feedparser.parse(response.content)


def _build_google_news_queries(asset: CanonicalAsset) -> list[str]:
    display_name = (asset.display_name or asset.symbol).strip()
    symbol = (asset.symbol or display_name).strip()
    queries: list[str] = []

    if asset.asset_type == "stock":
        queries.append(f'("{symbol}" OR "{display_name}") (stock OR shares OR earnings OR analyst OR guidance)')
        if display_name.lower() != symbol.lower():
            queries.append(f'"{display_name}" stock')
    elif asset.asset_type == "crypto":
        queries.append(f'("{symbol}" OR "{display_name}") (crypto OR token OR blockchain OR ETF OR price)')
        if display_name.lower() != symbol.lower():
            queries.append(f'"{display_name}" crypto')
    elif asset.asset_type == "forex":
        queries.append(f'("{display_name}" OR "{symbol}") (forex OR fx OR currency OR central bank)')
        base_focus_terms = list(asset.context_terms or [])[:4]
        if base_focus_terms:
            focus_clause = " OR ".join(f'"{term}"' for term in base_focus_terms)
            queries.append(f'({focus_clause}) (forex OR fx OR currency OR central bank OR forecast)')
    elif asset.asset_type == "futures":
        queries.append(f'("{display_name}" OR "{symbol}") (commodity OR futures OR metals OR price)')

    seen: set[str] = set()
    ordered: list[str] = []
    for query in queries:
        normalized = query.lower()
        if normalized in seen:
            continue
        seen.add(normalized)
        ordered.append(query)
    return ordered


def _fetch_targeted_google_news(
    asset: CanonicalAsset,
    *,
    max_items: int,
    cutoff: datetime,
) -> ProviderRunResult:
    provider = ProviderRunResult(
        name="Google News Search",
        status="failed",
        discovered_via="rss_search",
    )
    if feedparser is None:  # pragma: no cover
        provider.errors.append("feedparser is unavailable")
        return provider

    items: list[DiscoveredArticle] = []
    seen_urls: set[str] = set()
    for query in _build_google_news_queries(asset):
        feed_url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-US&gl=US&ceid=US:en"
        try:
            parsed = _parse_feed(feed_url)
        except Exception as exc:
            provider.errors.append(f"{feed_url}: {exc}")
            continue

        for entry in getattr(parsed, "entries", []):
            title = getattr(entry, "title", "") or ""
            summary = getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
            raw_url = getattr(entry, "link", "") or ""
            url = _resolve_google_news_link(raw_url) if raw_url else raw_url
            published_at = _parse_entry_datetime(entry)
            if published_at and published_at < cutoff:
                continue
            relevance = _initial_relevance(asset, title, summary)
            if relevance <= 0 and asset.asset_type != "market":
                continue
            canonical_url = url.rstrip("/")
            if canonical_url in seen_urls:
                continue
            seen_urls.add(canonical_url)
            items.append(
                DiscoveredArticle(
                    source_name=provider.name,
                    source_homepage=_GOOGLE_NEWS_HOMEPAGE,
                    title=title,
                    url=url,
                    summary=summary,
                    published_at=published_at,
                    discovered_via="rss_search",
                    raw_payload={
                        "feed_url": feed_url,
                        "initial_relevance": relevance,
                    },
                )
            )
            if len(items) >= max_items * 2:
                break
        if len(items) >= max_items * 2:
            break

    provider.items = sorted(
        items,
        key=lambda item: (_initial_relevance(asset, item.title, item.summary), item.published_at or cutoff),
        reverse=True,
    )[: max_items * 2]
    provider.status = "ok" if provider.items else "failed"
    return provider


def _parse_finviz_timestamp(value: str) -> Optional[datetime]:
    normalized = " ".join((value or "").split())
    if not normalized:
        return None

    for fmt in (
        "%b-%d-%y %I:%M%p",
        "%b-%d-%Y %I:%M%p",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ):
        try:
            return datetime.strptime(normalized, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _fetch_finviz_quote_news(
    asset: CanonicalAsset,
    *,
    max_items: int,
    cutoff: datetime,
) -> ProviderRunResult:
    provider = ProviderRunResult(
        name="Finviz Quote News",
        status="failed",
        discovered_via="quote_page",
    )
    if asset.asset_type != "stock":
        return provider

    quote_symbol = re.sub(r"[^A-Z0-9.\-]", "", asset.symbol.upper())
    if not quote_symbol:
        return provider

    url = f"https://finviz.com/quote.ashx?t={quote_plus(quote_symbol)}"
    try:
        response = requests.get(
            url,
            timeout=10,
            headers={"User-Agent": _DEFAULT_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        )
        response.raise_for_status()
    except Exception as exc:
        provider.errors.append(str(exc))
        return provider

    soup = BeautifulSoup(response.text, "html.parser")
    table = soup.find("table", id="news-table")
    if table is None:
        provider.errors.append("Finviz news table not found")
        return provider

    items: list[DiscoveredArticle] = []
    current_date: Optional[str] = None
    for row in table.find_all("tr"):
        anchor = row.find("a", href=True)
        cells = row.find_all("td")
        if not anchor or not cells:
            continue

        timestamp_text = " ".join(cells[0].get_text(" ").split())
        if " " in timestamp_text:
            current_date = timestamp_text.split(" ", 1)[0]
            combined_timestamp = timestamp_text
        elif current_date:
            combined_timestamp = f"{current_date} {timestamp_text}"
        else:
            combined_timestamp = timestamp_text

        published_at = _parse_finviz_timestamp(combined_timestamp)
        if published_at and published_at < cutoff:
            continue

        title = " ".join(anchor.get_text(" ").split())
        relevance = _initial_relevance(asset, title, "")
        if relevance <= 0:
            continue

        items.append(
            DiscoveredArticle(
                source_name=provider.name,
                source_homepage="https://finviz.com/",
                title=title,
                url=urljoin(url, anchor["href"]),
                published_at=published_at,
                discovered_via="quote_page",
                raw_payload={
                    "initial_relevance": relevance,
                    "quote_symbol": quote_symbol,
                },
            )
        )
        if len(items) >= max_items * 2:
            break

    provider.items = items[: max_items * 2]
    provider.status = "ok" if provider.items else "failed"
    return provider


def _fetch_marketaux_asset_news(
    asset: CanonicalAsset,
    *,
    max_items: int,
    cutoff: datetime,
) -> ProviderRunResult:
    provider = ProviderRunResult(
        name="MarketAux API",
        status="failed",
        discovered_via="api",
    )
    if not marketaux_client.is_enabled():
        provider.errors.append("MARKETAUX API keys are not configured")
        return provider

    try:
        result = marketaux_client.fetch_assets_news(
            [asset],
            limit=max_items * 2,
            published_after=cutoff,
        )
    except Exception as exc:
        provider.errors.append(str(exc))
        return provider

    if not result.success:
        provider.errors.extend(result.errors)
        return provider

    seen_urls: set[str] = set()
    items: list[DiscoveredArticle] = []
    for article in result.items:
        if not isinstance(article, dict):
            continue
        title = str(article.get("title") or "").strip()
        summary = str(article.get("description") or article.get("snippet") or "").strip()
        url = str(article.get("url") or "").strip()
        if not title or not url:
            continue
        published_at = parse_marketaux_datetime(article.get("published_at"))
        if published_at and published_at < cutoff:
            continue
        relevance = _initial_relevance(asset, title, summary)
        if relevance <= 0 and asset.asset_type != "market":
            continue
        canonical_url = urlparse(url)._replace(query="", fragment="").geturl().rstrip("/")
        if canonical_url in seen_urls:
            continue
        seen_urls.add(canonical_url)
        items.append(
            DiscoveredArticle(
                source_name=provider.name,
                source_homepage="https://www.marketaux.com/",
                title=title,
                url=url,
                summary=summary,
                published_at=published_at,
                discovered_via="api",
                raw_payload={
                    "marketaux_source": article.get("source"),
                    "marketaux_uuid": article.get("uuid"),
                    "marketaux_key_slot": result.key_slot,
                    "initial_relevance": relevance,
                    "entities": article.get("entities") or [],
                },
            )
        )
        if len(items) >= max_items * 2:
            break

    provider.items = sorted(
        items,
        key=lambda item: (_initial_relevance(asset, item.title, item.summary), item.published_at or cutoff),
        reverse=True,
    )[: max_items * 2]
    provider.status = "ok" if provider.items else "failed"
    return provider


def _needs_targeted_discovery(
    asset: CanonicalAsset,
    provider_results: list[ProviderRunResult],
    *,
    max_items_per_provider: int,
) -> bool:
    if asset.asset_type == "market":
        return False

    total_items = sum(len(provider.items) for provider in provider_results if provider.items)
    successful_providers = sum(1 for provider in provider_results if provider.items)
    minimum_items = min(4, max(2, max_items_per_provider // 2))
    return total_items < minimum_items or successful_providers < 2


def _extract_with_fundus(_url: str) -> Optional[str]:
    if fundus is None:  # pragma: no cover
        return None
    # Fundus support is best-effort. The package is optional in the current stack.
    return None


# Hard-paywall / anti-scrape domains: extraction always fails AND hangs the
# worker (trafilatura.fetch_url uses a ~30s internal timeout). Skip them fast
# so one bad domain can't starve the article-extraction queue (the nasdaq
# scrape-storm that intermittently froze the event loop).
_EXTRACT_BLOCKLIST_HOSTS = (
    "nasdaq.com", "wsj.com", "barrons.com", "bloomberg.com", "ft.com",
    "marketwatch.com", "investors.com", "economist.com",
)


def extract_article_text(url: str, timeout: int = 8) -> str:
    try:
        host = urlparse(url).netloc.lower()
    except Exception:
        host = ""
    if any(blocked in host for blocked in _EXTRACT_BLOCKLIST_HOSTS):
        return ""

    fundus_text = _extract_with_fundus(url)
    if fundus_text:
        return fundus_text

    if trafilatura is None:  # pragma: no cover
        return ""

    # Download ourselves with a real, bounded timeout (trafilatura.fetch_url
    # ignores the timeout arg), then extract from the HTML.
    try:
        resp = requests.get(
            url, timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (compatible; SafeCapitAI/1.0)"},
            verify=False,
        )
        if resp.status_code != 200 or not resp.text:
            return ""
        extracted = trafilatura.extract(resp.text, include_comments=False, include_links=False)
        return extracted or ""
    except Exception as exc:  # pragma: no cover
        logger.debug("Article extraction failed for %s: %s", url, exc)
        return ""


def _discover_feed_urls(homepage: str, timeout: int = 10) -> list[str]:
    try:
        response = requests.get(homepage, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
        response.raise_for_status()
    except Exception as exc:
        logger.debug("Feed discovery failed for %s: %s", homepage, exc)
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    urls: list[str] = []
    for link in soup.find_all("link"):
        link_type = (link.get("type") or "").lower()
        href = link.get("href")
        if not href:
            continue
        if "rss" in link_type or "atom" in link_type:
            urls.append(urljoin(homepage, href))
    return urls


def _normalize_title_for_dedupe(title: str) -> str:
    return " ".join((title or "").strip().lower().split())


def _title_dedupe_key(article: DiscoveredArticle) -> Optional[str]:
    normalized_title = _normalize_title_for_dedupe(article.title)
    if not normalized_title:
        return None
    if article.published_at is None:
        return normalized_title
    published_day = _ensure_utc(article.published_at).date().isoformat()
    return f"{normalized_title}|{published_day}"


def _article_rank(asset: CanonicalAsset, article: DiscoveredArticle, provider_priority: int) -> tuple[float, int, int, float, int]:
    published_at = _ensure_utc(article.published_at)
    return (
        _initial_relevance(asset, article.title, article.summary),
        -provider_priority,
        1 if article.summary else 0,
        published_at.timestamp() if published_at else float("-inf"),
        len(article.summary or ""),
    )


def _dedupe_provider_results(
    asset: CanonicalAsset,
    provider_results: list[ProviderRunResult],
    *,
    max_items_per_provider: int,
) -> list[ProviderRunResult]:
    candidate_rows: list[tuple[tuple[float, int, int, float, int], int, int, str, Optional[str]]] = []
    for provider_index, provider in enumerate(provider_results):
        for item_index, item in enumerate(provider.items):
            candidate_rows.append(
                (
                    _article_rank(asset, item, provider_index),
                    provider_index,
                    item_index,
                    item.canonical_url,
                    _title_dedupe_key(item),
                )
            )

    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    kept_indices: set[tuple[int, int]] = set()
    suppressed_counts = [0] * len(provider_results)

    for _, provider_index, item_index, canonical_url, title_key in sorted(candidate_rows, key=lambda row: row[0], reverse=True):
        duplicate_by_url = bool(canonical_url and canonical_url in seen_urls)
        duplicate_by_title = bool(title_key and title_key in seen_titles)
        if duplicate_by_url or duplicate_by_title:
            suppressed_counts[provider_index] += 1
            continue

        if canonical_url:
            seen_urls.add(canonical_url)
        if title_key:
            seen_titles.add(title_key)
        kept_indices.add((provider_index, item_index))

    for provider_index, provider in enumerate(provider_results):
        provider.items = [
            item
            for item_index, item in enumerate(provider.items)
            if (provider_index, item_index) in kept_indices
        ][:max_items_per_provider]
        provider.deduped_count = suppressed_counts[provider_index]
        if provider.status == "ok" and not provider.items and provider.deduped_count:
            provider.status = "deduped"
            provider.errors.append("All candidate articles were filtered as duplicates of higher-priority sources.")

    return provider_results


def _crawl_homepage(config: PublisherConfig, asset: CanonicalAsset, max_items: int = 8) -> list[DiscoveredArticle]:
    try:
        response = requests.get(config.homepage, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        response.raise_for_status()
    except Exception as exc:
        raise RuntimeError(str(exc)) from exc

    soup = BeautifulSoup(response.text, "html.parser")
    items: list[DiscoveredArticle] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=True):
        title = " ".join(anchor.get_text(" ").split())
        href = urljoin(config.homepage, anchor["href"])
        if not title or href in seen:
            continue
        seen.add(href)
        if _initial_relevance(asset, title, "") <= 0 and asset.asset_type != "market":
            continue
        items.append(
            DiscoveredArticle(
                source_name=config.name,
                source_homepage=config.homepage,
                title=title,
                url=href,
                discovered_via="crawl",
                raw_payload={"title": title, "url": href},
            )
        )
        if len(items) >= max_items:
            break
    return items


def _iter_publishers(asset: CanonicalAsset) -> list[PublisherConfig]:
    applicable = [config for config in PUBLISHER_WHITELIST if asset.asset_type in config.asset_types or "market" in config.asset_types]
    if not applicable:
        return [config for config in PUBLISHER_WHITELIST if "market" in config.asset_types]
    return applicable


# ── Per-asset general news APIs ───────────────────────────────────────────
# High-volume, multi-asset coverage queried by the asset's own name so stocks
# / forex / futures get the same depth as crypto (fixes the crypto bias). Keys
# already live in .env. Free tiers are limited, so failures degrade silently.
_NEWSAPI_KEY = os.getenv("NEWSAPI_API_KEY")
_NEWSDATA_KEY = os.getenv("NEWSDATA_API_KEY")

_NEWSAPI_QUALIFIER = {
    "stock": "(stock OR shares OR earnings OR analyst)",
    "crypto": "(crypto OR token OR blockchain OR price)",
    "forex": "(forex OR currency OR exchange rate OR central bank)",
    "futures": "(commodity OR futures OR price OR supply)",
}


def _asset_news_query(asset: CanonicalAsset) -> str:
    display = (asset.display_name or asset.symbol or "").strip()
    symbol = (asset.symbol or display or "").strip()
    if not display:
        return ""
    if asset.asset_type == "market":
        return "stock market OR economy OR Federal Reserve OR earnings OR inflation"
    names = [f'"{display}"']
    if symbol and symbol.lower() != display.lower() and len(symbol) >= 2:
        names.append(f'"{symbol}"')
    base = "(" + " OR ".join(names) + ")"
    qualifier = _NEWSAPI_QUALIFIER.get(asset.asset_type or "", "")
    return f"{base} {qualifier}".strip()


def _parse_api_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    text = str(value).strip().replace("Z", "+00:00").replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _fetch_newsapi_for_asset(asset: CanonicalAsset, *, max_items: int, cutoff: datetime) -> ProviderRunResult:
    provider = ProviderRunResult(name="NewsAPI", status="failed", discovered_via="api")
    query = _asset_news_query(asset)
    if not _NEWSAPI_KEY or not query:
        provider.errors.append("NewsAPI key or query unavailable")
        return provider
    try:
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": query, "language": "en", "sortBy": "publishedAt",
                "pageSize": min(50, max(12, max_items * 3)),
                "from": cutoff.strftime("%Y-%m-%d"), "apiKey": _NEWSAPI_KEY,
            },
            timeout=10, headers={"User-Agent": _DEFAULT_USER_AGENT},
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        provider.errors.append(f"newsapi: {str(exc)[:140]}")
        return provider
    if payload.get("status") != "ok":
        provider.errors.append(f"newsapi: {str(payload.get('message'))[:140]}")
        return provider
    seen: set[str] = set()
    for art in payload.get("articles", []):
        url, title = art.get("url") or "", art.get("title") or ""
        if not url or not title or url in seen:
            continue
        seen.add(url)
        published_at = _parse_api_datetime(art.get("publishedAt"))
        summary = art.get("description") or ""
        provider.items.append(DiscoveredArticle(
            source_name=f"NewsAPI · {((art.get('source') or {}).get('name')) or 'web'}",
            source_homepage=url, title=title, url=url, summary=summary,
            published_at=published_at, discovered_via="api",
            raw_payload={"title": title, "summary": summary, "url": url,
                         "published_at": published_at.isoformat() if published_at else None, "provider": "newsapi"},
        ))
    provider.status = "ok" if provider.items else "failed"
    if not provider.items:
        provider.errors.append("NewsAPI returned no usable articles")
    return provider


def _fetch_newsdata_for_asset(asset: CanonicalAsset, *, max_items: int, cutoff: datetime) -> ProviderRunResult:
    provider = ProviderRunResult(name="NewsData", status="failed", discovered_via="api")
    query = _asset_news_query(asset)
    if not _NEWSDATA_KEY or not query:
        provider.errors.append("NewsData key or query unavailable")
        return provider
    try:
        resp = requests.get(
            "https://newsdata.io/api/1/latest",
            params={"apikey": _NEWSDATA_KEY, "q": query, "language": "en"},
            timeout=10, headers={"User-Agent": _DEFAULT_USER_AGENT},
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        provider.errors.append(f"newsdata: {str(exc)[:140]}")
        return provider
    if payload.get("status") != "success":
        provider.errors.append(f"newsdata: {str(payload)[:120]}")
        return provider
    seen: set[str] = set()
    for art in payload.get("results", []) or []:
        url, title = art.get("link") or "", art.get("title") or ""
        if not url or not title or url in seen:
            continue
        seen.add(url)
        published_at = _parse_api_datetime(art.get("pubDate"))
        summary = art.get("description") or ""
        src = ", ".join(art.get("source_id", [])) if isinstance(art.get("source_id"), list) else (art.get("source_id") or "web")
        provider.items.append(DiscoveredArticle(
            source_name=f"NewsData · {src}",
            source_homepage=url, title=title, url=url, summary=summary,
            published_at=published_at, discovered_via="api",
            raw_payload={"title": title, "summary": summary, "url": url,
                         "published_at": published_at.isoformat() if published_at else None, "provider": "newsdata"},
        ))
    provider.status = "ok" if provider.items else "failed"
    if not provider.items:
        provider.errors.append("NewsData returned no usable articles")
    return provider


def fetch_news_from_publishers(
    asset: CanonicalAsset,
    *,
    max_items_per_provider: int = 8,
    lookback_hours: int = 96,
) -> list[ProviderRunResult]:
    providers = _iter_publishers(asset)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    results: list[ProviderRunResult] = []

    for config in providers:
        feed_urls = list(config.feed_urls)
        if not feed_urls:
            feed_urls = _discover_feed_urls(config.homepage)

        provider_items: list[DiscoveredArticle] = []
        provider_errors: list[str] = []
        discovered_via = "rss"

        if feedparser is not None and feed_urls:
            for feed_url in feed_urls:
                try:
                    parsed = _parse_feed(feed_url)
                    for entry in getattr(parsed, "entries", []):
                        title = getattr(entry, "title", "") or ""
                        summary = getattr(entry, "summary", "") or getattr(entry, "description", "") or ""
                        link = getattr(entry, "link", "") or ""
                        published_at = _parse_entry_datetime(entry)
                        if published_at and published_at < cutoff:
                            continue
                        relevance = _initial_relevance(asset, title, summary)
                        if relevance <= 0 and asset.asset_type != "market":
                            continue
                        provider_items.append(
                            DiscoveredArticle(
                                source_name=config.name,
                                source_homepage=config.homepage,
                                title=title,
                                url=link,
                                summary=summary,
                                published_at=published_at,
                                discovered_via="rss",
                                raw_payload={
                                    "title": title,
                                    "summary": summary,
                                    "url": link,
                                    "published_at": published_at.isoformat() if published_at else None,
                                    "feed_url": feed_url,
                                    "initial_relevance": relevance,
                                },
                            )
                        )
                    if provider_items:
                        break
                except Exception as exc:
                    provider_errors.append(f"{feed_url}: {exc}")

        if not provider_items:
            discovered_via = "crawl"
            try:
                provider_items = _crawl_homepage(config, asset, max_items=max_items_per_provider)
            except Exception as exc:
                provider_errors.append(str(exc))

        provider_items = sorted(
            provider_items,
            key=lambda item: (_initial_relevance(asset, item.title, item.summary), item.published_at or cutoff),
            reverse=True,
        )[: max_items_per_provider * 2]

        status = "ok" if provider_items else "failed"
        results.append(
            ProviderRunResult(
                name=config.name,
                status=status,
                items=provider_items,
                errors=provider_errors,
                used_fallback=discovered_via == "crawl",
                discovered_via=discovered_via,
            )
        )

    if marketaux_client.is_enabled():
        results.append(_fetch_marketaux_asset_news(asset, max_items=max_items_per_provider, cutoff=cutoff))

    # Per-asset general news APIs (NewsAPI + NewsData) — queried by the asset's
    # own name so stocks/forex/futures get the same depth as crypto.
    if _NEWSAPI_KEY:
        results.append(_fetch_newsapi_for_asset(asset, max_items=max_items_per_provider, cutoff=cutoff))
    if _NEWSDATA_KEY:
        results.append(_fetch_newsdata_for_asset(asset, max_items=max_items_per_provider, cutoff=cutoff))

    if _needs_targeted_discovery(asset, results, max_items_per_provider=max_items_per_provider):
        results.append(_fetch_targeted_google_news(asset, max_items=max_items_per_provider, cutoff=cutoff))
        if asset.asset_type == "stock":
            results.append(_fetch_finviz_quote_news(asset, max_items=max_items_per_provider, cutoff=cutoff))

    results = _dedupe_provider_results(asset, results, max_items_per_provider=max_items_per_provider)

    return results
