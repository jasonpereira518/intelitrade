"""
Portfolio endpoints.

POST /portfolio/link/token    — generate Plaid Link token for frontend
POST /portfolio/link/exchange — exchange public_token, sync holdings
POST /portfolio/sync          — manual re-sync
GET  /portfolio/holdings      — current positions
GET  /portfolio/exposure      — positions cross-referenced against live sentiment
"""
import logging
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from models.db_models import Article, PortfolioPosition, SentimentScore
from services.broker.plaid_client import plaid_client
from services.broker.portfolio_sync import (
    _to_uuid,
    get_access_token,
    get_portfolio_tickers,
    get_user_portfolio,
    store_access_token,
    sync_portfolio,
)
from services.scoring import compute_composite_score

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/portfolio", tags=["portfolio"])

_URGENCY_ORDER = {"critical": 0, "high": 1, "moderate": 2, "low": 3}


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class LinkTokenRequest(BaseModel):
    user_id: str


class ExchangeTokenRequest(BaseModel):
    user_id: str
    public_token: str


class SyncRequest(BaseModel):
    user_id: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _recency_hours(dt: datetime) -> float:
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return max(0.0, (now - dt).total_seconds() / 3600)


def _urgency_from_score(final_score: float) -> str:
    if final_score >= 80:
        return "critical"
    elif final_score >= 60:
        return "high"
    elif final_score >= 40:
        return "moderate"
    return "low"


# ---------------------------------------------------------------------------
# POST /portfolio/link/token
# ---------------------------------------------------------------------------

@router.post("/link/token")
async def create_link_token(request: LinkTokenRequest):
    """Generate a Plaid Link token for the frontend to open the Link modal."""
    token = await plaid_client.create_link_token(request.user_id)
    if not token:
        raise HTTPException(
            status_code=503, detail="Could not create Plaid Link token"
        )
    return {"link_token": token}


# ---------------------------------------------------------------------------
# POST /portfolio/link/exchange
# ---------------------------------------------------------------------------

@router.post("/link/exchange")
async def exchange_link_token(
    request: ExchangeTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Exchange the one-time public_token returned by Plaid Link, obtain a
    persistent access_token, immediately sync holdings, and return a summary.
    """
    access_token = await plaid_client.exchange_public_token(request.public_token)
    if not access_token:
        raise HTTPException(
            status_code=503, detail="Could not exchange Plaid public token"
        )

    store_access_token(request.user_id, access_token)

    summary = await sync_portfolio(db, request.user_id, access_token)

    return {
        "success": True,
        "positions_synced": summary["positions_synced"],
        "total_value": summary["total_value"],
    }


# ---------------------------------------------------------------------------
# POST /portfolio/sync
# ---------------------------------------------------------------------------

@router.post("/sync")
async def manual_sync(
    request: SyncRequest,
    db: AsyncSession = Depends(get_db),
):
    """Manually re-sync portfolio holdings from the broker."""
    access_token = get_access_token(request.user_id)

    # Dev-mode fallback: no token needed when Plaid uses mock data
    if not access_token:
        if settings.ENVIRONMENT == "development" and not settings.PLAID_CLIENT_ID:
            access_token = "dev-mock"
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "No access token found for this user. "
                    "Complete Plaid Link first via POST /portfolio/link/exchange."
                ),
            )

    return await sync_portfolio(db, request.user_id, access_token)


# ---------------------------------------------------------------------------
# GET /portfolio/holdings
# ---------------------------------------------------------------------------

@router.get("/holdings")
async def get_holdings(
    user_id: str = Query(..., description="User identifier"),
    db: AsyncSession = Depends(get_db),
):
    """Return current active portfolio positions for a user."""
    positions = await get_user_portfolio(db, user_id)

    # Dev-mode auto-seed: populate mock portfolio on first access
    if not positions and settings.ENVIRONMENT == "development" and not settings.PLAID_CLIENT_ID:
        logger.info(f"Dev mode: auto-seeding mock portfolio for user={user_id}")
        await sync_portfolio(db, user_id, "dev-mock")
        positions = await get_user_portfolio(db, user_id)

    return positions


# ---------------------------------------------------------------------------
# GET /portfolio/exposure
# ---------------------------------------------------------------------------

@router.get("/exposure")
async def get_portfolio_exposure(
    user_id: str = Query(..., description="User identifier"),
    db: AsyncSession = Depends(get_db),
):
    """
    Cross-reference each portfolio position against recent sentiment signals.
    Returns positions sorted by urgency (critical first), showing how exposed
    the user's holdings are to current market news and social sentiment.
    """
    # Ensure the portfolio is populated in dev mode
    tickers = await get_portfolio_tickers(db, user_id)
    if not tickers and settings.ENVIRONMENT == "development" and not settings.PLAID_CLIENT_ID:
        await sync_portfolio(db, user_id, "dev-mock")
        tickers = await get_portfolio_tickers(db, user_id)

    if not tickers:
        return []

    # Fetch all positions for value calculation
    result = await db.execute(
        select(PortfolioPosition).where(
            PortfolioPosition.user_id == _to_uuid(user_id),
            PortfolioPosition.shares > 0,
        )
    )
    positions_by_ticker = {p.ticker: p for p in result.scalars().all()}

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    exposures: list[dict] = []

    for ticker in tickers:
        pos = positions_by_ticker.get(ticker)
        total_value = (
            round((pos.shares or 0) * (pos.current_price or 0), 2) if pos else 0.0
        )

        # Find recent sentiment scores for this ticker
        scores_result = await db.execute(
            select(SentimentScore, Article.published_at)
            .join(Article, SentimentScore.article_id == Article.id)
            .where(
                SentimentScore.affected_tickers.contains([ticker]),
                SentimentScore.scored_at >= cutoff,
            )
            .order_by(SentimentScore.scored_at.desc())
            .limit(10)
        )
        score_rows = scores_result.all()

        if not score_rows:
            exposures.append(
                {
                    "ticker": ticker,
                    "shares": pos.shares if pos else 0,
                    "value": total_value,
                    "avg_sentiment_score": 0.0,
                    "sentiment_direction": "neutral",
                    "signal_count": 0,
                    "urgency": "low",
                }
            )
            continue

        composite_scores: list[float] = []
        directions: list[str] = []

        for score, pub_at in score_rows:
            event_type = (score.raw_response or {}).get("event_type", "other")
            recency = _recency_hours(pub_at or score.scored_at)
            composite = compute_composite_score(
                significance_score=score.score,
                sentiment_direction=score.sentiment_direction,
                confidence=score.confidence or 0.5,
                event_type=event_type,
                recency_hours=recency,
            )
            composite_scores.append(composite.final_score)
            directions.append(score.sentiment_direction)

        avg_score = sum(composite_scores) / len(composite_scores)
        dominant_direction = max(set(directions), key=directions.count)

        exposures.append(
            {
                "ticker": ticker,
                "shares": pos.shares if pos else 0,
                "value": total_value,
                "avg_sentiment_score": round(avg_score, 2),
                "sentiment_direction": dominant_direction,
                "signal_count": len(score_rows),
                "urgency": _urgency_from_score(avg_score),
            }
        )

    # Sort: critical → high → moderate → low, then by score descending within band
    exposures.sort(
        key=lambda x: (
            _URGENCY_ORDER.get(x["urgency"], 4),
            -x["avg_sentiment_score"],
        )
    )
    return exposures
