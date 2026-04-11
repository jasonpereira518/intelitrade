"""
Unit tests for portfolio impact analysis pure functions.

Tests only pure, DB-free functions — no environment variables required.
"""
import math

import pytest

from services.portfolio_impact import (
    PositionImpact,
    compute_estimated_impact_pct,
    compute_signal_count_factor,
    determine_action,
    generate_hedging_suggestions,
    _max_urgency,
    _urgency_from_score,
)
from services.sector_mapping import get_sector, get_sector_tickers


# ---------------------------------------------------------------------------
# compute_signal_count_factor
# ---------------------------------------------------------------------------

class TestComputeSignalCountFactor:
    def test_zero_signals_returns_one(self):
        assert compute_signal_count_factor(0) == 1.0

    def test_negative_signals_returns_one(self):
        assert compute_signal_count_factor(-5) == 1.0

    def test_one_signal(self):
        result = compute_signal_count_factor(1)
        expected = 1.0 + math.log2(1) * 0.3   # log2(1) == 0 → 1.0
        assert result == pytest.approx(expected)

    def test_two_signals(self):
        result = compute_signal_count_factor(2)
        expected = 1.0 + math.log2(2) * 0.3   # 1.3
        assert result == pytest.approx(expected)

    def test_ten_signals(self):
        result = compute_signal_count_factor(10)
        raw = 1.0 + math.log2(10) * 0.3
        assert result == pytest.approx(min(2.0, raw))

    def test_cap_at_two(self):
        # Extremely high signal count should be capped
        result = compute_signal_count_factor(10_000)
        assert result == 2.0

    def test_monotonically_increasing(self):
        results = [compute_signal_count_factor(n) for n in range(1, 20)]
        for a, b in zip(results, results[1:]):
            assert b >= a


# ---------------------------------------------------------------------------
# compute_estimated_impact_pct
# ---------------------------------------------------------------------------

class TestComputeEstimatedImpactPct:
    def test_neutral_direction_is_zero(self):
        assert compute_estimated_impact_pct(75.0, "neutral", 5) == 0.0

    def test_bearish_is_negative(self):
        result = compute_estimated_impact_pct(80.0, "bearish", 3)
        assert result < 0

    def test_bullish_is_positive(self):
        result = compute_estimated_impact_pct(70.0, "bullish", 2)
        assert result > 0

    def test_bearish_magnitude_greater_than_bullish(self):
        bearish = abs(compute_estimated_impact_pct(80.0, "bearish", 3))
        bullish = compute_estimated_impact_pct(80.0, "bullish", 3)
        assert bearish > bullish

    def test_zero_score_gives_zero_impact(self):
        assert compute_estimated_impact_pct(0.0, "bearish", 5) == 0.0
        assert compute_estimated_impact_pct(0.0, "bullish", 5) == 0.0

    def test_full_score_bearish(self):
        # 100 score, 1 signal: factor=1.0, pct = -(1.0 * 0.05 * 1.0) = -0.05
        result = compute_estimated_impact_pct(100.0, "bearish", 1)
        assert result == pytest.approx(-0.05)

    def test_full_score_bullish(self):
        # 100 score, 1 signal: factor=1.0, pct = 1.0 * 0.03 * 1.0 = 0.03
        result = compute_estimated_impact_pct(100.0, "bullish", 1)
        assert result == pytest.approx(0.03)

    def test_signal_count_amplifies_impact(self):
        low = abs(compute_estimated_impact_pct(60.0, "bearish", 1))
        high = abs(compute_estimated_impact_pct(60.0, "bearish", 10))
        assert high > low


# ---------------------------------------------------------------------------
# determine_action
# ---------------------------------------------------------------------------

class TestDetermineAction:
    def test_reduce_when_bearish_high_score_many_signals(self):
        assert determine_action(75.0, "bearish", 3) == "reduce"

    def test_reduce_requires_three_signals(self):
        # Only 2 signals → should hedge, not reduce
        assert determine_action(75.0, "bearish", 2) == "hedge"

    def test_hedge_when_bearish_moderate_score(self):
        assert determine_action(60.0, "bearish", 1) == "hedge"

    def test_hedge_not_triggered_below_fifty(self):
        result = determine_action(45.0, "bearish", 1)
        assert result == "watch"   # score > 40 → watch

    def test_accumulate_bullish_high_score(self):
        assert determine_action(65.0, "bullish", 2) == "accumulate"

    def test_accumulate_requires_two_signals(self):
        # Only 1 signal → watch
        assert determine_action(65.0, "bullish", 1) == "watch"

    def test_watch_moderate_score(self):
        assert determine_action(45.0, "neutral", 2) == "watch"

    def test_hold_low_score(self):
        assert determine_action(30.0, "neutral", 0) == "hold"
        assert determine_action(40.0, "neutral", 0) == "hold"

    def test_hold_boundary(self):
        # Exactly 40 → hold (> 40 required for watch)
        assert determine_action(40.0, "bearish", 0) == "hold"

    def test_reduce_takes_priority_over_hedge(self):
        # Bearish, >70, >=3 signals → reduce (not hedge)
        assert determine_action(85.0, "bearish", 5) == "reduce"


# ---------------------------------------------------------------------------
# _urgency_from_score
# ---------------------------------------------------------------------------

