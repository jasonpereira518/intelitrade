"""
RSS feed fallback — no API key required.
Fetches from three default financial RSS feeds concurrently.
"""
import asyncio
import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)

_DEFAULT_FEEDS: list[str] = [
    "https://feeds.finance.yahoo.com/rss/2.0/headline?s=^GSPC&region=US&lang=en-US",
    "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "https://feeds.marketwatch.com/marketwatch/topstories/",
]

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Intelitrade/1.0; +https://intelitrade.io)"
}

_STRIP_HTML = re.compile(r"<[^>]+>")


def _make_source_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def _strip_html(text: str) -> str:
    return _STRIP_HTML.sub("", text).strip()


def _parse_pub_date(raw: str) -> datetime:
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return datetime.now(timezone.utc)


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc
    except Exception:
        return "unknown"


def _parse_feed(xml_text: str, feed_url: str) -> list[dict]:
    """Parse a single RSS 2.0 feed and return normalised article dicts."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.error(f"RSS parse error for {feed_url}: {exc}")
        return []

    # Handle both <rss><channel> and Atom-style roots gracefully
    channel = root.find("channel") or root
    items = channel.findall("item")

    domain = _domain(feed_url)
    source = f"rss:{domain}"
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    articles = []
    for item in items:
        url = (item.findtext("link") or "").strip()
        title = (item.findtext("title") or "").strip()
        raw_desc = item.findtext("description") or ""
        body = _strip_html(raw_desc).strip()
        pub_raw = item.findtext("pubDate") or ""

        if not title or not url:
            continue

        pub = _parse_pub_date(pub_raw) if pub_raw else datetime.now(timezone.utc)

        # Skip articles older than 24 hours
        if pub < cutoff:
            continue

        articles.append(
            {
                "title": title,
                "body": body or title,  # fall back to title if description is empty
                "source": source,
                "source_id": _make_source_id(url),
                "url": url,
                "author": item.findtext("author"),
                "published_at": pub,
            }
        )

    return articles


async def _fetch_one_feed(client: httpx.AsyncClient, feed_url: str) -> list[dict]:
    """Fetch and parse a single RSS feed, returning [] on any failure."""
    try:
        resp = await client.get(feed_url, headers=_HEADERS, timeout=15.0)
        resp.raise_for_status()
        articles = _parse_feed(resp.text, feed_url)
        logger.info(f"RSS {feed_url}: {len(articles)} articles")
        return articles
    except Exception as exc:
        logger.warning(f"RSS feed failed ({feed_url}): {exc}")
        return []


async def fetch_rss_news(feeds: list[str] | None = None) -> list[dict]:
    """Fetch all RSS feeds concurrently. Individual feed failures are skipped."""
    urls = feeds or _DEFAULT_FEEDS
    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(
            *[_fetch_one_feed(client, url) for url in urls],
            return_exceptions=True,
        )

    articles: list[dict] = []
    for result in results:
        if isinstance(result, list):
            articles.extend(result)

    logger.info(f"RSS total: {len(articles)} articles from {len(urls)} feeds")
    return articles
