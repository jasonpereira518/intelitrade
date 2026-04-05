from datetime import datetime
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.db_models import Article, SentimentScore
from services.article_processor import process_article
from services.scoring import compute_composite_score

router = APIRouter(prefix="/analyze", tags=["analyze"])


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------

class ArticleRequest(BaseModel):
    title: str
    body: str
    source: str
    source_id: str
    url: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# POST /analyze/article
# ---------------------------------------------------------------------------

@router.post("/article")
async def analyze_article_endpoint(
    request: ArticleRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Run the full pipeline on a single article:
    dedup → persist → LLM → composite score → persist → return result.
    """
    return await process_article(
        db=db,
        title=request.title,
        body=request.body,
        source=request.source,
        source_id=request.source_id,
        url=request.url,
        author=request.author,
        published_at=request.published_at,
    )


# ---------------------------------------------------------------------------
# GET /analyze/scores
# ---------------------------------------------------------------------------

@router.get("/scores")
async def get_scores(
    limit: int = Query(default=20, ge=1, le=100),
    ticker: Optional[str] = Query(default=None, description="Filter by affected ticker symbol"),
    min_score: Optional[int] = Query(default=None, ge=1, le=10, description="Minimum Gemini significance score (1-10)"),
    direction: Optional[str] = Query(default=None, description="bullish | bearish | neutral"),
    db: AsyncSession = Depends(get_db),
):
    """Return recent sentiment scores with their associated article titles."""
    query = (
        select(SentimentScore, Article.title, Article.published_at)
        .join(Article, SentimentScore.article_id == Article.id)
        .order_by(SentimentScore.scored_at.desc())
        .limit(limit)
    )

    if ticker:
        query = query.where(SentimentScore.affected_tickers.contains([ticker]))
    if min_score is not None:
        query = query.where(SentimentScore.score >= min_score)
    if direction:
        query = query.where(SentimentScore.sentiment_direction == direction)

    result = await db.execute(query)
    rows = result.all()

    return [
        {
            "score_id": str(score.id),
            "article_id": str(score.article_id),
            "article_title": title,
            "score": score.score,
            "sentiment_direction": score.sentiment_direction,
            "affected_tickers": score.affected_tickers,
            "confidence": score.confidence,
            "justification": score.justification,
            "model_version": score.model_version,
            "scored_at": score.scored_at,
        }
        for score, title, _ in rows
    ]


# ---------------------------------------------------------------------------
# GET /analyze/scores/{score_id}
# ---------------------------------------------------------------------------

@router.get("/scores/{score_id}")
async def get_score_detail(
    score_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Return a single score with full article body, raw LLM response, and composite score."""
    result = await db.execute(
        select(SentimentScore, Article)
        .join(Article, SentimentScore.article_id == Article.id)
        .where(SentimentScore.id == score_id)
    )
    row = result.first()
    if row is None:
        raise HTTPException(status_code=404, detail="Score not found")

    score, article = row

    event_type = (
        score.raw_response.get("event_type", "other") if score.raw_response else "other"
    )
    composite = compute_composite_score(
        significance_score=score.score,
        sentiment_direction=score.sentiment_direction,
        confidence=score.confidence or 0.5,
        event_type=event_type,
    )

    return {
        "score_id": str(score.id),
        "article_id": str(article.id),
        "article_title": article.title,
        "article_body": article.body,
        "article_url": article.url,
        "article_author": article.author,
        "article_published_at": article.published_at,
        "score": score.score,
        "sentiment_direction": score.sentiment_direction,
        "affected_tickers": score.affected_tickers,
        "confidence": score.confidence,
        "justification": score.justification,
        "model_version": score.model_version,
        "scored_at": score.scored_at,
        "raw_response": score.raw_response,
        "composite_score": composite.model_dump(),
    }
