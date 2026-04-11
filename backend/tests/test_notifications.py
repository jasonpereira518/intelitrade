"""
Unit tests for the notification service.

Tests only pure, DB-free, network-free functions — no environment variables
required.
"""
import pytest

from services.notifications.sms import SMSNotifier
from services.notifications.email import EmailNotifier
from services.notifications.dispatcher import (
    DEFAULT_PREFERENCES,
    get_preferences,
    is_quiet_hours,
    meets_threshold,
    set_preferences,
)


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

def _make_sms() -> SMSNotifier:
    """Instantiate with None credentials — formatting still works."""
    return SMSNotifier(account_sid=None, auth_token=None, from_number=None)


def _make_email() -> EmailNotifier:
    return EmailNotifier(api_key=None, from_email="test@intelitrade.com")


def _position_dict(
    ticker="AAPL",
    direction="bearish",
    urgency="high",
    score=72.5,
    impact_pct=-0.025,
    action="hedge",
    headline="Apple warns of slower iPhone demand in Q4",
) -> dict:
    return {
        "ticker": ticker,
        "sentiment_direction": direction,
        "urgency": urgency,
        "avg_composite_score": score,
        "estimated_impact_pct": impact_pct,
        "estimated_impact_usd": -250.0,
        "action": action,
        "headline": headline,
    }


def _report_dict(positions=None, hedging=None) -> dict:
    return {
        "user_id": "test-user",
        "generated_at": "2024-01-15 10:30 UTC",
        "total_portfolio_value": 50000.0,
        "total_at_risk_value": 5000.0,
        "positions": positions or [_position_dict()],
        "hedging_suggestions": hedging or [],
    }


# ---------------------------------------------------------------------------
# SMS formatting
# ---------------------------------------------------------------------------

class TestSMSFormatAlertMessage:
    def test_under_320_chars(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict())
        assert len(msg) <= 320

    def test_under_320_chars_with_long_headline(self):
        sms = _make_sms()
        long_headline = "X" * 300
        msg = sms.format_alert_message(_position_dict(headline=long_headline))
        assert len(msg) <= 320

    def test_contains_ticker(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict(ticker="MSFT"))
        assert "MSFT" in msg

    def test_contains_direction(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict(direction="bullish"))
        assert "bullish" in msg

    def test_contains_urgency(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict(urgency="critical"))
        assert "CRITICAL" in msg

    def test_contains_action(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict(action="reduce"))
        assert "REDUCE" in msg

    def test_contains_score(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict(score=85.0))
        assert "85" in msg

    def test_contains_impact_pct(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict(impact_pct=-0.035))
        assert "%" in msg

    def test_contains_intelitrade_branding(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict())
        assert "INTELITRADE" in msg

    def test_contains_details_link(self):
        sms = _make_sms()
        msg = sms.format_alert_message(_position_dict())
        assert "intelitrade.com" in msg

    def test_missing_headline_defaults_to_na(self):
        sms = _make_sms()
        pos = _position_dict()
        del pos["headline"]
        msg = sms.format_alert_message(pos)
        assert "N/A" in msg


# ---------------------------------------------------------------------------
# Email formatting
# ---------------------------------------------------------------------------

class TestEmailFormatAlertEmail:
    def test_returns_tuple_of_two(self):
        notifier = _make_email()
        result = notifier.format_alert_email(_report_dict())
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_subject_is_non_empty_string(self):
        notifier = _make_email()
        subject, _ = notifier.format_alert_email(_report_dict())
        assert isinstance(subject, str)
        assert len(subject) > 0

    def test_subject_contains_urgency(self):
        notifier = _make_email()
        subject, _ = notifier.format_alert_email(
            _report_dict(positions=[_position_dict(urgency="critical")])
        )
        assert "CRITICAL" in subject

    def test_subject_contains_ticker(self):
        notifier = _make_email()
        subject, _ = notifier.format_alert_email(
            _report_dict(positions=[_position_dict(ticker="NVDA")])
        )
        assert "NVDA" in subject

    def test_subject_lists_multiple_tickers(self):
        notifier = _make_email()
        positions = [
            _position_dict(ticker="AAPL"),
            _position_dict(ticker="MSFT"),
        ]
        subject, _ = notifier.format_alert_email(_report_dict(positions=positions))
        assert "AAPL" in subject
        assert "MSFT" in subject

    def test_html_body_non_empty(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict())
        assert len(html) > 100

    def test_html_is_valid_structure(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict())
        assert "<html" in html
        assert "</html>" in html
        assert "<body" in html

    def test_html_contains_positions_table(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict())
        assert "<table" in html
        assert "AAPL" in html

    def test_html_contains_portfolio_value(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict())
        assert "50,000" in html or "50000" in html

    def test_html_contains_at_risk_value(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict())
        assert "5,000" in html or "5000" in html

    def test_html_contains_hedging_section_when_present(self):
        notifier = _make_email()
        hedging = [
            {
                "ticker": "AAPL",
                "hedge_ticker": "SQQQ",
                "hedge_type": "inverse_etf",
                "rationale": "Bearish signals detected",
                "urgency": "high",
            }
        ]
        _, html = notifier.format_alert_email(_report_dict(hedging=hedging))
        assert "Hedging Suggestions" in html
        assert "SQQQ" in html

    def test_html_no_hedging_section_when_empty(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict(hedging=[]))
        assert "Hedging Suggestions" not in html

    def test_html_contains_dashboard_link(self):
        notifier = _make_email()
        _, html = notifier.format_alert_email(_report_dict())
        assert "intelitrade.com" in html


