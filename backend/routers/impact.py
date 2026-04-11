"""
Portfolio impact analysis endpoints.

GET /impact/report   — full PortfolioImpactReport for a user
GET /impact/alerts   — critical + high urgency positions only
GET /impact/hedging  — hedging suggestions (optional urgency filter)
"""
import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.portfolio_impact import analyze_portfolio_impact

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/impact", tags=["impact"])

_URGENCY_ORDER = {"critical": 0, "high": 1, "moderate": 2, "low": 3}


@router.get("/report")
async def get_impact_report(
    user_id: str = Query(..., description="User identifier"),
    db: AsyncSession = Depends(get_db),
):
    """Full portfolio impact report: all positions with scores, estimated P&L impact, and hedging suggestions."""
    report = await analyze_portfolio_impact(db, user_id)
    return report


@router.get("/alerts")
async def get_impact_alerts(
    user_id: str = Query(..., description="User identifier"),
    db: AsyncSession = Depends(get_db),
):
    """Return only critical and high urgency positions — suitable for alert delivery."""
    report = await analyze_portfolio_impact(db, user_id)
    alerts = [p for p in report.positions if p.urgency in ("critical", "high")]
    return {
        "user_id": user_id,
        "generated_at": report.generated_at,
        "alert_count": len(alerts),
        "total_at_risk_value": report.total_at_risk_value,
        "alerts": alerts,
    }


@router.get("/hedging")
async def get_hedging_suggestions(
    user_id: str = Query(..., description="User identifier"),
    urgency: str = Query(
        None,
        description="Filter suggestions by urgency: critical, high, moderate, low",
    ),
    db: AsyncSession = Depends(get_db),
):
    """Return hedging suggestions, optionally filtered by urgency level."""
    report = await analyze_portfolio_impact(db, user_id)
    suggestions = report.hedging_suggestions

    if urgency:
        urgency = urgency.lower()
        suggestions = [s for s in suggestions if s.urgency == urgency]

    return {
        "user_id": user_id,
        "generated_at": report.generated_at,
        "suggestion_count": len(suggestions),
        "suggestions": suggestions,
    }
