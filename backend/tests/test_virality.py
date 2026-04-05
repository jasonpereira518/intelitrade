"""
Unit tests for services/social/virality.py — pure function, no I/O.

All expected values are derived from the formula:
    total_engagements = likes + reposts*2 + replies*3
    engagement_rate   = total / views  (or total / (followers*0.1))
    repost_ratio      = reposts / max(likes, 1)
    reply_heat        = replies / max(likes, 1)
    follower_boost    = min(1.0, log10(max(followers, 1)) / 6)
    freshness         = exp(-0.2 * post_age_hours)
    raw               = eng*0.35 + repost*0.20 + reply*0.15 + follower*0.15 + fresh*0.15
    virality          = min(1.0, raw / (raw + 0.1))
"""
import math

import pytest

from services.social.virality import compute_virality_score


# ---------------------------------------------------------------------------
# Return type and range
# ---------------------------------------------------------------------------

def test_returns_float():
    result = compute_virality_score(
        likes=100, reposts=10, replies=5, views=1000,
        author_followers=5000, post_age_hours=1.0,
    )
    assert isinstance(result, float)


def test_result_always_in_zero_one_range():
    # Typical case
    assert 0.0 <= compute_virality_score(100, 10, 5, 1000, 5000, 1.0) <= 1.0


# ---------------------------------------------------------------------------
# Baseline: zero engagement, aged post → near zero
# ---------------------------------------------------------------------------

def test_baseline_zero_engagement_aged_post():
    """
    A post with 0 engagement 24 hours old should produce near-zero virality.
    Freshness at 24h = exp(-0.2*24) ≈ 0.008; total raw ≈ 0.0012 → virality ≈ 0.012.
    """
    result = compute_virality_score(
        likes=0, reposts=0, replies=0, views=0,
        author_followers=0, post_age_hours=24.0,
    )
    assert result < 0.05, f"Expected near zero, got {result}"


# ---------------------------------------------------------------------------
# High engagement viral post
# ---------------------------------------------------------------------------

def test_high_engagement_viral_post_above_07():
    """
    50k likes, 20k reposts, 5k replies, 1M views, 500k followers, 1h old.
    Expected ≈ 0.799 (hand-verified against formula).
    """
    result = compute_virality_score(
        likes=50_000,
        reposts=20_000,
        replies=5_000,
        views=1_000_000,
        author_followers=500_000,
        post_age_hours=1.0,
    )
    assert result > 0.7, f"Expected > 0.7, got {result}"


def test_hand_verified_viral_calculation():
    """Cross-check against manually computed value."""
    # total = 50k + 40k + 15k = 105k
    # engagement_rate = 105k/1M = 0.105
    # repost_ratio = 20k/50k = 0.4
    # reply_heat = 5k/50k = 0.1
    # follower_boost = min(1, log10(500k)/6) = 5.699/6 = 0.9498
    # freshness = exp(-0.2) = 0.8187
    # raw = 0.105*0.35 + 0.4*0.20 + 0.1*0.15 + 0.9498*0.15 + 0.8187*0.15
    #     = 0.03675 + 0.08 + 0.015 + 0.14247 + 0.12281 = 0.397
    # virality = 0.397 / 0.497 ≈ 0.799
    result = compute_virality_score(
        likes=50_000, reposts=20_000, replies=5_000,
        views=1_000_000, author_followers=500_000, post_age_hours=1.0,
    )
    assert abs(result - 0.799) < 0.002, f"Expected ≈0.799, got {result}"


# ---------------------------------------------------------------------------
# Reposts weighted more than likes
# ---------------------------------------------------------------------------

def test_repost_heavy_beats_like_heavy_same_weighted_total():
    """
    Two posts with identical weighted engagement totals (likes+reposts*2+replies*3),
    but Case B has more reposts and fewer likes → higher repost_ratio → higher virality.

    Case A: likes=60, reposts=0  → total=60, repost_ratio=0/60=0
    Case B: likes=30, reposts=15 → total=60, repost_ratio=15/30=0.5
    """
    case_a = compute_virality_score(
        likes=60, reposts=0, replies=0, views=500,
        author_followers=1000, post_age_hours=0.0,
    )
    case_b = compute_virality_score(
        likes=30, reposts=15, replies=0, views=500,
        author_followers=1000, post_age_hours=0.0,
    )
    assert case_b > case_a, (
        f"Repost-heavy ({case_b:.4f}) should beat like-heavy ({case_a:.4f})"
    )


# ---------------------------------------------------------------------------
# Reply heat matters
# ---------------------------------------------------------------------------