# ---------------------------------------------------------------------------
# Quiet hours logic
# ---------------------------------------------------------------------------

class TestIsQuietHours:
    def test_quiet_at_11pm(self):
        assert is_quiet_hours(23, 22, 7) is True

    def test_quiet_at_midnight(self):
        assert is_quiet_hours(0, 22, 7) is True

    def test_quiet_at_3am(self):
        assert is_quiet_hours(3, 22, 7) is True

    def test_quiet_at_6am(self):
        assert is_quiet_hours(6, 22, 7) is True

    def test_not_quiet_at_7am(self):
        # end=7 means the window is [22, 7) — hour 7 is NOT quiet
        assert is_quiet_hours(7, 22, 7) is False

    def test_not_quiet_midday(self):
        assert is_quiet_hours(12, 22, 7) is False

    def test_not_quiet_at_10am(self):
        assert is_quiet_hours(10, 22, 7) is False

    def test_quiet_at_boundary_start(self):
        assert is_quiet_hours(22, 22, 7) is True

    def test_not_quiet_just_before_start(self):
        assert is_quiet_hours(21, 22, 7) is False

    def test_no_quiet_hours_when_start_equals_end(self):
        # If start == end, window is empty (no quiet hours)
        assert is_quiet_hours(10, 10, 10) is False

    def test_daytime_quiet_window_no_wrap(self):
        # Non-wrapping window: 9am–5pm quiet (unusual but valid)
        assert is_quiet_hours(12, 9, 17) is True
        assert is_quiet_hours(8, 9, 17) is False
        assert is_quiet_hours(17, 9, 17) is False


# ---------------------------------------------------------------------------
# Alert threshold filtering
# ---------------------------------------------------------------------------

class TestMeetsThreshold:
    def test_critical_meets_critical(self):
        assert meets_threshold("critical", "critical") is True

    def test_critical_meets_high(self):
        assert meets_threshold("critical", "high") is True

    def test_critical_meets_moderate(self):
        assert meets_threshold("critical", "moderate") is True

    def test_critical_meets_low(self):
        assert meets_threshold("critical", "low") is True

    def test_high_meets_high(self):
        assert meets_threshold("high", "high") is True

    def test_high_does_not_meet_critical(self):
        assert meets_threshold("high", "critical") is False

    def test_moderate_meets_moderate(self):
        assert meets_threshold("moderate", "moderate") is True

    def test_moderate_does_not_meet_high(self):
        assert meets_threshold("moderate", "high") is False

    def test_low_does_not_meet_moderate(self):
        assert meets_threshold("low", "moderate") is False

    def test_low_does_not_meet_high(self):
        assert meets_threshold("low", "high") is False

    def test_low_does_not_meet_critical(self):
        assert meets_threshold("low", "critical") is False

    def test_low_meets_low(self):
        assert meets_threshold("low", "low") is True

    def test_high_threshold_filters_moderate_and_low(self):
        qualifying = [
            u for u in ["critical", "high", "moderate", "low"]
            if meets_threshold(u, "high")
        ]
        assert qualifying == ["critical", "high"]


# ---------------------------------------------------------------------------
# Preferences store
# ---------------------------------------------------------------------------

class TestPreferencesStore:
    def setup_method(self):
        """Clear any state between tests by using unique user IDs."""
        self._counter = 0

    def _uid(self) -> str:
        self._counter += 1
        return f"test-prefs-user-{id(self)}-{self._counter}"

    def test_default_preferences_returned_for_unknown_user(self):
        prefs = get_preferences(self._uid())
        assert prefs["alert_threshold"] == DEFAULT_PREFERENCES["alert_threshold"]
        assert prefs["cooldown_minutes"] == DEFAULT_PREFERENCES["cooldown_minutes"]

    def test_set_preferences_returns_merged(self):
        uid = self._uid()
        result = set_preferences(uid, {"alert_threshold": "critical"})
        assert result["alert_threshold"] == "critical"
        # Other defaults should still be present
        assert result["cooldown_minutes"] == DEFAULT_PREFERENCES["cooldown_minutes"]

    def test_get_preferences_reflects_update(self):
        uid = self._uid()
        set_preferences(uid, {"cooldown_minutes": 30})
        prefs = get_preferences(uid)
        assert prefs["cooldown_minutes"] == 30

    def test_partial_update_preserves_other_keys(self):
        uid = self._uid()
        set_preferences(uid, {"phone": "+14155551234"})
        prefs = get_preferences(uid)
        assert prefs["phone"] == "+14155551234"
        assert prefs["alert_threshold"] == DEFAULT_PREFERENCES["alert_threshold"]

    def test_multiple_updates_accumulate(self):
        uid = self._uid()
        set_preferences(uid, {"alert_threshold": "critical"})
        set_preferences(uid, {"cooldown_minutes": 120})
        prefs = get_preferences(uid)
        assert prefs["alert_threshold"] == "critical"
        assert prefs["cooldown_minutes"] == 120

    def test_channels_list_updated(self):
        uid = self._uid()
        set_preferences(uid, {"channels": ["sms"]})
        assert get_preferences(uid)["channels"] == ["sms"]

    def test_different_users_are_independent(self):
        uid1, uid2 = self._uid(), self._uid()
        set_preferences(uid1, {"alert_threshold": "critical"})
        assert get_preferences(uid2)["alert_threshold"] == DEFAULT_PREFERENCES["alert_threshold"]
