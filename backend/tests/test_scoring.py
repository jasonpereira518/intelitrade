"""
Unit tests for services/scoring.py — pure formula, no database required.

All expected values are derived from the formula:
    base              = significance_score * confidence
    event_multiplier  = EVENT_WEIGHTS[event_type]          (default 0.8)
    social_boost      = 1.0 + virality*0.5 + |comment_sent|*0.3
    credibility       = 0.5 + source_credibility*0.5       (default 0.85 @ 0.7)
    decay             = exp(-0.1155 * recency_hours)
    raw               = base * event_mult * social_boost * credibility * decay
    final_score       = min(100, raw * 10)
"""
import math

import pytest

from services.scoring import CompositeScore, compute_composite_score


# ---------------------------------------------------------------------------
# Helper — forward the formula so tests stay in sync with implementation
# ---------------------------------------------------------------------------

def _expected(
    sig: int,
    conf: float,
    event: str,
    virality: float = 0.0,
    comment_sent: float = 0.0,
    credibility: float = 0.7,
    recency: float = 0.0,
) -> float:
    from services.scoring import EVENT_WEIGHTS
    base = sig * conf
    em = EVENT_WEIGHTS.get(event, 0.8)
    sb = 1.0 + virality * 0.5 + abs(comment_sent) * 0.3
    cf = 0.5 + credibility * 0.5
    d = math.exp(-0.1155 * recency)
    return min(100.0, base * em * sb * cf * d * 10)


# ---------------------------------------------------------------------------
# Return type
# ---------------------------------------------------------------------------

def test_returns_composite_score_instance():
    result = compute_composite_score(
        significance_score=5,
        sentiment_direction="neutral",
        confidence=0.5,
        event_type="other",
    )
    assert isinstance(result, CompositeScore)


# ---------------------------------------------------------------------------
# High-significance earnings + high confidence → > 70
# ---------------------------------------------------------------------------

def test_high_significance_earnings_high_confidence_exceeds_70():
    """score=9, conf=0.9, earnings(1.3), no decay → expected ≈ 89.5"""
    result = compute_composite_score(
        significance_score=9,
        sentiment_direction="bullish",
        confidence=0.9,
        event_type="earnings",
        recency_hours=0.0,
    )
    assert result.final_score > 70, f"Expected > 70, got {result.final_score}"


# ---------------------------------------------------------------------------
# Same article with low confidence → < 30
# ---------------------------------------------------------------------------

def test_high_significance_low_confidence_below_30():
    """score=9, conf=0.2, earnings(1.3) → expected ≈ 19.9"""
    result = compute_composite_score(
        significance_score=9,
        sentiment_direction="bullish",
        confidence=0.2,
        event_type="earnings",
        recency_hours=0.0,
    )
    assert result.final_score < 30, f"Expected < 30, got {result.final_score}"


# ---------------------------------------------------------------------------
# Time decay: 0 hours vs 24 hours shows significant decay
# ---------------------------------------------------------------------------

def test_time_decay_24h_significant():
    """
    Half-life is 6 h, so 24 h = 4 half-lives → factor of ~1/16.
    Fresh score should be > 2× the aged score.
    """
    kwargs = dict(
        significance_score=7,
        sentiment_direction="bullish",
        confidence=0.7,
        event_type="macro",
    )
    fresh = compute_composite_score(**kwargs, recency_hours=0.0)
    aged = compute_composite_score(**kwargs, recency_hours=24.0)
    assert fresh.final_score > aged.final_score * 2, (
        f"fresh={fresh.final_score:.2f}, aged={aged.final_score:.2f}"
    )


def test_decay_factor_at_6_hours_is_half():
    """At exactly 1 half-life (6 h) the decay factor should be ≈ 0.5."""
    result = compute_composite_score(
        significance_score=5,
        sentiment_direction="neutral",
        confidence=1.0,
        event_type="other",
        recency_hours=6.0,
    )
    # decay = exp(-0.1155*6) ≈ 0.5
    assert abs(result.decay - 0.5) < 0.01, f"Expected ~0.5, got {result.decay}"


# ---------------------------------------------------------------------------
# Event-type multipliers
# ---------------------------------------------------------------------------

def test_macro_beats_product():
    """macro multiplier (1.5) > product multiplier (0.9)"""
    base_kwargs = dict(
        significance_score=5,
        sentiment_direction="neutral",
        confidence=0.6,
        recency_hours=0.0,
    )
    macro_result = compute_composite_score(**base_kwargs, event_type="macro")
    product_result = compute_composite_score(**base_kwargs, event_type="product")
    assert macro_result.final_score > product_result.final_score


def test_event_multipliers_reflect_weights():
    """Each event_type multiplier should match EVENT_WEIGHTS exactly."""
    from services.scoring import EVENT_WEIGHTS

    for event, expected_mult in EVENT_WEIGHTS.items():
        result = compute_composite_score(
            significance_score=5,
            sentiment_direction="neutral",
            confidence=0.5,
            event_type=event,
        )
        assert result.event_multiplier == expected_mult, (
            f"event={event}: expected {expected_mult}, got {result.event_multiplier}"
        )


def test_unknown_event_type_defaults_to_08():
    result = compute_composite_score(
        significance_score=5,
        sentiment_direction="neutral",
        confidence=0.5,
        event_type="completely_unknown",
    )
    assert result.event_multiplier == 0.8


