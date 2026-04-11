"""
Alert management endpoints.

POST /alerts/check       — manually trigger alert check for a user
GET  /alerts/history     — alert history for a user
PUT  /alerts/preferences — update alert preferences (in-memory)
"""
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.db_models import Alert, SentimentScore
from services.notifications.dispatcher import (
    check_and_send_alerts,
    get_preferences,
    set_preferences,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["alerts"])


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------

class AlertCheckRequest(BaseModel):
    user_id: str
    phone: Optional[str] = None
    email: Optional[str] = None


class AlertPreferencesRequest(BaseModel):
    user_id: str
    alert_threshold: Optional[str] = None
    channels: Optional[list[str]] = None
    quiet_hours_start: Optional[int] = None
    quiet_hours_end: Optional[int] = None
    cooldown_minutes: Optional[int] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _uuid_from_str(user_id: str) -> uuid.UUID:
    """Convert string user_id to UUID (same logic as portfolio_sync._to_uuid)."""
    try:
        return uuid.UUID(user_id)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_DNS, user_id)


# ---------------------------------------------------------------------------
# POST /alerts/check
# ---------------------------------------------------------------------------

@router.post("/check")
async def trigger_alert_check(
    request: AlertCheckRequest,
    db: AsyncSession = Depends(get_db),
):
    """Manually trigger an alert check for a user with optional contact details."""
    user_prefs: dict = {}
    if request.phone is not None:
        user_prefs["phone"] = request.phone
    if request.email is not None:
        user_prefs["email"] = request.email

    summary = await check_and_send_alerts(db, request.user_id, user_prefs or None)
    return {"user_id": request.user_id, **summary}


# ---------------------------------------------------------------------------
# GET /alerts/history
# ---------------------------------------------------------------------------

@router.get("/history")
async def get_alert_history(
    user_id: str = Query(..., description="User identifier"),
    limit: int = Query(50, ge=1, le=200),
    status: Optional[str] = Query(None, description="Filter by status: sent, failed, queued"),
    db: AsyncSession = Depends(get_db),
):
    """Return alert history for a user, newest first."""
    user_uuid = _uuid_from_str(user_id)

    query = (
        select(
            Alert.id,
            Alert.alert_type,
            Alert.triggered_at,
            Alert.delivered_at,
            Alert.message,
            Alert.status,
            SentimentScore.affected_tickers,
            SentimentScore.sentiment_direction,
            SentimentScore.score,
        )
        .join(SentimentScore, Alert.score_id == SentimentScore.id)
        .where(Alert.user_id == user_uuid)
        .order_by(desc(Alert.triggered_at))
        .limit(limit)
    )

    if status:
        query = query.where(Alert.status == status)

    result = await db.execute(query)
    rows = result.all()

    return {
        "user_id": user_id,
        "count": len(rows),
        "alerts": [
            {
                "id": str(row.id),
                "alert_type": row.alert_type,
                "triggered_at": row.triggered_at.isoformat() if row.triggered_at else None,
                "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
                "status": row.status,
                "tickers": row.affected_tickers or [],
                "sentiment_direction": row.sentiment_direction,
                "score": row.score,
                "message_preview": (row.message or "")[:120],
            }
            for row in rows
        ],
    }


# ---------------------------------------------------------------------------
# PUT /alerts/preferences
# ---------------------------------------------------------------------------

@router.put("/preferences")
async def update_alert_preferences(request: AlertPreferencesRequest):
    """Update in-memory alert preferences for a user."""
    update_dict = {
        k: v
        for k, v in {
            "alert_threshold": request.alert_threshold,
            "channels": request.channels,
            "quiet_hours_start": request.quiet_hours_start,
            "quiet_hours_end": request.quiet_hours_end,
            "cooldown_minutes": request.cooldown_minutes,
        }.items()
        if v is not None
    }
    prefs = set_preferences(request.user_id, update_dict)
    return {"user_id": request.user_id, "preferences": prefs}
