import hashlib
from datetime import datetime, timezone


def normalize_articles(raw_articles, query, provider="newsapi"):
    """
    Convert raw data from NewsAPI or Reddit into a standard structure.
    """
    normalized = []

    for item in raw_articles:
        source = item.get("source")
        if isinstance(source, dict):
            source = source.get("name")

        published_at = item.get("publishedAt") or item.get("published_at")

        if isinstance(published_at, (int, float)):
            published_at = datetime.fromtimestamp(
                published_at, tz=timezone.utc
            ).isoformat()

        article = {
            "title": item.get("title"),
            "content": item.get("content") or item.get("description") or item.get("summary") or "",
            "source": source or provider,
            "url": item.get("url"),
            "published_at": published_at,
            "query": query,
            "provider": provider
        }

        normalized.append(article)

    return normalized


def make_content_hash(url, title):
    """
    Use url + title to generate a stable hash for deduplication.
    """
    raw = f"{(url or '').strip().lower()}|{(title or '').strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def clean_and_dedup(articles):
    """
    Remove invalid rows and deduplicate by url and content_hash.
    """
    seen_urls = set()
    seen_hashes = set()
    cleaned = []

    for a in articles:
        title = (a.get("title") or "").strip()
        url = (a.get("url") or "").strip()
        content_hash = a.get("content_hash")

        if not title or not url:
            continue

        if url in seen_urls:
            continue

        if content_hash and content_hash in seen_hashes:
            continue

        seen_urls.add(url)
        if content_hash:
            seen_hashes.add(content_hash)

        cleaned.append(a)

    print(f"[Cleaner] After cleaning: {len(cleaned)} articles")
    return cleaned