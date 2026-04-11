"""
News ingestion orchestrator.

run_ingestion_cycle  — one fetch-score-persist pass (called by the router and scheduler)
run_scheduled_ingestion — loops forever as a FastAPI background task
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionLocal
from services.article_processor import process_article
from services.news_sources import fetch_all_news

logger = logging.getLogger(__name__)


async def run_ingestion_cycle(db: AsyncSession) -> dict:
    """
    Fetch news from all sources, run each article through the scoring pipeline,
    and return a summary dict.
    """
    articles = await fetch_all_news(db)

    total_fetched = len(articles)
    new_articles = 0
    already_seen = 0
    scored = 0
    high_urgency_count = 0
    errors: list[str] = []

    for article in articles:
        title = article.get("title", "")
        body = article.get("body", "")

        # Skip empty articles that slipped through
        if not title or not body:
            continue

        try:
            result = await process_article(
                db=db,
                title=title,
                body=body,
                source=article["source"],
                source_id=article["source_id"],
                url=article.get("url"),
                author=article.get("author"),
                published_at=article.get("published_at"),
                source_credibility=article.get("source_credibility", 0.7),
            )

            if result["cached"]:
                already_seen += 1
            else:
                new_articles += 1
                scored += 1

            if result.get("urgency") in ("critical", "high"):
                high_urgency_count += 1

        except Exception as exc:
            errors.append(f"{title[:60]}: {exc}")
            logger.error(f"Failed to process article '{title[:60]}': {exc}")
            # Roll back any half-open transaction before the next article
            try:
                await db.rollback()
            except Exception:
                pass

    summary = {
        "total_fetched": total_fetched,
        "new_articles": new_articles,
        "already_seen": already_seen,
        "scored": scored,
        "errors": errors,
        "high_urgency_count": high_urgency_count,
    }
    logger.info(
        f"Ingestion cycle complete — fetched={total_fetched}, "
        f"new={new_articles}, cached={already_seen}, "
        f"scored={scored}, high_urgency={high_urgency_count}, "
        f"errors={len(errors)}"
    )
    return summary


async def run_scheduled_ingestion(interval_minutes: int = 30) -> None:
    """
    Background task: run ingestion immediately on startup, then every
    interval_minutes. Manages its own DB sessions so it is independent
    of the per-request session lifecycle.
    """
    logger.info(
        f"Scheduled news ingestion started (interval={interval_minutes}min)"
    )
    while True:
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        try:
            async with AsyncSessionLocal() as db:
                summary = await run_ingestion_cycle(db)

            high = summary["high_urgency_count"]
            logger.info(
                f"[{ts}] Cycle done — scored={summary['scored']}, "
                f"new={summary['new_articles']}, "
                f"high_urgency={high}"
                + (f", CRITICAL/HIGH ALERTS: {high}" if high > 0 else "")
            )

            if high > 0:
                logger.info(f"Triggered alert check: {high} high-urgency articles found")
                try:
                    from services.notifications.dispatcher import check_and_send_alerts
                    async with AsyncSessionLocal() as alert_db:
                        await check_and_send_alerts(alert_db, "test-user")
                except Exception as alert_exc:
                    logger.warning(f"Alert check failed (non-fatal): {alert_exc}")
        except asyncio.CancelledError:
            logger.info("Scheduled ingestion task cancelled — shutting down")
            raise
        except Exception as exc:
            logger.error(f"[{ts}] Ingestion cycle failed unexpectedly: {exc}")

        await asyncio.sleep(interval_minutes * 60)
