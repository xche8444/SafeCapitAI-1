from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Iterable, Optional
from urllib.parse import urljoin, urlparse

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

from data.connectors.message_assets import CanonicalAsset


logger = logging.getLogger(__name__)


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

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "article_count": len(self.items),
            "errors": list(self.errors),
            "used_fallback": self.used_fallback,
            "discovered_via": self.discovered_via,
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
        name="FXStreet",
        homepage="https://www.fxstreet.com/news",
        asset_types=("forex", "futures", "market"),
        feed_urls=("https://www.fxstreet.com/rss/news",),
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
    score = 0.0

    for term in asset.aliases:
        if _contains_term(text_title, term):
            score += 0.55
        if _contains_term(text_summary, term):
            score += 0.25

    if asset.general_topic and _contains_term(text_title + " " + text_summary, asset.general_topic):
        score += 0.1

    return min(score, 1.0)


def _extract_with_fundus(_url: str) -> Optional[str]:
    if fundus is None:  # pragma: no cover
        return None
    # Fundus support is best-effort. The package is optional in the current stack.
    return None


def extract_article_text(url: str, timeout: int = 15) -> str:
    fundus_text = _extract_with_fundus(url)
    if fundus_text:
        return fundus_text

    if trafilatura is None:  # pragma: no cover
        return ""

    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return ""
        extracted = trafilatura.extract(downloaded, include_comments=False, include_links=False)
        return extracted or ""
    except Exception as exc:  # pragma: no cover - network dependent
        logger.debug("Trafilatura extraction failed for %s: %s", url, exc)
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
                    parsed = feedparser.parse(feed_url)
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

        for item in provider_items[:max_items_per_provider]:
            if not item.body:
                item.body = extract_article_text(item.url)

        status = "ok" if provider_items else "failed"
        results.append(
            ProviderRunResult(
                name=config.name,
                status=status,
                items=provider_items[:max_items_per_provider],
                errors=provider_errors,
                used_fallback=discovered_via == "crawl",
                discovered_via=discovered_via,
            )
        )

    return results
