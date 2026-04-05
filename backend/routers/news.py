from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from models.db_models import Article, SentimentScore
from services.news_ingestion import run_ingestion_cycle
from services.news_sources.rss_feeds import _DEFAULT_FEEDS

router = APIRouter(prefix="/news", tags=["news"])


# ---------------------------------------------------------------------------
# POST /news/ingest — manually trigger one ingestion cycle
# ---------------------------------------------------------------------------

@router.post("/ingest")
async def trigger_ingest(db: AsyncSession = Depends(get_db)):
    """Manually trigger a full news ingestion cycle and return the summary."""
    summary = await run_ingestion_cycle(db)
    return summary


# ---------------------------------------------------------------------------
# GET /news/sources — configured sources and their status
# ---------------------------------------------------------------------------

@router.get("/sources")
async def get_sources(db: AsyncSession = Depends(get_db)):
    """Return configured news sources, their availability, and article counts."""
    # Count persisted articles grouped by source prefix
    counts_result = await db.execute(
        select(Article.source, func.count(Article.id).label("count"))
        .group_by(Article.source)
    )
    counts: dict[str, int] = {row.source: row.count for row in counts_result}

    newsapi_count = sum(v for k, v in counts.items() if k.startswith("newsapi:"))
    rss_count = sum(v for k, v in counts.items() if k.startswith("rss:"))

    return {
        "sources": [
            {
                "name": "NewsAPI",
                "type": "api",
                "status": "active" if settings.NEWS_API_KEY else "inactive — no API key",
                "requires_key": True,
                "key_env_var": "NEWS_API_KEY",
                "articles_in_db": newsapi_count,
            },
            {
                "name": "RSS Feeds",
                "type": "rss",
                "status": "active",
                "requires_key": False,
                "feeds": _DEFAULT_FEEDS,
                "articles_in_db": rss_count,
            },
        ],
        "total_articles_in_db": newsapi_count + rss_count,
    }


# ---------------------------------------------------------------------------
# GET /news/articles — recent articles with associated scores
# ---------------------------------------------------------------------------

def _format_score(s: SentimentScore | None) -> dict | None:
    if s is None:
        return None
    return {
        "score_id": str(s.id),
        "score": s.score,
        "sentiment_direction": s.sentiment_direction,
        "affected_tickers": s.affected_tickers,
        "confidence": s.confidence,
        "justification": s.justification,
        "scored_at": s.scored_at,
    }


@router.get("/articles")
async def get_articles(
    limit: int = Query(default=20, ge=1, le=100),
    source: Optional[str] = Query(default=None, description="Filter by source string (partial match)"),
    hours: int = Query(default=24, ge=1, le=720, description="Lookback window in hours"),
    db: AsyncSession = Depends(get_db),
):
    """Return recent articles with their sentiment scores."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    article_query = (
        select(Article)
        .where(Article.fetched_at >= cutoff)
        .order_by(Article.fetched_at.desc())
        .limit(limit)
    )
    if source:
        article_query = article_query.where(Article.source.ilike(f"%{source}%"))

    article_result = await db.execute(article_query)
    articles = article_result.scalars().all()

    if not articles:
        return []

    # Batch-load latest score per article
    article_ids = [a.id for a in articles]
    scores_result = await db.execute(
        select(SentimentScore)
        .where(SentimentScore.article_id.in_(article_ids))
        .order_by(SentimentScore.scored_at.desc())
    )
    scores_by_article: dict = {}
    for s in scores_result.scalars().all():
        if s.article_id not in scores_by_article:
            scores_by_article[s.article_id] = s

    return [
        {
            "article_id": str(a.id),
            "title": a.title,
            "url": a.url,
            "author": a.author,
            "source": a.source,
            "published_at": a.published_at,
            "fetched_at": a.fetched_at,
            "score": _format_score(scores_by_article.get(a.id)),
        }
        for a in articles
    ]