class TestUrgencyFromScore:
    def test_critical(self):
        assert _urgency_from_score(80.0) == "critical"
        assert _urgency_from_score(100.0) == "critical"

    def test_high(self):
        assert _urgency_from_score(60.0) == "high"
        assert _urgency_from_score(79.9) == "high"

    def test_moderate(self):
        assert _urgency_from_score(40.0) == "moderate"
        assert _urgency_from_score(59.9) == "moderate"

    def test_low(self):
        assert _urgency_from_score(0.0) == "low"
        assert _urgency_from_score(39.9) == "low"


# ---------------------------------------------------------------------------
# _max_urgency
# ---------------------------------------------------------------------------

class TestMaxUrgency:
    def test_empty_list_returns_low(self):
        assert _max_urgency([]) == "low"

    def test_single_item(self):
        assert _max_urgency(["high"]) == "high"

    def test_critical_wins(self):
        assert _max_urgency(["low", "moderate", "critical", "high"]) == "critical"

    def test_high_over_moderate(self):
        assert _max_urgency(["low", "moderate", "high"]) == "high"


# ---------------------------------------------------------------------------
# generate_hedging_suggestions
# ---------------------------------------------------------------------------

def _make_position(
    ticker: str,
    action: str,
    urgency: str = "high",
    sector: str = "Technology",
    score: float = 70.0,
    signal_count: int = 3,
) -> PositionImpact:
    return PositionImpact(
        ticker=ticker,
        sector=sector,
        shares=10.0,
        value=1000.0,
        avg_composite_score=score,
        sentiment_direction="bearish",
        signal_count=signal_count,
        estimated_impact_pct=-0.03,
        estimated_impact_usd=-30.0,
        urgency=urgency,
        action=action,
    )


class TestGenerateHedgingSuggestions:
    def test_no_suggestions_for_hold_watch_accumulate(self):
        positions = [
            _make_position("AAPL", "hold"),
            _make_position("MSFT", "watch"),
            _make_position("NVDA", "accumulate"),
        ]
        assert generate_hedging_suggestions(positions) == []

    def test_reduce_produces_inverse_etf_suggestion(self):
        positions = [_make_position("AAPL", "reduce", sector="Technology")]
        suggestions = generate_hedging_suggestions(positions)
        assert len(suggestions) == 1
        assert suggestions[0].hedge_type == "inverse_etf"
        assert suggestions[0].ticker == "AAPL"
        assert suggestions[0].hedge_ticker == "SQQQ"

    def test_hedge_produces_sector_etf_suggestion(self):
        positions = [_make_position("JPM", "hedge", sector="Financials")]
        suggestions = generate_hedging_suggestions(positions)
        assert len(suggestions) == 1
        assert suggestions[0].hedge_type == "sector_etf"
        assert suggestions[0].hedge_ticker == "XLF"

    def test_one_sector_etf_suggestion_per_sector(self):
        # Two 'hedge' positions in same sector → only one sector suggestion
        positions = [
            _make_position("JPM", "hedge", sector="Financials"),
            _make_position("GS", "hedge", sector="Financials"),
        ]
        suggestions = generate_hedging_suggestions(positions)
        sector_etf_suggestions = [s for s in suggestions if s.hedge_type == "sector_etf"]
        assert len(sector_etf_suggestions) == 1

    def test_multiple_sectors_each_get_suggestion(self):
        positions = [
            _make_position("JPM", "hedge", sector="Financials"),
            _make_position("AAPL", "hedge", sector="Technology"),
        ]
        suggestions = generate_hedging_suggestions(positions)
        assert len(suggestions) == 2
        tickers = {s.hedge_ticker for s in suggestions}
        assert "XLF" in tickers
        assert "XLK" in tickers

    def test_suggestions_sorted_critical_first(self):
        positions = [
            _make_position("AAPL", "reduce", urgency="moderate"),
            _make_position("MSFT", "reduce", urgency="critical"),
            _make_position("NVDA", "reduce", urgency="high"),
        ]
        suggestions = generate_hedging_suggestions(positions)
        urgencies = [s.urgency for s in suggestions]
        assert urgencies == sorted(
            urgencies, key=lambda u: {"critical": 0, "high": 1, "moderate": 2, "low": 3}[u]
        )

    def test_rationale_contains_ticker(self):
        positions = [_make_position("TSLA", "reduce", sector="Consumer Discretionary")]
        suggestions = generate_hedging_suggestions(positions)
        assert "TSLA" in suggestions[0].rationale


# ---------------------------------------------------------------------------
# sector_mapping
# ---------------------------------------------------------------------------

class TestSectorMapping:
    def test_known_tickers(self):
        assert get_sector("AAPL") == "Technology"
        assert get_sector("JPM") == "Financials"
        assert get_sector("SPY") == "ETF"
        assert get_sector("TSLA") == "Consumer Discretionary"

    def test_unknown_ticker(self):
        assert get_sector("XYZNOTREAL") == "Unknown"

    def test_case_insensitive(self):
        assert get_sector("aapl") == "Technology"
        assert get_sector("Aapl") == "Technology"

    def test_get_sector_tickers_returns_list(self):
        tickers = get_sector_tickers("Technology")
        assert isinstance(tickers, list)
        assert "AAPL" in tickers
        assert "MSFT" in tickers

    def test_get_sector_tickers_unknown_sector(self):
        assert get_sector_tickers("NotASector") == []

    def test_all_mock_portfolio_tickers_mapped(self):
        mock_tickers = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "JPM", "SPY", "QQQ", "TSLA"]
        for ticker in mock_tickers:
            assert get_sector(ticker) != "Unknown", f"{ticker} should be mapped"
