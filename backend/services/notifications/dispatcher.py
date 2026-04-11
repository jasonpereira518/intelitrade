"""
Alert dispatcher: ties together portfolio impact analysis, cooldown/quiet-hour
logic, and the SMS/email senders.

Pure helper functions are defined at module level so they can be unit-tested
without environment variables or a database.
"""
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# In-memory preferences store (until a user settings table is built)
# ---------------------------------------------------------------------------

_preferences: dict[str, dict] = {}

DEFAULT_PREFERENCES: dict = {
    "phone": None,
    "email": None,
    "alert_threshold": "high",      # minimum urgency: critical | high | moderate | low
    "channels": ["email", "sms"],
    "quiet_hours_start": 22,        # 10 pm
    "quiet_hours_end": 7,           # 7 am
    "cooldown_minutes": 60,
}


def get_preferences(user_id: str) -> dict:
    """Return merged preferences for a user (defaults filled in)."""
    return {**DEFAULT_PREFERENCES, **_preferences.get(user_id, {})}


def set_preferences(user_id: str, prefs: dict) -> dict:
    """Upsert preferences for a user and return the full merged result."""
    merged = {**get_preferences(user_id), **prefs}
    _preferences[user_id] = merged
    return merged


# ---------------------------------------------------------------------------
# Pure helper functions (testable without DB or env vars)
# ---------------------------------------------------------------------------

_URGENCY_LEVEL: dict[str, int] = {"critical": 0, "high": 1, "moderate": 2, "low": 3}


def meets_threshold(urgency: str, threshold: str) -> bool:
    """Return True if urgency is at or above the threshold (critical is highest)."""
    return _URGENCY_LEVEL.get(urgency, 4) <= _URGENCY_LEVEL.get(threshold, 4)


def is_quiet_hours(current_hour: int, start: int, end: int) -> bool:
    """
    Return True if current_hour falls within the quiet window [start, end).
    Handles wrap-around midnight (e.g., start=22, end=7).
    If start == end the window is considered empty (returns False).
    """
    if start == end:
        return False
    if start < end:
        return start <= current_hour < end
    else:  # wraps midnight
        return current_hour >= start or current_hour < end


# ---------------------------------------------------------------------------
# DB helpers (called inside async functions — lazy imports for test safety)
# ---------------------------------------------------------------------------

