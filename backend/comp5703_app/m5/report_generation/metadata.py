from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urljoin

import requests


class _ImageMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.og_image: str = ""
        self.twitter_image: str = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return

        attr_map = {name.lower(): (value or "").strip() for name, value in attrs}
        key = (attr_map.get("property") or attr_map.get("name") or "").lower()
        content = attr_map.get("content", "")
        if not content:
            return

        if key == "og:image" and not self.og_image:
            self.og_image = content
        elif key == "twitter:image" and not self.twitter_image:
            self.twitter_image = content


def extract_link_image_url(url: str, *, timeout: float = 5.0) -> str:
    if not url:
        return ""

    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "SafeguardReportBot/1.0 (+https://example.local/safeguard)",
                "Accept": "text/html,application/xhtml+xml",
            },
            timeout=timeout,
        )
        response.raise_for_status()
    except Exception:
        return ""

    content_type = response.headers.get("content-type", "")
    if "html" not in content_type.lower():
        return ""

    parser = _ImageMetadataParser()
    try:
        parser.feed(response.text[:250_000])
    except Exception:
        return ""

    image_url = parser.og_image or parser.twitter_image
    if not image_url:
        return ""
    return urljoin(url, image_url)