# ---------------------------------------------------------------------------
# Social boost defaults
# ---------------------------------------------------------------------------

def test_social_boost_is_one_with_no_social_data():
    """social_virality=0, social_comment_sentiment=0 → social_boost == 1.0"""
    result = compute_composite_score(
        significance_score=5,
        sentiment_direction="neutral",
        confidence=0.5,
        event_type="other",
    )
    assert result.social_boost == 1.0


def test_social_boost_increases_score():
    """Adding social signals should raise the final score."""
    no_social = compute_composite_score(
        significance_score=5,
        sentiment_direction="bullish",
        confidence=0.6,
        event_type="earnings",
        social_virality=0.0,
        social_comment_sentiment=0.0,
    )
    with_social = compute_composite_score(
        significance_score=5,
        sentiment_direction="bullish",
        confidence=0.6,
        event_type="earnings",
        social_virality=0.8,
        social_comment_sentiment=0.7,
    )
    assert with_social.final_score > no_social.final_score


# ---------------------------------------------------------------------------
# Urgency thresholds
# ---------------------------------------------------------------------------

def test_urgency_critical():
    """score=10, conf=1.0, macro → final ≈ 100 → critical"""
    result = compute_composite_score(
        significance_score=10,
        sentiment_direction="bearish",
        confidence=1.0,
        event_type="macro",
        recency_hours=0.0,
    )
    assert result.urgency == "critical", f"final={result.final_score}"


def test_urgency_high():
    """Inputs tuned to produce a score in 60-79 → high"""
    # score=7, conf=0.8, regulation(1.4), recency=0
    # base=5.6, raw=5.6*1.4*1.0*0.85*1.0=6.664, final=66.64
    result = compute_composite_score(
        significance_score=7,
        sentiment_direction="bearish",
        confidence=0.8,
        event_type="regulation",
        recency_hours=0.0,
    )
    assert 60 <= result.final_score < 80, f"Expected 60-79, got {result.final_score}"
    assert result.urgency == "high"


def test_urgency_moderate():
    """Inputs tuned to produce a score in 40-59 → moderate"""
    # score=6, conf=0.7, regulation(1.4), recency=0
    # base=4.2, raw=4.2*1.4*1.0*0.85=4.998, final=49.98
    result = compute_composite_score(
        significance_score=6,
        sentiment_direction="bearish",
        confidence=0.7,
        event_type="regulation",
        recency_hours=0.0,
    )
    assert 40 <= result.final_score < 60, f"Expected 40-59, got {result.final_score}"
    assert result.urgency == "moderate"


def test_urgency_low():
    """score=3, conf=0.5, other(0.8) → final ≈ 10.2 → low"""
    result = compute_composite_score(
        significance_score=3,
        sentiment_direction="neutral",
        confidence=0.5,
        event_type="other",
        recency_hours=0.0,
    )
    assert result.final_score < 40, f"Expected < 40, got {result.final_score}"
    assert result.urgency == "low"


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

def test_edge_case_zero_confidence_near_zero():
    """confidence=0.0 collapses the entire score to 0."""
    result = compute_composite_score(
        significance_score=1,
        sentiment_direction="neutral",
        confidence=0.0,
        event_type="other",
    )
    assert result.final_score < 1.0, f"Expected < 1, got {result.final_score}"
    assert result.base_score == 0.0


def test_edge_case_max_inputs_reaches_100():
    """Maximum possible inputs → capped at 100."""
    result = compute_composite_score(
        significance_score=10,
        sentiment_direction="bullish",
        confidence=1.0,
        event_type="macro",
        social_virality=1.0,
        social_comment_sentiment=1.0,
        source_credibility=1.0,
        recency_hours=0.0,
    )
    assert result.final_score == 100.0


def test_final_score_never_exceeds_100():
    """Even wildly extreme inputs cannot push final_score above 100."""
    result = compute_composite_score(
        significance_score=10,
        sentiment_direction="bullish",
        confidence=1.0,
        event_type="geopolitical",
        social_virality=1.0,
        social_comment_sentiment=1.0,
        source_credibility=1.0,
        recency_hours=0.0,
    )
    assert result.final_score <= 100.0


def test_score_matches_manual_calculation():
    """
    Verify the formula output exactly against a hand-computed reference.
    sig=5, conf=0.6, earnings(1.3), no social, credibility=0.7, recency=0
      base  = 3.0
      raw   = 3.0 * 1.3 * 1.0 * 0.85 * 1.0 = 3.315
      final = 33.15
    """
    result = compute_composite_score(
        significance_score=5,
        sentiment_direction="bearish",
        confidence=0.6,
        event_type="earnings",
        recency_hours=0.0,
    )
    assert abs(result.final_score - 33.15) < 0.01, (
        f"Expected ~33.15, got {result.final_score}"
    )
    assert result.base_score == 3.0


def test_direction_is_passed_through():
    """The direction field in CompositeScore reflects sentiment_direction input."""
    for direction in ("bullish", "bearish", "neutral"):
        result = compute_composite_score(
            significance_score=5,
            sentiment_direction=direction,
            confidence=0.5,
            event_type="other",
        )
        assert result.direction == direction
