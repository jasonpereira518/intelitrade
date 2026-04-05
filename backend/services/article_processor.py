from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.db_models import Article, SentimentScore
from services.llm import analyze_article
from services.scoring import compute_composite_score

_MODEL_VERSION = "gemini-2.0-flash"


def _recency_hours(published_at: datetime) -> float:
    now = datetime.now(timezone.utc)
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)
    return max(0.0, (now - published_at).total_seconds() / 3600)


async def process_article(
    db: AsyncSession,
    title: str,
    body: str,
    source: str,
    source_id: str,
    url: str | None = None,
    author: str | None = None,
    published_at: datetime | None = None,
    metadata: dict | None = None,
    source_credibility: float = 0.7,
) -> dict:
    """
    Full pipeline: dedup check → save article → LLM analysis →
    composite score → save score → return result dict.
    """
    # 1. Dedup: return existing score if this article was already processed
    existing_article = await _get_existing_article(db, source, source_id)
    if existing_article is not None:
        existing_score = await _get_latest_score(db, existing_article.id)
        if existing_score is not None:
            event_type = (
                existing_score.raw_response.get("event_type", "other")
                if existing_score.raw_response
                else "other"
            )
            composite = compute_composite_score(
                significance_score=existing_score.score,
                sentiment_direction=existing_score.sentiment_direction,
                confidence=existing_score.confidence or 0.5,
                event_type=event_type,
                recency_hours=_recency_hours(existing_article.published_at),
                source_credibility=source_credibility,
            )
            return {
                "article_id": str(existing_article.id),
                "sentiment_score_id": str(existing_score.id),
                "composite_score": composite.model_dump(),
                "llm_analysis": existing_score.raw_response,
                "urgency": composite.urgency,
                "cached": True,
            }

    # 2. Normalise published_at
    if published_at is None:
        published_at = datetime.now(timezone.utc)
    elif published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)

    # 3. Persist article
    article = Article(
        source=source,
        source_id=source_id,
        title=title,
        body=body,
        url=url,
        author=author,
        published_at=published_at,
        metadata_json=metadata,
    )
    db.add(article)
    await db.flush()  # populate article.id without committing

    # 4. LLM analysis
    llm_analysis = await analyze_article(title=title, body=body)

    # 5. Composite score
    composite = compute_composite_score(
        significance_score=llm_analysis["significance_score"],
        sentiment_direction=llm_analysis["sentiment_direction"],
        confidence=llm_analysis["confidence"],
        event_type=llm_analysis["event_type"],
        recency_hours=_recency_hours(published_at),
        source_credibility=source_credibility,
    )

    # 6. Persist sentiment score
    score_record = SentimentScore(
        article_id=article.id,
        score=llm_analysis["significance_score"],
        justification=llm_analysis["justification"],
        sentiment_direction=llm_analysis["sentiment_direction"],
        affected_tickers=llm_analysis["affected_tickers"],
        confidence=llm_analysis["confidence"],
        model_version=_MODEL_VERSION,
        raw_response=llm_analysis,
    )
    db.add(score_record)
    await db.commit()
    await db.refresh(score_record)

    return {
        "article_id": str(article.id),
        "sentiment_score_id": str(score_record.id),
        "composite_score": composite.model_dump(),
        "llm_analysis": llm_analysis,
        "urgency": composite.urgency,
        "cached": False,
    }


async def _get_existing_article(
    db: AsyncSession, source: str, source_id: str
) -> Article | None:
    result = await db.execute(
        select(Article).where(Article.source == source, Article.source_id == source_id)
    )
    return result.scalar_one_or_none()


async def _get_latest_score(
    db: AsyncSession, article_id
) -> SentimentScore | None:
    result = await db.execute(
        select(SentimentScore)
        .where(SentimentScore.article_id == article_id)
        .order_by(SentimentScore.scored_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()
