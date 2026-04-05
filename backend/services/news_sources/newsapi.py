"""
NewsAPI.org integration — requires NEWS_API_KEY in environment.
Returns a normalised list of article dicts ready for the scoring pipeline.
"""
import hashlib
import logging
from datetime import datetime, timedelta, timezone

import httpx

from config import settings

logger = logging.getLogger(__name__)

_BASE_URL = "https://newsapi.org/v2/everything"
_DEFAULT_QUERY = (
    "stock market OR earnings OR SEC OR federal reserve OR inflation OR interest rates"
)


def _make_source_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def _pick_body(content: str | None, description: str | None) -> str:
    """
    Free-tier NewsAPI truncates `content` with '[+N chars]'.
    Prefer full description when content is truncated or missing.
    """
    content = content or ""
    description = description or ""
    if content and "[+" not in content and len(content) >= len(description):
        return content
    return description or content


async def fetch_latest_news(
    query: str = _DEFAULT_QUERY,
    page_size: int = 20,
) -> list[dict]:
    """Fetch recent financial articles from NewsAPI. Returns [] on any error."""
    if not settings.NEWS_API_KEY:
        logger.warning("NEWS_API_KEY not set — skipping NewsAPI fetch")
        return []

    from_time = (
        datetime.now(timezone.utc) - timedelta(hours=24)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    params = {
        "q": query,
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": page_size,
        "from": from_time,
        "apiKey": settings.NEWS_API_KEY,
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(_BASE_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.error(f"NewsAPI request failed: {exc}")
        return []

    if data.get("status") != "ok":
        logger.error(f"NewsAPI error response: {data.get('message', data)}")
        return []

    articles = []
    for raw in data.get("articles", []):
        url = raw.get("url", "")
        title = (raw.get("title") or "").strip()
        body = _pick_body(raw.get("content"), raw.get("description"))

        if not title or not body or not url:
            continue

        source_name = (raw.get("source") or {}).get("name", "unknown")
        source = f"newsapi:{source_name.lower().replace(' ', '-')}"

        try:
            pub = datetime.fromisoformat(
                raw["publishedAt"].replace("Z", "+00:00")
            )
        except Exception:
            pub = datetime.now(timezone.utc)

        articles.append(
            {
                "title": title,
                "body": body,
                "source": source,
                "source_id": _make_source_id(url),
                "url": url,
                "author": raw.get("author"),
                "published_at": pub,
            }
        )

    logger.info(f"NewsAPI: fetched {len(articles)} articles")
    return articles