async def _get_latest_score_id_for_ticker(
    db: AsyncSession,
    ticker: str,
    cutoff: datetime,
) -> Optional[uuid.UUID]:
    """Return the most recent SentimentScore.id for a ticker within the window."""
    from sqlalchemy import select
    from models.db_models import SentimentScore

    result = await db.execute(
        select(SentimentScore.id)
        .where(SentimentScore.affected_tickers.contains([ticker]))
        .where(SentimentScore.scored_at >= cutoff)
        .order_by(SentimentScore.scored_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def _is_in_cooldown(
    db: AsyncSession,
    user_uuid: uuid.UUID,
    ticker: str,
    cooldown_minutes: int,
) -> bool:
    """
    Return True if an alert for this user+ticker was already sent or queued
    within the cooldown window.
    """
    from sqlalchemy import select
    from models.db_models import Alert, SentimentScore

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=cooldown_minutes)
    result = await db.execute(
        select(Alert.id)
        .join(SentimentScore, Alert.score_id == SentimentScore.id)
        .where(Alert.user_id == user_uuid)
        .where(Alert.triggered_at >= cutoff)
        .where(Alert.status.in_(["sent", "queued"]))
        .where(SentimentScore.affected_tickers.contains([ticker]))
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def _save_alert(
    db: AsyncSession,
    user_uuid: uuid.UUID,
    score_id: uuid.UUID,
    alert_type: str,
    message: str,
    status: str,
    delivered_at: Optional[datetime] = None,
) -> None:
    """Persist an Alert row and flush (caller manages commit)."""
    from models.db_models import Alert

    now = datetime.now(timezone.utc)
    alert = Alert(
        user_id=user_uuid,
        score_id=score_id,
        alert_type=alert_type,
        triggered_at=now,
        delivered_at=delivered_at,
        message=message,
        status=status,
    )
    db.add(alert)
    await db.flush()


# ---------------------------------------------------------------------------
# Main async entry points
# ---------------------------------------------------------------------------

async def check_and_send_alerts(
    db: AsyncSession,
    user_id: str,
    user_preferences: Optional[dict] = None,
) -> dict:
    """
    Run the full alert pipeline for a user.

    1. Analyze portfolio impact.
    2. Filter positions by urgency >= alert_threshold.
    3. For each qualifying position:
       a. Skip if in cooldown window.
       b. Queue (status='queued') if in quiet hours.
       c. Otherwise send via configured channels and persist.
    4. Return summary counts.
    """
    from services.portfolio_impact import analyze_portfolio_impact
    from services.notifications.sms import SMSNotifier
    from services.notifications.email import EmailNotifier
    from config import settings
    from services.broker.portfolio_sync import _to_uuid

    prefs = {**get_preferences(user_id), **(user_preferences or {})}
    threshold: str = prefs["alert_threshold"]
    channels: list[str] = prefs["channels"]
    phone: Optional[str] = prefs.get("phone")
    email_addr: Optional[str] = prefs.get("email")
    quiet_start: int = prefs["quiet_hours_start"]
    quiet_end: int = prefs["quiet_hours_end"]
    cooldown_minutes: int = prefs["cooldown_minutes"]

    user_uuid = _to_uuid(user_id)
    current_hour = datetime.now(timezone.utc).hour
    quiet = is_quiet_hours(current_hour, quiet_start, quiet_end)

    sms_notifier = SMSNotifier(
        account_sid=settings.TWILIO_ACCOUNT_SID,
        auth_token=settings.TWILIO_AUTH_TOKEN,
        from_number=getattr(settings, "TWILIO_FROM_NUMBER", None),
    )
    email_notifier = EmailNotifier(
        api_key=settings.SENDGRID_API_KEY,
        from_email=getattr(settings, "SENDGRID_FROM_EMAIL", "alerts@intelitrade.com"),
    )

    report = await analyze_portfolio_impact(db, user_id)
    cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)

    qualifying = [
        p for p in report.positions if meets_threshold(p.urgency, threshold)
    ]

    alerts_triggered = 0
    sms_sent = 0
    emails_sent = 0
    skipped_cooldown = 0
    queued_quiet_hours = 0

    for pos in qualifying:
        ticker = pos.ticker

        # -- Cooldown check --
        if await _is_in_cooldown(db, user_uuid, ticker, cooldown_minutes):
            skipped_cooldown += 1
            logger.debug(f"Cooldown active for {user_id}/{ticker} — skipping")
            continue

        alerts_triggered += 1

        # -- Find a score_id to link the alert to --
        score_id = await _get_latest_score_id_for_ticker(db, ticker, cutoff_24h)
        if score_id is None:
            logger.warning(f"No recent score found for {ticker} — cannot save alert")
            alerts_triggered -= 1
            continue

        pos_dict = pos.model_dump()

        # -- Quiet hours: queue instead of sending --
        if quiet:
            message = sms_notifier.format_alert_message(pos_dict)
            await _save_alert(db, user_uuid, score_id, "queued", message, "queued")
            queued_quiet_hours += 1
            logger.info(f"Quiet hours: alert for {ticker} queued (user={user_id})")
            continue

        delivered_at = datetime.now(timezone.utc)

        # -- SMS --
        if phone and "sms" in channels:
            message = sms_notifier.format_alert_message(pos_dict)
            result = await sms_notifier.send_sms(phone, message)
            if result["success"]:
                sms_sent += 1
            alert_type = "sms"
            status = "sent" if result["success"] else "failed"
            await _save_alert(db, user_uuid, score_id, alert_type, message, status, delivered_at)

        # -- Email --
        if email_addr and "email" in channels:
            # Build a mini-report for the email (just this position)
            mini_report = {
                **report.model_dump(),
                "positions": [pos_dict],
                "hedging_suggestions": [
                    h.model_dump()
                    for h in report.hedging_suggestions
                    if h.ticker == ticker
                ],
            }
            subject, html_body = email_notifier.format_alert_email(mini_report)
            result = await email_notifier.send_email(email_addr, subject, html_body)
            if result["success"]:
                emails_sent += 1
            alert_type = "email"
            status = "sent" if result["success"] else "failed"
            await _save_alert(db, user_uuid, score_id, alert_type, html_body[:500], status, delivered_at)

    try:
        await db.commit()
    except Exception as exc:
        logger.error(f"Failed to commit alert records: {exc}")
        await db.rollback()

    summary = {
        "alerts_triggered": alerts_triggered,
        "sms_sent": sms_sent,
        "emails_sent": emails_sent,
        "skipped_cooldown": skipped_cooldown,
        "queued_quiet_hours": queued_quiet_hours,
    }
    logger.info(f"Alert check for {user_id}: {summary}")
    return summary


async def process_queued_alerts(db: AsyncSession) -> dict:
    """
    Process alerts that were queued during quiet hours.

    Checks whether quiet hours have ended; if so, marks queued alerts as
    'sent'.  Actual re-delivery requires a user preferences lookup (not yet
    available without a settings table), so this pass updates the status and
    logs intent.  A future iteration with a user settings table can add real
    re-delivery.
    """
    from sqlalchemy import select, update
    from models.db_models import Alert

    now = datetime.now(timezone.utc)
    current_hour = now.hour

    result = await db.execute(
        select(Alert).where(Alert.status == "queued")
    )
    queued = result.scalars().all()

    processed = 0
    sent = 0
    still_queued = 0

    for alert in queued:
        # Use default quiet hours (22–7); a user settings table would refine this
        if not is_quiet_hours(current_hour, 22, 7):
            # Quiet hours have ended — mark as sent
            alert.status = "sent"
            alert.delivered_at = now
            db.add(alert)
            sent += 1
            processed += 1
            logger.info(f"Queued alert {alert.id} marked sent (quiet hours ended)")
        else:
            still_queued += 1

    if processed > 0:
        try:
            await db.commit()
        except Exception as exc:
            logger.error(f"Failed to commit queued alert updates: {exc}")
            await db.rollback()

    return {"processed": processed, "sent": sent, "still_queued": still_queued}
