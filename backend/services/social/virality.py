"""
Virality score computation — pure function, no I/O, fully testable.

Returns a float in [0.0, 1.0] representing how viral a social post is,
combining engagement rate, repost spread, reply controversy, author reach,
and freshness.
"""
import math


def compute_virality_score(
    likes: int,
    reposts: int,
    replies: int,
    views: int,
    author_followers: int,
    post_age_hours: float,
) -> float:
    """
    Compute a 0-1 virality score for a social media post.

    Weights:
        engagement_rate  0.35  — raw interaction relative to reach
        repost_ratio     0.20  — spread beyond original audience
        reply_heat       0.15  — controversy / importance signal
        follower_boost   0.15  — author reach amplification
        freshness        0.15  — recency (half-life ≈ 3.5 h)
    """
    # --- engagement rate --------------------------------------------------
    total_engagements = likes + reposts * 2 + replies * 3  # replies > reposts > likes

    if views > 0:
        engagement_rate = total_engagements / views
    elif author_followers > 0:
        engagement_rate = total_engagements / (author_followers * 0.1)
    else:
        engagement_rate = 0.0

    # --- repost ratio: spreading beyond original audience -----------------
    repost_ratio = reposts / max(likes, 1)

    # --- reply heat: high replies vs likes = controversial / important ----
    reply_heat = replies / max(likes, 1)

    # --- author amplification: caps at 1M followers (log10(1M)=6) --------
    follower_boost = min(1.0, math.log10(max(author_followers, 1)) / 6)

    # --- freshness: faster decay than news, half-life ≈ 3.5 h ------------
    freshness = math.exp(-0.2 * post_age_hours)

    # --- weighted combination --------------------------------------------
    raw = (
        engagement_rate * 0.35
        + repost_ratio   * 0.20
        + reply_heat     * 0.15
        + follower_boost * 0.15
        + freshness      * 0.15
    )

    # --- sigmoid-like squash → [0, 1) ------------------------------------
    virality = min(1.0, raw / (raw + 0.1))

    return round(virality, 4)
