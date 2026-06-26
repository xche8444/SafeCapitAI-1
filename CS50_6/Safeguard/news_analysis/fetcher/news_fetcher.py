import os
import requests


# Canonical name is NEWS_API_KEY (used by the main .env and news_analysis.config).
# Fall back to the legacy NEWSAPI_KEY so a standalone fetcher/.env still works.
NEWSAPI_KEY = os.getenv("NEWS_API_KEY") or os.getenv("NEWSAPI_KEY")


def fetch_news_from_newsapi(query, page_size=20):
    """
    Fetch recent news from NewsAPI.
    """
    if not NEWSAPI_KEY:
        raise ValueError("NEWS_API_KEY is not set")

    url = "https://newsapi.org/v2/everything"

    params = {
        "q": query,
        "language": "en",
        "pageSize": page_size,
        "sortBy": "publishedAt",
        "apiKey": NEWSAPI_KEY
    }

    try:
        response = requests.get(url, params=params, timeout=15)
        response.raise_for_status()

        data = response.json()
        articles = data.get("articles", [])

        print(f"[NewsAPI] Got {len(articles)} raw articles for query: {query}")
        return articles

    except Exception as e:
        print(f"[NewsAPI ERROR] query={query} error={e}")
        return []