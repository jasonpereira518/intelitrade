"""
Twilio SMS notification sender.

SMSNotifier is intentionally credential-agnostic in __init__ so it can be
instantiated in tests without environment variables.  The module-level
singleton reads from config at import time; tests instantiate the class
directly with None credentials.
"""
import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)


class SMSNotifier:
    def __init__(
        self,
        account_sid: Optional[str],
        auth_token: Optional[str],
        from_number: Optional[str],
    ) -> None:
        self.account_sid = account_sid
        self.auth_token = auth_token
        self.from_number = from_number
        self._enabled = bool(account_sid and auth_token and from_number)
        if not self._enabled:
            logger.warning("Twilio credentials not fully set — SMS sending disabled")

    # ------------------------------------------------------------------
    # Formatting (pure — no credentials needed)
    # ------------------------------------------------------------------

    def format_alert_message(self, position_impact: dict) -> str:
        """
        Build a concise SMS alert string (target ≤ 320 chars).

        position_impact keys used: ticker, sentiment_direction, urgency,
        avg_composite_score, estimated_impact_pct, action.
        Optional: headline.
        """
        ticker = position_impact.get("ticker", "N/A")
        direction = position_impact.get("sentiment_direction", "neutral")
        urgency = position_impact.get("urgency", "low").upper()
        score = position_impact.get("avg_composite_score", 0)
        impact_pct = position_impact.get("estimated_impact_pct", 0)
        action = position_impact.get("action", "hold").upper()
        headline = position_impact.get("headline", "N/A")

        impact_str = f"{impact_pct * 100:+.2f}%"

        msg = (
            f"\u26a0\ufe0f INTELITRADE ALERT\n"
            f"{ticker}: {direction} signal ({urgency})\n"
            f"Score: {score:.0f}/100 | Est. impact: {impact_str}\n"
            f"Top headline: {headline}\n"
            f"Action: {action}\n"
            f"Details: app.intelitrade.com"
        )
        # Truncate headline if overall message exceeds 320 chars
        if len(msg) > 320:
            max_headline = 320 - (len(msg) - len(headline))
            headline = headline[: max(0, max_headline - 3)] + "..."
            msg = (
                f"\u26a0\ufe0f INTELITRADE ALERT\n"
                f"{ticker}: {direction} signal ({urgency})\n"
                f"Score: {score:.0f}/100 | Est. impact: {impact_str}\n"
                f"Top headline: {headline}\n"
                f"Action: {action}\n"
                f"Details: app.intelitrade.com"
            )
        return msg

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------

    async def send_sms(self, to_number: str, message: str) -> dict:
        """
        Send an SMS via the Twilio Messages API.

        Returns: {success: bool, sid: str | None, error: str | None}
        Never raises — errors are logged and returned as success=False.
        """
        if not self._enabled:
            logger.warning(f"SMS skipped (credentials not set): to={to_number}")
            return {"success": False, "sid": None, "error": "SMS disabled — credentials not set"}

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        payload = {
            "From": self.from_number,
            "To": to_number,
            "Body": message,
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    url,
                    data=payload,
                    auth=(self.account_sid, self.auth_token),
                )
                if response.status_code in (200, 201):
                    data = response.json()
                    logger.info(f"SMS sent to {to_number}: sid={data.get('sid')}")
                    return {"success": True, "sid": data.get("sid"), "error": None}
                else:
                    error_msg = response.text[:200]
                    logger.error(f"Twilio error {response.status_code}: {error_msg}")
                    return {"success": False, "sid": None, "error": f"HTTP {response.status_code}: {error_msg}"}
        except Exception as exc:
            logger.error(f"SMS send failed: {exc}")
            return {"success": False, "sid": None, "error": str(exc)}
