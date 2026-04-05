"""
Unified news fetcher — merges NewsAPI and RSS, deduplicates, and annotates
each article with a source_credibility score for the composite formula.
"""
import asyncio
import logging
from difflib import SequenceMatcher

from sqlalchemy.ext.asyncio import AsyncSession

from services.news_sources.newsapi import fetch_latest_news
from services.news_sources.rss_feeds import fetch_rss_news

logger = logging.getLogger(__name__)

# Credibility scores by source keyword (checked against the source string)
_CREDIBILITY_RULES: list[tuple[str, float]] = [
    ("reuters", 0.95),
    ("associated-press", 0.95),
    ("associated press", 0.95),
    ("bloomberg", 0.95),
    ("wall-street-journal", 0.95),
    ("wsj", 0.95),
    ("financial-times", 0.95),
    ("ft.com", 0.95),
    ("cnbc", 0.80),
    ("marketwatch", 0.80),
    ("yahoo", 0.80),
]
_DEFAULT_CREDIBILITY = 0.65


def _get_credibility(source: str) -> float:
    s = source.lower()
    for keyword, score in _CREDIBILITY_RULES:
        if keyword in s:
            return score
    return _DEFAULT_CREDIBILITY


def _title_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()


def _deduplicate(articles: list[dict]) -> list[dict]:
    """
    Remove near-duplicate articles (title similarity > 85%).
    When duplicates are found, keep the one with higher source_credibility.
    O(n²) but fine for our batch sizes (~20-80 articles per cycle).
    """
    kept: list[dict] = []
    for candidate in articles:
        duplicate_idx: int | None = None
        for i, existing in enumerate(kept):
            if _title_similarity(candidate["title"], existing["title"]) > 0.85:
                duplicate_idx = i
                break

        if duplicate_idx is None:
            kept.append(candidate)
        else:
            # Replace with higher-credibility version
            if candidate.get("source_credibility", 0) > kept[duplicate_idx].get(
                "source_credibility", 0
            ):
                kept[duplicate_idx] = candidate

    return kept


async def fetch_all_news(db: AsyncSession) -> list[dict]:  # noqa: ARG001
    """
    Fetch from all configured sources concurrently, assign credibility,
    deduplicate by title similarity, and return a merged article list.
    db is accepted for API consistency (reserved for future cache checks).
    """
    newsapi_articles, rss_articles = await asyncio.gather(
        fetch_latest_news(),
        fetch_rss_news(),
    )

    combined: list[dict] = []
    for article in newsapi_articles + rss_articles:
        combined.append(
            {
                **article,
                "source_credibility": _get_credibility(article["source"]),
            }
        )

    deduped = _deduplicate(combined)
    logger.info(
        f"fetch_all_news: {len(combined)} raw → {len(deduped)} after dedup"
    )
    return deduped
