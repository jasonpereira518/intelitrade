"""
Unit tests for the AI coach service.

Tests only pure, DB-free, network-free functions — no environment variables
required.
"""
import pytest

from services.coach.retriever import (
    CoachContext,
    _MAX_CONTEXT_CHARS,
    format_context_for_prompt,
)
from services.coach.chat import (
    CoachChat,
    _extract_tickers,
    _generate_followups,
    _context_sections_used,
    _MAX_HISTORY,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _full_context(extra: str = "") -> CoachContext:
    """Build a CoachContext with all fields populated."""
    return CoachContext(
        portfolio_summary=(
            "Your portfolio (3 positions, total value $10,000):\n"
            "- AAPL: 50 shares @ $185 ($9,250) — Technology\n"
            "- NVDA: 10 shares @ $880 ($8,800) — Technology\n"
            "- JPM: 20 shares @ $195 ($3,900) — Financials"
        ),
        recent_alerts=(
            "Recent alerts:\n"
            "- [2h ago] NVDA: bearish, score 8/10, status=sent\n"
            "- [5h ago] AAPL: bullish, score 6/10, status=sent"
        ),
        relevant_articles=(
            "Relevant news:\n"
            "- [1h ago] 'Fed holds rates steady' — neutral, score 7/10, affects SPY, QQQ\n"
            "- [3h ago] 'NVDA misses earnings' — bearish, score 9/10, affects NVDA\n"
            + extra
        ),
        sentiment_overview=(
            "Sentiment overview:\n"
            "- AAPL: bullish (avg 62/100, 3 signals)\n"
            "- NVDA: bearish (avg 78/100, 5 signals)"
        ),
        impact_summary=(
            "Portfolio impact: estimated $2,500 at risk\n"
            "At risk: 2 positions (reduce/hedge recommended)\n"
            "Opportunity: 1 positions (accumulate signals)"
        ),
        hedging_suggestions=(
            "Active hedging suggestions:\n"
            "- NVDA (high): consider SQQQ [inverse etf] — NVDA faces bearish signals"
        ),
    )


# ---------------------------------------------------------------------------
# format_context_for_prompt
# ---------------------------------------------------------------------------

class TestFormatContextForPrompt:
    def test_all_section_headers_present(self):
        ctx = _full_context()
        result = format_context_for_prompt(ctx)
        assert "### PORTFOLIO" in result
        assert "### RECENT ALERTS" in result
        assert "### RELEVANT NEWS" in result
        assert "### SENTIMENT OVERVIEW" in result
        assert "### PORTFOLIO IMPACT" in result
        assert "### HEDGING SUGGESTIONS" in result

    def test_under_max_chars(self):
        ctx = _full_context()
        result = format_context_for_prompt(ctx)
        assert len(result) <= _MAX_CONTEXT_CHARS

    def test_truncation_when_articles_very_long(self):
        long_articles = "\n- ".join([f"Article {i}: " + "x" * 200 for i in range(60)])
        ctx = _full_context(extra=long_articles)
        result = format_context_for_prompt(ctx)
        assert len(result) <= _MAX_CONTEXT_CHARS

    def test_truncation_keeps_portfolio_section(self):
        """Portfolio section should survive truncation (it appears first)."""
        long_articles = "\n- ".join([f"Article {i}: " + "x" * 200 for i in range(60)])
        ctx = _full_context(extra=long_articles)
        result = format_context_for_prompt(ctx)
        assert "### PORTFOLIO" in result

    def test_empty_context_returns_empty_string(self):
        ctx = CoachContext()
        result = format_context_for_prompt(ctx)
        assert result == ""

    def test_partial_context_skips_empty_sections(self):
        ctx = CoachContext(
            portfolio_summary="Your portfolio: 2 positions",
            sentiment_overview="AAPL: bullish",
        )
        result = format_context_for_prompt(ctx)
        assert "### PORTFOLIO" in result
        assert "### SENTIMENT OVERVIEW" in result
        assert "### RECENT ALERTS" not in result
        assert "### RELEVANT NEWS" not in result

    def test_sections_separated_by_double_newline(self):
        ctx = CoachContext(
            portfolio_summary="portfolio text",
            impact_summary="impact text",
        )
        result = format_context_for_prompt(ctx)
        assert "\n\n" in result

    def test_content_appears_in_output(self):
        ctx = CoachContext(portfolio_summary="My special portfolio text")
        result = format_context_for_prompt(ctx)
        assert "My special portfolio text" in result


# ---------------------------------------------------------------------------
# CoachChat history management
# ---------------------------------------------------------------------------

class TestCoachChatHistory:
    def _chat(self) -> CoachChat:
        return CoachChat()

    def test_empty_history_for_new_user(self):
        chat = self._chat()
        assert chat.get_history("new-user") == []

    def test_add_message_stores_correctly(self):
        chat = self._chat()
        chat.add_message("u1", "user", "Hello")
        history = chat.get_history("u1")
        assert len(history) == 1
        assert history[0]["role"] == "user"
        assert history[0]["content"] == "Hello"

    def test_add_multiple_messages(self):
        chat = self._chat()
        chat.add_message("u1", "user", "Q1")
        chat.add_message("u1", "model", "A1")
        chat.add_message("u1", "user", "Q2")
        assert len(chat.get_history("u1")) == 3

    def test_25_messages_trim_to_20(self):
        chat = self._chat()
        for i in range(25):
            chat.add_message("u1", "user", f"message {i}")
        history = chat.get_history("u1")
        assert len(history) == _MAX_HISTORY

    def test_trim_removes_oldest_messages(self):
        chat = self._chat()
        for i in range(25):
            chat.add_message("u1", "user", f"message {i}")
        history = chat.get_history("u1")
        # Should have messages 5-24 (the last 20)
        assert history[0]["content"] == "message 5"
        assert history[-1]["content"] == "message 24"

    def test_exactly_max_history_messages_not_trimmed(self):
        chat = self._chat()
        for i in range(_MAX_HISTORY):
            chat.add_message("u1", "user", f"message {i}")
        assert len(chat.get_history("u1")) == _MAX_HISTORY

    def test_clear_removes_history(self):
        chat = self._chat()
        chat.add_message("u1", "user", "Hello")
        chat.clear("u1")
        assert chat.get_history("u1") == []

    def test_clear_nonexistent_user_does_not_raise(self):
        chat = self._chat()
        chat.clear("nonexistent-user")  # should not raise

    def test_different_users_have_independent_histories(self):
        chat = self._chat()
        chat.add_message("alice", "user", "Alice message")
        chat.add_message("bob", "user", "Bob message")
        assert len(chat.get_history("alice")) == 1
        assert len(chat.get_history("bob")) == 1
        assert chat.get_history("alice")[0]["content"] == "Alice message"
        assert chat.get_history("bob")[0]["content"] == "Bob message"

    def test_clear_only_affects_target_user(self):
        chat = self._chat()
        chat.add_message("alice", "user", "Alice message")
        chat.add_message("bob", "user", "Bob message")
        chat.clear("alice")
        assert chat.get_history("alice") == []
        assert len(chat.get_history("bob")) == 1

    def test_get_history_returns_copy(self):
        """Mutating the returned list must not affect internal state."""
        chat = self._chat()
        chat.add_message("u1", "user", "Hello")
        h = chat.get_history("u1")
        h.clear()
        assert len(chat.get_history("u1")) == 1

    def test_messages_have_timestamp(self):
        chat = self._chat()
        chat.add_message("u1", "user", "Hello")
        history = chat.get_history("u1")
        assert "timestamp" in history[0]
        assert isinstance(history[0]["timestamp"], str)


# ---------------------------------------------------------------------------
# Ticker extraction
# ---------------------------------------------------------------------------

class TestExtractTickers:
    def test_cashtag_format(self):
        tickers = _extract_tickers("I'm watching $AAPL and $MSFT closely.")
        assert "AAPL" in tickers
        assert "MSFT" in tickers

    def test_plain_known_ticker(self):
        tickers = _extract_tickers("NVDA had a big move today")
        assert "NVDA" in tickers

    def test_does_not_extract_random_words(self):
        tickers = _extract_tickers("THE MARKET IS VERY VOLATILE")
        # "THE", "VERY" etc. are not in SECTOR_MAP
        for t in tickers:
            from services.sector_mapping import SECTOR_MAP
            assert t in SECTOR_MAP

    def test_deduplicates(self):
        tickers = _extract_tickers("$AAPL AAPL $AAPL")
        assert tickers.count("AAPL") == 1

    def test_empty_string(self):
        assert _extract_tickers("") == []

    def test_extra_known_tickers_used(self):
        # "MYCO" is not in SECTOR_MAP but passed via extra_known
        tickers = _extract_tickers("MYCO is in my portfolio", extra_known={"MYCO"})
        assert "MYCO" in tickers

    def test_mixed_case_not_matched(self):
        # Lowercase tickers should not match
        tickers = _extract_tickers("apple aapl are both words")
        # "aapl" is lowercase, should not be matched by the uppercase regex
        assert "aapl" not in tickers

    def test_returns_sorted_list(self):
        tickers = _extract_tickers("$NVDA $AAPL $MSFT")
        assert tickers == sorted(tickers)


# ---------------------------------------------------------------------------
# Follow-up generation
# ---------------------------------------------------------------------------

class TestGenerateFollowups:
    def test_returns_list(self):
        result = _generate_followups("Some response text", [])
        assert isinstance(result, list)

    def test_max_three_followups(self):
        result = _generate_followups(
            "AAPL is bearish with high risk exposure impact estimated", ["AAPL", "NVDA", "MSFT"]
        )
        assert len(result) <= 3

    def test_at_least_one_followup(self):
        result = _generate_followups("Nothing interesting here.", [])
        assert len(result) >= 1

    def test_bearish_ticker_suggests_hedge(self):
        result = _generate_followups(
            "Your NVDA position shows bearish signals and risk.", ["NVDA"]
        )
        hedge_q = [q for q in result if "hedging" in q.lower() or "hedge" in q.lower()]
        assert len(hedge_q) >= 1

    def test_bearish_with_ticker_references_ticker(self):
        result = _generate_followups(
            "TSLA has high bearish risk exposure.", ["TSLA"]
        )
        assert any("TSLA" in q for q in result)

    def test_impact_mention_suggests_breakdown(self):
        result = _generate_followups(
            "The estimated impact on your portfolio is significant.", []
        )
        assert any("breakdown" in q.lower() or "impact" in q.lower() for q in result)

    def test_no_tickers_still_gives_portfolio_question(self):
        result = _generate_followups("Market conditions are uncertain.", [])
        portfolio_qs = [q for q in result if "position" in q.lower() or "portfolio" in q.lower()]
        assert len(portfolio_qs) >= 1

    def test_multiple_tickers_uses_first_for_hedge_question(self):
        result = _generate_followups(
            "Both AAPL and NVDA show bearish decline risk.", ["AAPL", "NVDA"]
        )
        # First ticker should be referenced in the hedge suggestion
        hedge_qs = [q for q in result if "hedge" in q.lower() or "hedging" in q.lower()]
        if hedge_qs:
            assert "AAPL" in hedge_qs[0]


# ---------------------------------------------------------------------------
# _context_sections_used
# ---------------------------------------------------------------------------

class TestContextSectionsUsed:
    def test_returns_empty_for_empty_string(self):
        assert _context_sections_used("") == []

    def test_detects_portfolio_section(self):
        sections = _context_sections_used("### PORTFOLIO\nsome content")
        assert "Portfolio" in sections

    def test_detects_multiple_sections(self):
        text = "### PORTFOLIO\ndata\n\n### SENTIMENT OVERVIEW\nmore data"
        sections = _context_sections_used(text)
        assert "Portfolio" in sections
        assert "Sentiment Overview" in sections

    def test_only_present_sections_returned(self):
        text = "### PORTFOLIO\ndata"
        sections = _context_sections_used(text)
        assert "Recent Alerts" not in sections
        assert "Relevant News" not in sections
