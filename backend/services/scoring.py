import math
from pydantic import BaseModel

EVENT_WEIGHTS: dict[str, float] = {
    "earnings": 1.3,
    "executive_change": 1.1,
    "regulation": 1.4,
    "macro": 1.5,
    "product": 0.9,
    "legal": 1.2,
    "geopolitical": 1.4,
    "other": 0.8,
}


class CompositeScore(BaseModel):
    final_score: float
    base_score: float
    event_multiplier: float
    social_boost: float
    credibility_factor: float
    decay: float
    direction: str
    urgency: str


def compute_composite_score(
    significance_score: int,
    sentiment_direction: str,
    confidence: float,
    event_type: str,
    social_virality: float = 0.0,
    social_comment_sentiment: float = 0.0,
    source_credibility: float = 0.7,
    recency_hours: float = 0.0,
) -> CompositeScore:
    # Base: significance weighted by model confidence
    base = significance_score * confidence

    # Event type multiplier — some categories are more market-moving
    event_multiplier = EVENT_WEIGHTS.get(event_type, 0.8)

    # Social amplification — neutral (1.0) until Phase 4 social signals land
    social_boost = 1.0 + (social_virality * 0.5) + (abs(social_comment_sentiment) * 0.3)

    # Source credibility — ranges 0.5 (worst) to 1.0 (best)
    credibility_factor = 0.5 + (source_credibility * 0.5)

    # Time decay — half-life of 6 hours; ln(2)/6 ≈ 0.1155
    decay = math.exp(-0.1155 * recency_hours)

    # Composite: scale to 0-100
    raw_composite = base * event_multiplier * social_boost * credibility_factor * decay
    final_score = min(100.0, raw_composite * 10)

    if final_score >= 80:
        urgency = "critical"
    elif final_score >= 60:
        urgency = "high"
    elif final_score >= 40:
        urgency = "moderate"
    else:
        urgency = "low"

    return CompositeScore(
        final_score=round(final_score, 4),
        base_score=round(base, 4),
        event_multiplier=event_multiplier,
        social_boost=round(social_boost, 4),
        credibility_factor=round(credibility_factor, 4),
        decay=round(decay, 6),
        direction=sentiment_direction,
        urgency=urgency,
    )
