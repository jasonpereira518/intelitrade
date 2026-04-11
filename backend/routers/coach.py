"""
AI Coach endpoints.

POST   /coach/chat               — send a message, get a CoachResponse
GET    /coach/history            — conversation history for a user
DELETE /coach/history            — clear conversation history
GET    /coach/suggested-questions — starter questions based on user's data
"""
import logging

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.coach.chat import CoachResponse, coach_chat

logger = logging.getLogger(__name__)

router = APIRouter(tags=["coach"])


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    user_id: str
    message: str


# ---------------------------------------------------------------------------
# POST /coach/chat
# ---------------------------------------------------------------------------

@router.post("/chat", response_model=CoachResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    """Send a message to the AI coach and receive a context-aware response."""
    return await coach_chat.chat(db, request.user_id, request.message)


# ---------------------------------------------------------------------------
# GET /coach/history
# ---------------------------------------------------------------------------

@router.get("/history")
async def get_history(
    user_id: str = Query(..., description="User identifier"),
):
    """Return the full conversation history for a user."""
    history = coach_chat.get_history(user_id)
    return {
        "user_id": user_id,
        "message_count": len(history),
        "history": history,
    }


# ---------------------------------------------------------------------------
# DELETE /coach/history
# ---------------------------------------------------------------------------

@router.delete("/history")
async def clear_history(
    user_id: str = Query(..., description="User identifier"),
):
    """Clear all conversation history for a user (fresh start)."""
    coach_chat.clear(user_id)
    return {"user_id": user_id, "cleared": True}


# ---------------------------------------------------------------------------
# GET /coach/suggested-questions
# ---------------------------------------------------------------------------

@router.get("/suggested-questions")
async def get_suggested_questions(
    user_id: str = Query(..., description="User identifier"),
    db: AsyncSession = Depends(get_db),
):
    """
    Return 3-5 contextual starter questions based on the user's current
    portfolio state, recent alerts, and impact analysis.
    """
    from datetime import timedelta, timezone
    from datetime import datetime

    from sqlalchemy import desc, select

    from config import settings
    from models.db_models import Alert
    from services.broker.portfolio_sync import (
        _to_uuid,
        get_portfolio_tickers,
        sync_portfolio,
    )
    from services.portfolio_impact import analyze_portfolio_impact

    questions: list[str] = []
    user_uuid = _to_uuid(user_id)

    # Check for portfolio
    tickers = await get_portfolio_tickers(db, user_id)
    if not tickers and settings.ENVIRONMENT == "development" and not settings.PLAID_CLIENT_ID:
        await sync_portfolio(db, user_id, "dev-mock")
        tickers = await get_portfolio_tickers(db, user_id)

    if tickers:
        questions.append("How is my portfolio affected by today's news?")
    else:
        questions.append("How do I connect my portfolio to get personalised insights?")

    # Check for high-urgency alerts
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        alert_result = await db.execute(
            select(Alert)
            .where(Alert.user_id == user_uuid)
            .where(Alert.triggered_at >= cutoff)
            .order_by(desc(Alert.triggered_at))
            .limit(1)
        )
        recent_alert = alert_result.scalar_one_or_none()
        if recent_alert:
            # Find which ticker the alert is about
            from sqlalchemy import select as sel
            from models.db_models import SentimentScore
            score_res = await db.execute(
                sel(SentimentScore.affected_tickers).where(
                    SentimentScore.id == recent_alert.score_id
                )
            )
            tickers_for_alert = score_res.scalar_one_or_none() or []
            if tickers_for_alert:
                questions.append(f"What's happening with {tickers_for_alert[0]} right now?")
    except Exception:
        pass

    # Check for hedging suggestions
    try:
        report = await analyze_portfolio_impact(db, user_id)
        if report.hedging_suggestions:
            questions.append("What are my hedging options?")
        if report.positions:
            at_risk = [p for p in report.positions if p.urgency in ("critical", "high")]
            if at_risk:
                questions.append(f"Why is {at_risk[0].ticker} flagged as {at_risk[0].urgency} urgency?")
    except Exception:
        pass

    # Always include these two
    questions.append("Give me a market sentiment overview")
    questions.append("Which of my positions has the most risk right now?")

    # Deduplicate while preserving order, cap at 5
    seen: set[str] = set()
    unique_questions: list[str] = []
    for q in questions:
        if q not in seen:
            seen.add(q)
            unique_questions.append(q)
        if len(unique_questions) == 5:
            break

    return {
        "user_id": user_id,
        "has_portfolio": bool(tickers),
        "questions": unique_questions,
    }
