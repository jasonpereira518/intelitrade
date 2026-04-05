"""
Social signal processing pipeline.

Fetches recent Twitter/X posts, computes virality and reply sentiment,
persists to social_signals, and recomputes composite scores for any
articles that are linked to the new signals.
"""
import logging
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.db_models import Article, SentimentScore, SocialSignal
from services.scoring import compute_composite_score
from services.social.twitter import twitter_client
from services.social.virality import compute_virality_score

logger = logging.getLogger(__name__)

_CASHTAG_RE = re.compile(r"\$([A-Z]{1,5})\b")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _extract_tickers(content: str) -> list[str]:
    return list(set(_CASHTAG_RE.findall(content)))


def _post_age_hours(created_at: datetime) -> float:
    now = datetime.now(timezone.utc)
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    return max(0.0, (now - created_at).total_seconds() / 3600)


async def _signal_exists(db: AsyncSession, post_id: str) -> bool:
    result = await db.execute(
        select(SocialSignal.id).where(SocialSignal.post_id == post_id).limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _find_article_for_tickers(
    db: AsyncSession, tickers: list[str]
) -> Article | None:
    """Return the most recently scored article whose affected_tickers overlaps tickers."""
    if not tickers:
        return None
    try:
        result = await db.execute(
            select(Article)
            .join(SentimentScore, SentimentScore.article_id == Article.id)
            .where(SentimentScore.affected_tickers.overlap(tickers))
            .order_by(SentimentScore.scored_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()
    except Exception as exc:
        logger.warning(f"Ticker article lookup failed: {exc}")
        return None


async def _recompute_article_score(
    db: AsyncSession, article_id: uuid.UUID
) -> bool:
    """
    Average all social signals for an article, recompute the composite score,
    and store the result back in SentimentScore.raw_response["social_composite"].
    Returns True if a score was updated.
    """
    signals_result = await db.execute(
        select(SocialSignal).where(SocialSignal.article_id == article_id)
    )
    signals = signals_result.scalars().all()
    if not signals:
        return False

    avg_virality = sum(s.virality_score for s in signals) / len(signals)
    sentiment_vals = [
        s.comment_sentiment_avg
        for s in signals
        if s.comment_sentiment_avg is not None
    ]
    avg_comment_sentiment = (
        sum(sentiment_vals) / len(sentiment_vals) if sentiment_vals else 0.0
    )

    score_result = await db.execute(
        select(SentimentScore)
        .where(SentimentScore.article_id == article_id)
        .order_by(SentimentScore.scored_at.desc())
        .limit(1)
    )
    score = score_result.scalar_one_or_none()
    if score is None:
        return False

    event_type = (score.raw_response or {}).get("event_type", "other")
    composite = compute_composite_score(
        significance_score=score.score,
        sentiment_direction=score.sentiment_direction,
        confidence=score.confidence or 0.5,
        event_type=event_type,
        social_virality=avg_virality,
        social_comment_sentiment=avg_comment_sentiment,
    )

    # Persist the recomputed composite inside raw_response (no schema change needed)
    score.raw_response = {
        **(score.raw_response or {}),
        "social_composite": composite.model_dump(),
        "social_virality_avg": round(avg_virality, 4),
        "social_comment_sentiment_avg": round(avg_comment_sentiment, 4),
        "social_signal_count": len(signals),
    }
    await db.commit()
    logger.info(
        f"Recomputed composite for article {article_id}: "
        f"final={composite.final_score} urgency={composite.urgency} "
        f"(virality={avg_virality:.3f}, sentiment={avg_comment_sentiment:.3f})"
    )
    return True


# ---------------------------------------------------------------------------
# Main pipeline entry point
# ---------------------------------------------------------------------------

async def process_social_signals(db: AsyncSession) -> dict:
    """
    Fetch Twitter/X posts → compute virality → fetch reply sentiment for
    high-engagement posts → persist signals → recompute linked article scores.

    Returns a summary dict.
    """
    posts = await twitter_client.search_recent_posts()

    posts_fetched = len(posts)
    new_signals = 0
    linked_to_articles = 0
    scores_updated = 0
    errors: list[str] = []

    for post in posts:
        post_id = post["post_id"]
        content = post.get("content", "")

        try:
            # 1. Dedup
            if await _signal_exists(db, post_id):
                continue

            # 2. Virality score
            created_at: datetime = post.get("created_at", datetime.now(timezone.utc))
            age = _post_age_hours(created_at)
            virality = compute_virality_score(
                likes=post.get("likes", 0),
                reposts=post.get("reposts", 0),
                replies=post.get("replies", 0),
                views=post.get("views") or 0,
                author_followers=post.get("author_followers", 0),
                post_age_hours=age,
            )

            # 3. Reply sentiment — only for posts worth the API cost
            comment_sentiment: float | None = None
            if virality > 0.3:
                comment_sentiment = await twitter_client.get_reply_sentiments(
                    conversation_id=post.get("conversation_id", post_id),
                    max_replies=20,
                )

            # 4. Match to an existing article via cashtags
            tickers = _extract_tickers(content)
            matched_article = await _find_article_for_tickers(db, tickers)
            article_id = matched_article.id if matched_article else None

            if matched_article:
                linked_to_articles += 1

            # 5. Persist social signal
            signal = SocialSignal(
                article_id=article_id,
                platform="twitter",
                post_id=post_id,
                author_handle=post.get("author_handle", "unknown"),
                author_followers=post.get("author_followers", 0),
                content=content,
                likes=post.get("likes", 0),
                reposts=post.get("reposts", 0),
                replies=post.get("replies", 0),
                views=post.get("views"),
                virality_score=virality,
                comment_sentiment_avg=comment_sentiment,
                fetched_at=datetime.now(timezone.utc),
                metadata_json={"tickers_extracted": tickers},
            )
            db.add(signal)
            await db.flush()
            new_signals += 1

            # 6. Recompute article composite score if linked
            if article_id is not None:
                updated = await _recompute_article_score(db, article_id)
                if updated:
                    scores_updated += 1
            else:
                await db.commit()

        except Exception as exc:
            errors.append(f"post {post_id}: {exc}")
            logger.error(f"Failed to process post {post_id}: {exc}")
            try:
                await db.rollback()
            except Exception:
                pass

    summary = {
        "posts_fetched": posts_fetched,
        "new_signals": new_signals,
        "linked_to_articles": linked_to_articles,
        "scores_updated": scores_updated,
        "errors": errors,
    }
    logger.info(
        f"Social cycle — fetched={posts_fetched}, new={new_signals}, "
        f"linked={linked_to_articles}, scores_updated={scores_updated}, "
        f"errors={len(errors)}"
    )
    return summary
