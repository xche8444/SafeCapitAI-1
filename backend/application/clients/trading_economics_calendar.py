"""Public Trading Economics calendar fallback for policy-meeting schedules.

Yahoo remains the primary provider. This client is intentionally limited to
central-bank and monetary-policy events for the configured top-ten economies,
and caches public calendar pages to avoid repeated provider traffic.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from bs4 import BeautifulSoup


_BASE_URL = "https://tradingeconomics.com"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-AU,en;q=0.9",
}

# Germany, France, and Italy share the ECB monetary-policy calendar.
_CALENDAR_TARGETS = (
    ("united-states", ("US",)),
    ("china", ("CN",)),
    ("euro-area", ("DE", "FR", "IT")),
    ("japan", ("JP",)),
    ("india", ("IN",)),
    ("united-kingdom", ("GB",)),
    ("canada", ("CA",)),
    ("brazil", ("BR",)),
)

_POLICY_PATTERNS = (
    re.compile(r"\bmeeting\b", re.I),
    re.compile(r"\binterest rate decision\b", re.I),
    re.compile(r"\brate decision\b", re.I),
    re.compile(r"\bpolicy rate\b", re.I),
    re.compile(r"\bcash rate\b", re.I),
    re.compile(r"\bbank rate\b", re.I),
    re.compile(r"\bloan prime rate\b", re.I),
    re.compile(r"\b(?:reverse )?repo rate\b", re.I),
    re.compile(r"\brefinancing rate\b", re.I),
    re.compile(r"\bdeposit facility rate\b", re.I),
    re.compile(r"\bfederal funds (?:target )?rate\b", re.I),
    re.compile(r"\bmonetary policy\b", re.I),
    re.compile(r"\bfomc\b", re.I),
    re.compile(r"\bmpc\b", re.I),
    re.compile(r"\bcentral bank\b", re.I),
    re.compile(r"\b(?:fed|ecb|boj|pboc|rbi|boc|bcb)\b.*\b(?:rate|minutes|decision)\b", re.I),
    re.compile(r"\b(?:rate|policy)\b.*\bminutes\b", re.I),
    re.compile(r"\bsummary of opinions\b", re.I),
    re.compile(r"\bpolicy (?:statement|report)\b", re.I),
    re.compile(
        r"\b(?:fed|federal reserve|fomc|ecb|boj|bank of japan|pboc|people'?s bank of china|"
        r"rbi|reserve bank of india|boe|bank of england|boc|bank of canada|bcb)\b"
        r".*\b(?:speech|remarks|testimony|hearing|press conference|minutes|meeting|summary of opinions)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:speech|remarks|testimony|hearing|press conference|minutes|meeting|summary of opinions)\b"
        r".*\b(?:fed|federal reserve|fomc|ecb|boj|bank of japan|pboc|people'?s bank of china|"
        r"rbi|reserve bank of india|boe|bank of england|boc|bank of canada|bcb)\b",
        re.I,
    ),
)

_CRITICAL_PATTERNS = (
    re.compile(r"\bemergency\b", re.I),
    re.compile(r"\binterest rate decision\b", re.I),
    re.compile(r"\brate decision\b", re.I),
    re.compile(r"\bpolicy rate\b", re.I),
    re.compile(r"\bcash rate\b", re.I),
    re.compile(r"\bbank rate\b", re.I),
    re.compile(r"\bloan prime rate\b", re.I),
    re.compile(r"\b(?:reverse )?repo rate\b", re.I),
    re.compile(r"\brefinancing rate\b", re.I),
    re.compile(r"\bdeposit facility rate\b", re.I),
    re.compile(r"\bfederal funds (?:target )?rate\b", re.I),
)

_MEDIUM_PATTERNS = (
    re.compile(r"\bminutes\b", re.I),
    re.compile(r"\bpress conference\b", re.I),
    re.compile(r"\btestimony\b", re.I),
    re.compile(r"\bhearing\b", re.I),
    re.compile(r"\bspeech\b", re.I),
    re.compile(r"\bremarks\b", re.I),
    re.compile(r"\bsummary of opinions\b", re.I),
    re.compile(r"\bpolicy (?:statement|report)\b", re.I),
)

_PAGE_CACHE: Dict[str, Tuple[float, str]] = {}
_CACHE_TTL_SECONDS = 60 * 60


def _is_policy_event(title: str) -> bool:
    return any(pattern.search(str(title or "")) for pattern in _POLICY_PATTERNS)


def _importance_tier(title: str, css_classes: List[str]) -> str:
    if any(pattern.search(title) for pattern in _CRITICAL_PATTERNS):
        return "critical"
    if any(pattern.search(title) for pattern in _MEDIUM_PATTERNS):
        return "medium"
    if "calendar-date-3" in css_classes:
        return "high"
    if "calendar-date-2" in css_classes:
        return "medium"
    return "low"


def _event_date_from_cell(cell) -> Optional[date]:
    for class_name in cell.get("class") or []:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", class_name):
            try:
                return datetime.strptime(class_name, "%Y-%m-%d").date()
            except ValueError:
                return None
    return None


def _event_datetime(event_day: date, time_text: str) -> str:
    normalized = re.sub(r"\s+", " ", str(time_text or "").strip()).upper()
    for fmt in ("%I:%M %p", "%H:%M", "%I %p", "%H"):
        try:
            parsed_time = datetime.strptime(normalized, fmt).time()
            return datetime.combine(event_day, parsed_time, tzinfo=timezone.utc).isoformat()
        except ValueError:
            continue
    return datetime.combine(event_day, datetime.min.time(), tzinfo=timezone.utc).isoformat()


class TradingEconomicsCalendarClient:
    def __init__(self, timeout: float = 15.0):
        self.timeout = timeout

    @staticmethod
    def parse_page(
        html: str,
        start_date: date,
        end_date: date,
        affected_countries: Tuple[str, ...],
        source_url: str,
    ) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(html or "", "html.parser")
        events: List[Dict[str, Any]] = []

        for row in soup.select("tr[data-event]"):
            date_cell = row.find("td")
            title_element = row.select_one("a.calendar-event")
            if date_cell is None or title_element is None:
                continue

            event_day = _event_date_from_cell(date_cell)
            title = " ".join(title_element.stripped_strings).strip()
            if event_day is None or not (start_date <= event_day <= end_date):
                continue
            if not title or not _is_policy_event(title):
                continue

            time_element = date_cell.select_one("span[class*='calendar-date-']")
            time_text = " ".join((time_element or date_cell).stripped_strings).strip()
            css_classes = list((time_element or {}).get("class") or [])
            tier = _importance_tier(title, css_classes)
            provider_id = str(row.get("data-id") or "").strip()
            digest = provider_id or hashlib.sha1(
                f"{event_day.isoformat()}|{','.join(affected_countries)}|{title}".encode("utf-8")
            ).hexdigest()[:16]
            primary_country = "EU" if len(affected_countries) > 1 else affected_countries[0]
            events.append(
                {
                    "event_type": "economic",
                    "event_id": f"trading-economics-{digest}",
                    "title": title,
                    "country": primary_country,
                    "affected_countries": list(affected_countries),
                    "category": "policy_meeting",
                    "event_date": _event_datetime(event_day, time_text),
                    "event_time": time_text,
                    "importance": tier,
                    "importance_tier": tier,
                    "is_high_impact": tier in {"critical", "high"},
                    "is_policy_meeting": True,
                    "source": "Trading Economics",
                    "source_url": source_url,
                }
            )

        return events

    async def _fetch_page(self, client: httpx.AsyncClient, slug: str) -> Dict[str, Any]:
        url = f"{_BASE_URL}/{slug}/calendar"
        cached = _PAGE_CACHE.get(url)
        now = time.monotonic()
        if cached and now - cached[0] < _CACHE_TTL_SECONDS:
            return {"success": True, "html": cached[1], "source_url": url, "cached": True}

        try:
            response = await client.get(url)
            response.raise_for_status()
            if "tr[data-event]" not in response.text and "data-event=" not in response.text:
                return {"success": False, "error": f"{url}: calendar rows not found"}
            _PAGE_CACHE[url] = (now, response.text)
            return {"success": True, "html": response.text, "source_url": str(response.url)}
        except Exception as exc:  # noqa: BLE001 - caller reports partial provider coverage
            return {"success": False, "error": f"{url}: {str(exc)[:180]}"}

    async def get_events(self, start_date: str, end_date: str) -> Dict[str, Any]:
        try:
            start = datetime.strptime(start_date, "%Y-%m-%d").date()
            end = datetime.strptime(end_date, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return {"success": False, "events": [], "error": "Dates must use YYYY-MM-DD"}

        if end < start:
            return {"success": False, "events": [], "error": "end_date must be on or after start_date"}
        if (end - start).days > 10:
            return {"success": False, "events": [], "error": "Calendar range is limited to 11 days"}

        async with httpx.AsyncClient(
            timeout=self.timeout,
            headers=_HEADERS,
            follow_redirects=True,
        ) as client:
            semaphore = asyncio.Semaphore(3)

            async def fetch_bounded(slug, affected_countries):
                async with semaphore:
                    result = await self._fetch_page(client, slug)
                return affected_countries, result

            results = await asyncio.gather(*(
                fetch_bounded(slug, affected_countries)
                for slug, affected_countries in _CALENDAR_TARGETS
            ))

        events: List[Dict[str, Any]] = []
        warnings = []
        source_urls = []
        successful_targets = 0
        for affected_countries, result in results:
            if result.get("success"):
                successful_targets += 1
                source_url = result.get("source_url") or _BASE_URL
                source_urls.append(source_url)
                events.extend(self.parse_page(
                    result.get("html") or "",
                    start,
                    end,
                    affected_countries,
                    source_url,
                ))
            else:
                warnings.append(result.get("error") or "Trading Economics calendar unavailable")

        if successful_targets == 0:
            return {
                "success": False,
                "events": [],
                "error": "; ".join(warnings) or "Trading Economics calendar unavailable",
            }

        deduplicated = {event["event_id"]: event for event in events}
        return {
            "success": True,
            "provider": "Trading Economics",
            "events": list(deduplicated.values()),
            "count": len(deduplicated),
            "partial": successful_targets < len(_CALENDAR_TARGETS),
            "warnings": warnings,
            "source_urls": source_urls,
        }
