from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.db_models import Article, SocialSignal
from services.social import process_social_signals

router = APIRouter(prefix="/social", tags=["social"])


# ---------------------------------------------------------------------------
# POST /social/fetch — manually trigger social signal processing
# ---------------------------------------------------------------------------

@router.post("/fetch")
async def fetch_social_signals(db: AsyncSession = Depends(get_db)):
    """Manually trigger one social signal processing cycle."""
    summary = await process_social_signals(db)
    return summary


# ---------------------------------------------------------------------------
# GET /social/signals
# ---------------------------------------------------------------------------

@router.get("/signals")
async def get_signals(
    limit: int = Query(default=20, ge=1, le=100),
    min_virality: Optional[float] = Query(
        default=None, ge=0.0, le=1.0, description="Minimum virality score"
    ),
    platform: Optional[str] = Query(default=None, description="e.g. twitter"),
    db: AsyncSession = Depends(get_db),
):
    """Return recent social signals with linked article titles where available."""
    query = (
        select(SocialSignal, Article.title)
        .outerjoin(Article, SocialSignal.article_id == Article.id)
        .order_by(SocialSignal.fetched_at.desc())
        .limit(limit)
    )

    if min_virality is not None:
        query = query.where(SocialSignal.virality_score >= min_virality)
    if platform:
        query = query.where(SocialSignal.platform == platform)

    result = await db.execute(query)
    rows = result.all()

    return [
        {
            "signal_id": str(signal.id),
            "platform": signal.platform,
            "post_id": signal.post_id,
            "author_handle": signal.author_handle,
            "author_followers": signal.author_followers,
            "content": signal.content,
            "likes": signal.likes,
            "reposts": signal.reposts,
            "replies": signal.replies,
            "views": signal.views,
            "virality_score": signal.virality_score,
            "comment_sentiment_avg": signal.comment_sentiment_avg,
            "fetched_at": signal.fetched_at,
            "article_id": str(signal.article_id) if signal.article_id else None,
            "linked_article_title": title,
        }
        for signal, title in rows
    ]


# ---------------------------------------------------------------------------
# GET /social/signals/{signal_id}
# ---------------------------------------------------------------------------

@router.get("/signals/{signal_id}")
async def get_signal_detail(
    signal_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Return a single social signal with full metadata and linked article."""
    result = await db.execute(
        select(SocialSignal, Article)
        .outerjoin(Article, SocialSignal.article_id == Article.id)
        .where(SocialSignal.id == signal_id)
    )
    row = result.first()
    if row is None:
        raise HTTPException(status_code=404, detail="Signal not found")

    signal, article = row

    return {
        "signal_id": str(signal.id),
        "platform": signal.platform,
        "post_id": signal.post_id,
        "author_handle": signal.author_handle,
        "author_followers": signal.author_followers,
        "content": signal.content,
        "likes": signal.likes,
        "reposts": signal.reposts,
        "replies": signal.replies,
        "views": signal.views,
        "virality_score": signal.virality_score,
        "comment_sentiment_avg": signal.comment_sentiment_avg,
        "fetched_at": signal.fetched_at,
        "metadata_json": signal.metadata_json,
        "linked_article": {
            "article_id": str(article.id),
            "title": article.title,
            "url": article.url,
            "source": article.source,
            "published_at": article.published_at,
        }
        if article
        else None,
    }
