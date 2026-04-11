"""
SendGrid email notification sender.

EmailNotifier is intentionally credential-agnostic in __init__ so it can be
instantiated in tests without environment variables.
"""
import logging
from datetime import datetime, timezone
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

_SENDGRID_SEND_URL = "https://api.sendgrid.com/v3/mail/send"


class EmailNotifier:
    def __init__(
        self,
        api_key: Optional[str],
        from_email: str = "alerts@intelitrade.com",
    ) -> None:
        self.api_key = api_key
        self.from_email = from_email
        self._enabled = bool(api_key)
        if not self._enabled:
            logger.warning("SendGrid API key not set — email sending disabled")

    # ------------------------------------------------------------------
    # Formatting (pure — no credentials needed)
    # ------------------------------------------------------------------

    def format_alert_email(self, report: dict) -> tuple[str, str]:
        """
        Build (subject, html_body) for a portfolio impact report.

        report keys: user_id, total_portfolio_value, total_at_risk_value,
                     positions (list of PositionImpact dicts),
                     hedging_suggestions (list of HedgingSuggestion dicts),
                     generated_at.
        """
        positions = report.get("positions", [])
        hedging = report.get("hedging_suggestions", [])
        total_value = report.get("total_portfolio_value", 0)
        at_risk = report.get("total_at_risk_value", 0)
        generated_at = report.get("generated_at", datetime.now(timezone.utc))
        if isinstance(generated_at, str):
            generated_at_str = generated_at
        elif hasattr(generated_at, "strftime"):
            generated_at_str = generated_at.strftime("%Y-%m-%d %H:%M UTC")
        else:
            generated_at_str = str(generated_at)

        # Derive subject urgency from highest-urgency position
        _order = {"critical": 0, "high": 1, "moderate": 2, "low": 3}
        if positions:
            top_urgency = min(positions, key=lambda p: _order.get(p.get("urgency", "low"), 4))
            urgency_label = top_urgency.get("urgency", "").upper()
            tickers_label = ", ".join(p.get("ticker", "") for p in positions[:3])
            if len(positions) > 3:
                tickers_label += f" +{len(positions) - 3} more"
        else:
            urgency_label = "INFO"
            tickers_label = "portfolio"

        subject = f"\U0001f514 Intelitrade: {urgency_label} alert on {tickers_label}"

        # Build position rows
        position_rows = ""
        for pos in positions:
            ticker = pos.get("ticker", "")
            direction = pos.get("sentiment_direction", "neutral")
            score = pos.get("avg_composite_score", 0)
            impact_pct = pos.get("estimated_impact_pct", 0)
            impact_usd = pos.get("estimated_impact_usd", 0)
            action = pos.get("action", "hold")
            urgency = pos.get("urgency", "low")

            urgency_colors = {
                "critical": "#dc2626",
                "high": "#ea580c",
                "moderate": "#d97706",
                "low": "#16a34a",
            }
            color = urgency_colors.get(urgency, "#6b7280")
            impact_sign = "+" if impact_pct >= 0 else ""

            position_rows += f"""
            <tr style="border-bottom: 1px solid #e5e7eb;">
              <td style="padding: 10px 8px; font-weight: 600;">{ticker}</td>
              <td style="padding: 10px 8px;">{direction}</td>
              <td style="padding: 10px 8px;">{score:.0f}</td>
              <td style="padding: 10px 8px;">{impact_sign}{impact_pct * 100:.2f}% (${impact_usd:+.0f})</td>
              <td style="padding: 10px 8px;">
                <span style="background:{color}; color:#fff; padding:2px 8px; border-radius:4px; font-size:12px; text-transform:uppercase;">
                  {action}
                </span>
              </td>
            </tr>"""

        # Build hedging section
        hedging_html = ""
        if hedging:
            hedge_rows = ""
            for h in hedging:
                hedge_rows += f"""
                <tr style="border-bottom: 1px solid #e5e7eb;">
                  <td style="padding: 8px;">{h.get('ticker', '')}</td>
                  <td style="padding: 8px; font-weight: 600;">{h.get('hedge_ticker', '')}</td>
                  <td style="padding: 8px;">{h.get('hedge_type', '').replace('_', ' ').title()}</td>
                  <td style="padding: 8px; font-size: 13px; color: #6b7280;">{h.get('rationale', '')}</td>
                </tr>"""
            hedging_html = f"""
            <h2 style="font-size: 16px; color: #111827; margin: 24px 0 12px;">Hedging Suggestions</h2>
            <table style="width:100%; border-collapse: collapse; font-size: 14px;">
              <thead>
                <tr style="background: #f3f4f6; text-align: left;">
                  <th style="padding: 8px;">Position</th>
                  <th style="padding: 8px;">Hedge</th>
                  <th style="padding: 8px;">Type</th>
                  <th style="padding: 8px;">Rationale</th>
                </tr>
              </thead>
              <tbody>{hedge_rows}</tbody>
            </table>"""

        html_body = f"""<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="margin:0; padding:0; background:#f9fafb; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;">
  <div style="max-width: 640px; margin: 0 auto; padding: 24px 16px;">

    <!-- Header -->
    <div style="background: #111827; border-radius: 8px 8px 0 0; padding: 20px 24px;">
      <h1 style="margin: 0; color: #fff; font-size: 20px; font-weight: 700;">
        \U0001f4c8 Intelitrade Alert
      </h1>
      <p style="margin: 4px 0 0; color: #9ca3af; font-size: 13px;">{generated_at_str}</p>
    </div>

    <!-- Summary bar -->
    <div style="background: #1f2937; padding: 16px 24px; display: flex; gap: 24px;">
      <div style="color: #fff;">
        <div style="font-size: 11px; color: #9ca3af; text-transform: uppercase; letter-spacing: 0.05em;">Portfolio Value</div>
        <div style="font-size: 20px; font-weight: 700;">${total_value:,.0f}</div>
      </div>
      <div style="color: #ef4444; margin-left: 32px;">
        <div style="font-size: 11px; color: #9ca3af; text-transform: uppercase; letter-spacing: 0.05em;">At-Risk Value</div>
        <div style="font-size: 20px; font-weight: 700;">${at_risk:,.0f}</div>
      </div>
    </div>

    <!-- Positions table -->
    <div style="background: #fff; padding: 24px; border: 1px solid #e5e7eb; border-top: none;">
      <h2 style="font-size: 16px; color: #111827; margin: 0 0 12px;">Affected Positions</h2>
      <table style="width:100%; border-collapse: collapse; font-size: 14px;">
        <thead>
          <tr style="background: #f3f4f6; text-align: left;">
            <th style="padding: 10px 8px;">Ticker</th>
            <th style="padding: 10px 8px;">Direction</th>
            <th style="padding: 10px 8px;">Score</th>
            <th style="padding: 10px 8px;">Est. Impact</th>
            <th style="padding: 10px 8px;">Action</th>
          </tr>
        </thead>
        <tbody>{position_rows}</tbody>
      </table>
      {hedging_html}

      <!-- Footer -->
      <div style="margin-top: 32px; padding-top: 16px; border-top: 1px solid #e5e7eb; text-align: center;">
        <a href="https://app.intelitrade.com" style="display: inline-block; background: #2563eb; color: #fff; padding: 10px 24px; border-radius: 6px; text-decoration: none; font-weight: 600; font-size: 14px;">
          View Full Dashboard
        </a>
        <p style="margin: 16px 0 0; font-size: 12px; color: #9ca3af;">
          You received this alert because of your Intelitrade notification preferences.<br>
          &copy; Intelitrade. Not financial advice.
        </p>
      </div>
    </div>

  </div>
</body>
</html>"""

        return subject, html_body

    # ------------------------------------------------------------------
    # Sending
    # ------------------------------------------------------------------

    async def send_email(self, to_email: str, subject: str, html_body: str) -> dict:
        """
        Send an email via the SendGrid v3 Mail Send API.

        Returns: {success: bool, status_code: int | None, error: str | None}
        Never raises — errors are logged and returned as success=False.
        """
        if not self._enabled:
            logger.warning(f"Email skipped (no API key): to={to_email}")
            return {"success": False, "status_code": None, "error": "Email disabled — API key not set"}

        payload = {
            "personalizations": [{"to": [{"email": to_email}]}],
            "from": {"email": self.from_email},
            "subject": subject,
            "content": [{"type": "text/html", "value": html_body}],
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.post(
                    _SENDGRID_SEND_URL,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                )
                if response.status_code in (200, 202):
                    logger.info(f"Email sent to {to_email}: status={response.status_code}")
                    return {"success": True, "status_code": response.status_code, "error": None}
                else:
                    error_msg = response.text[:200]
                    logger.error(f"SendGrid error {response.status_code}: {error_msg}")
                    return {
                        "success": False,
                        "status_code": response.status_code,
                        "error": f"HTTP {response.status_code}: {error_msg}",
                    }
        except Exception as exc:
            logger.error(f"Email send failed: {exc}")
            return {"success": False, "status_code": None, "error": str(exc)}