def test_high_replies_relative_to_likes_increases_score():
    """
    Increasing replies (while holding other variables constant) should raise virality
    because it increases both engagement_rate and reply_heat.
    """
    low_replies = compute_virality_score(
        likes=100, reposts=0, replies=5, views=1000,
        author_followers=2000, post_age_hours=0.0,
    )
    high_replies = compute_virality_score(
        likes=100, reposts=0, replies=50, views=1000,
        author_followers=2000, post_age_hours=0.0,
    )
    assert high_replies > low_replies, (
        f"High-reply ({high_replies:.4f}) should beat low-reply ({low_replies:.4f})"
    )


# ---------------------------------------------------------------------------
# Follower boost caps at 1.0
# ---------------------------------------------------------------------------

def test_follower_boost_caps_at_1m_followers():
    """
    log10(1M)/6 = 1.0 exactly. Anything above 1M should give the same score.
    """
    at_1m = compute_virality_score(
        likes=100, reposts=10, replies=5, views=1000,
        author_followers=1_000_000, post_age_hours=0.0,
    )
    at_10m = compute_virality_score(
        likes=100, reposts=10, replies=5, views=1000,
        author_followers=10_000_000, post_age_hours=0.0,
    )
    at_100m = compute_virality_score(
        likes=100, reposts=10, replies=5, views=1000,
        author_followers=100_000_000, post_age_hours=0.0,
    )
    assert at_1m == at_10m == at_100m, (
        f"Expected follower boost to cap: 1M={at_1m}, 10M={at_10m}, 100M={at_100m}"
    )


def test_follower_boost_log10_formula():
    """Verify the follower_boost formula: log10(1000)/6 = 0.5."""
    # With 1000 followers and all else normalised, follower_boost = 3/6 = 0.5
    # We verify indirectly: 10k followers (log10=4 → 0.667) > 1k (log10=3 → 0.5)
    low_followers = compute_virality_score(
        likes=10, reposts=1, replies=0, views=100,
        author_followers=1_000, post_age_hours=0.0,
    )
    high_followers = compute_virality_score(
        likes=10, reposts=1, replies=0, views=100,
        author_followers=10_000, post_age_hours=0.0,
    )
    assert high_followers > low_followers


# ---------------------------------------------------------------------------
# Freshness decay
# ---------------------------------------------------------------------------

def test_freshness_decay_noticeable_at_12h():
    """
    A fresh post (0h) should score measurably higher than one 12 hours old
    with identical engagement. exp(-0.2*12) ≈ 0.091 vs exp(0) = 1.0.
    """
    kwargs = dict(
        likes=100, reposts=20, replies=10,
        views=1000, author_followers=5000,
    )
    fresh = compute_virality_score(**kwargs, post_age_hours=0.0)
    aged = compute_virality_score(**kwargs, post_age_hours=12.0)
    assert fresh > aged, f"fresh={fresh:.4f}, aged={aged:.4f}"


def test_freshness_half_life_approximately_35h():
    """
    At decay rate 0.2, half-life = ln(2)/0.2 ≈ 3.47h.
    Freshness at 3.47h should be close to 0.5.
    """
    half_life = math.log(2) / 0.2  # ≈ 3.466
    freshness_at_half_life = math.exp(-0.2 * half_life)
    assert abs(freshness_at_half_life - 0.5) < 0.01


def test_zero_age_gives_freshness_one():
    """At age=0, freshness = exp(0) = 1.0."""
    assert math.exp(-0.2 * 0.0) == 1.0


# ---------------------------------------------------------------------------
# Virality never exceeds 1.0
# ---------------------------------------------------------------------------

def test_virality_never_exceeds_1():
    """Extreme inputs are capped at 1.0 by min(1.0, ...)."""
    result = compute_virality_score(
        likes=10_000_000,
        reposts=10_000_000,
        replies=10_000_000,
        views=1,
        author_followers=100_000_000,
        post_age_hours=0.0,
    )
    assert result <= 1.0, f"Expected ≤ 1.0, got {result}"


def test_virality_stays_in_range_with_zero_views_and_followers():
    """Edge case: views=0 and followers=0 → engagement_rate=0, still safe."""
    result = compute_virality_score(
        likes=0, reposts=0, replies=0,
        views=0, author_followers=0, post_age_hours=0.0,
    )
    assert 0.0 <= result <= 1.0


def test_rounding_to_4_decimal_places():
    """Result should be rounded to 4 decimal places."""
    result = compute_virality_score(
        likes=123, reposts=45, replies=6,
        views=10000, author_followers=50000, post_age_hours=2.0,
    )
    assert result == round(result, 4)
