"""
Portfolio impact analysis engine.

Takes sentiment scores and portfolio positions, produces actionable insights:
which positions are at risk, estimated dollar exposure, and hedging suggestions.

All pure computation functions are defined at module level (no config/DB imports)
so they can be unit-tested without environment variables.
"""

import math
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel

from services.scoring import compute_composite_score
from services.sector_mapping import get_sector, get_sector_tickers

# ---------------------------------------------------------------------------
# Pydantic output models
# ---------------------------------------------------------------------------

class PositionImpact(BaseModel):
    ticker: str
    sector: str
    shares: float
    value: float
    avg_composite_score: float
    sentiment_direction: str
    signal_count: int
    estimated_impact_pct: float
    estimated_impact_usd: float
    urgency: str
    action: str


class HedgingSuggestion(BaseModel):
    ticker: str
    hedge_ticker: str
    hedge_type: str          # "sector_etf", "inverse_etf", "reduce"
    rationale: str
    urgency: str


class PortfolioImpactReport(BaseModel):
    user_id: str
    generated_at: datetime
    total_portfolio_value: float
    total_at_risk_value: float
    positions: list[PositionImpact]
    hedging_suggestions: list[HedgingSuggestion]


# ---------------------------------------------------------------------------
# Pure computation helpers
# ---------------------------------------------------------------------------

def compute_signal_count_factor(signal_count: int) -> float:
    """Logarithmic amplifier: more signals → stronger conviction, capped at 2×."""
    if signal_count <= 0:
        return 1.0
    return min(2.0, 1.0 + math.log2(signal_count) * 0.3)


def compute_estimated_impact_pct(
    avg_composite_score: float,
    dominant_direction: str,
    signal_count: int,
) -> float:
    """
    Estimate the percentage price impact implied by current sentiment signals.
    Bearish signals have a larger magnitude (5%) than bullish (3%) to reflect
    asymmetric downside risk.
    """
    factor = compute_signal_count_factor(signal_count)
    normalised = avg_composite_score / 100.0
    if dominant_direction == "bearish":
        return -(normalised * 0.05 * factor)
    if dominant_direction == "bullish":
        return normalised * 0.03 * factor
    return 0.0


def determine_action(
    avg_composite_score: float,
    dominant_direction: str,
    signal_count: int,
) -> str:
    """
    Return a single recommended action string based on score, direction, and
    signal volume. Priority order: first matching rule wins.
    """
    if dominant_direction == "bearish" and avg_composite_score > 70 and signal_count >= 3:
        return "reduce"
    if dominant_direction == "bearish" and avg_composite_score > 50:
        return "hedge"
    if dominant_direction == "bullish" and avg_composite_score > 60 and signal_count >= 2:
        return "accumulate"
    if avg_composite_score > 40:
        return "watch"
    return "hold"


def _urgency_from_score(score: float) -> str:
    if score >= 80:
        return "critical"
    if score >= 60:
        return "high"
    if score >= 40:
        return "moderate"
    return "low"


def _max_urgency(urgencies: list[str]) -> str:
    order = {"critical": 0, "high": 1, "moderate": 2, "low": 3}
    if not urgencies:
        return "low"
    return min(urgencies, key=lambda u: order.get(u, 4))


def _recency_hours(dt: datetime) -> float:
    now = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return max(0.0, (now - dt).total_seconds() / 3600)


# ---------------------------------------------------------------------------
# Hedging rule engine
# ---------------------------------------------------------------------------

# Sector → preferred hedge ETF
_SECTOR_HEDGE_ETF: dict[str, str] = {
    "Technology": "SQQQ",
    "Communication Services": "SQQQ",
    "Consumer Discretionary": "SDS",
    "Consumer Staples": "SH",
    "Healthcare": "RXD",
    "Financials": "SKF",
    "Energy": "DDG",
    "Industrials": "SH",
    "Materials": "SH",
    "ETF": "SH",
    "Unknown": "SH",
}

# Sector → broad sector ETF (for partial hedging)
_SECTOR_ETF: dict[str, str] = {
    "Technology": "XLK",
    "Communication Services": "XLC",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Healthcare": "XLV",
    "Financials": "XLF",
    "Energy": "XLE",
    "Industrials": "XLI",
    "Materials": "XLB",
    "ETF": "SPY",
    "Unknown": "SPY",
}


def generate_hedging_suggestions(positions: list[PositionImpact]) -> list[HedgingSuggestion]:
    """
    Produce hedging suggestions for positions whose action is 'reduce' or 'hedge'.
    One suggestion per ticker; suggest an inverse ETF for 'reduce', a sector ETF
    hedge for 'hedge'.
    """
    suggestions: list[HedgingSuggestion] = []
    seen_sectors: set[str] = set()

    for pos in positions:
        if pos.action not in ("reduce", "hedge"):
            continue

        sector = pos.sector
        if pos.action == "reduce":
            hedge_ticker = _SECTOR_HEDGE_ETF.get(sector, "SH")
            suggestions.append(
                HedgingSuggestion(
                    ticker=pos.ticker,
                    hedge_ticker=hedge_ticker,
                    hedge_type="inverse_etf",
                    rationale=(
                        f"{pos.ticker} ({sector}) faces bearish signals "
                        f"(score {pos.avg_composite_score:.0f}, "
                        f"{pos.signal_count} signals). "
                        f"Consider reducing position or hedging with {hedge_ticker}."
                    ),
                    urgency=pos.urgency,
                )
            )
        elif pos.action == "hedge" and sector not in seen_sectors:
            seen_sectors.add(sector)
            sector_etf = _SECTOR_ETF.get(sector, "SPY")
            suggestions.append(
                HedgingSuggestion(
                    ticker=pos.ticker,
                    hedge_ticker=sector_etf,
                    hedge_type="sector_etf",
                    rationale=(
                        f"{pos.ticker} ({sector}) shows elevated bearish sentiment "
                        f"(score {pos.avg_composite_score:.0f}). "
                        f"A partial {sector_etf} hedge may offset sector-wide risk."
                    ),
                    urgency=pos.urgency,
                )
            )

    # Sort: critical first
    _order = {"critical": 0, "high": 1, "moderate": 2, "low": 3}
    suggestions.sort(key=lambda s: _order.get(s.urgency, 4))
    return suggestions


# ---------------------------------------------------------------------------
# Main async entry point (DB-coupled — uses lazy imports)
# ---------------------------------------------------------------------------

async def analyze_portfolio_impact(db, user_id: str) -> PortfolioImpactReport:
    """
    Build a full PortfolioImpactReport for the given user.

    Lazy-imports DB-coupled modules so this file is importable in test
    environments that don't have environment variables set.
    """
    from datetime import timedelta

    from sqlalchemy import select

    from models.db_models import Article, PortfolioPosition, SentimentScore
    from services.broker.portfolio_sync import (
        _to_uuid,
        get_portfolio_tickers,
        get_user_portfolio,
        sync_portfolio,
    )
    from config import settings

    # -- Ensure portfolio is seeded in dev mode --
    tickers = await get_portfolio_tickers(db, user_id)
    if not tickers and settings.ENVIRONMENT == "development" and not settings.PLAID_CLIENT_ID:
        await sync_portfolio(db, user_id, "dev-mock")
        tickers = await get_portfolio_tickers(db, user_id)

    if not tickers:
        return PortfolioImpactReport(
            user_id=user_id,
            generated_at=datetime.now(timezone.utc),
            total_portfolio_value=0.0,
            total_at_risk_value=0.0,
            positions=[],
            hedging_suggestions=[],
        )

    # -- Fetch all positions --
    result = await db.execute(
        select(PortfolioPosition).where(
            PortfolioPosition.user_id == _to_uuid(user_id),
            PortfolioPosition.shares > 0,
        )
    )
    positions_by_ticker: dict[str, PortfolioPosition] = {
        p.ticker: p for p in result.scalars().all()
    }

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    impact_positions: list[PositionImpact] = []

    for ticker in tickers:
        pos = positions_by_ticker.get(ticker)
        shares = float(pos.shares or 0) if pos else 0.0
        price = float(pos.current_price or 0) if pos else 0.0
        total_value = round(shares * price, 2)

        # -- Fetch recent sentiment scores --
        scores_result = await db.execute(
            select(SentimentScore, Article.published_at)
            .join(Article, SentimentScore.article_id == Article.id)
            .where(
                SentimentScore.affected_tickers.contains([ticker]),
                SentimentScore.scored_at >= cutoff,
            )
            .order_by(SentimentScore.scored_at.desc())
            .limit(10)
        )
        score_rows = scores_result.all()

        if not score_rows:
            impact_positions.append(
                PositionImpact(
                    ticker=ticker,
                    sector=get_sector(ticker),
                    shares=shares,
                    value=total_value,
                    avg_composite_score=0.0,
                    sentiment_direction="neutral",
                    signal_count=0,
                    estimated_impact_pct=0.0,
                    estimated_impact_usd=0.0,
                    urgency="low",
                    action="hold",
                )
            )
            continue

        composite_scores: list[float] = []
        directions: list[str] = []

        for score, pub_at in score_rows:
            event_type = (score.raw_response or {}).get("event_type", "other")
            recency = _recency_hours(pub_at or score.scored_at)
            composite = compute_composite_score(
                significance_score=score.score,
                sentiment_direction=score.sentiment_direction,
                confidence=score.confidence or 0.5,
                event_type=event_type,
                recency_hours=recency,
            )
            composite_scores.append(composite.final_score)
            directions.append(score.sentiment_direction)

        avg_score = sum(composite_scores) / len(composite_scores)
        dominant_direction = max(set(directions), key=directions.count)
        signal_count = len(score_rows)

        impact_pct = compute_estimated_impact_pct(avg_score, dominant_direction, signal_count)
        impact_usd = round(total_value * impact_pct, 2)
        urgency = _urgency_from_score(avg_score)
        action = determine_action(avg_score, dominant_direction, signal_count)

        impact_positions.append(
            PositionImpact(
                ticker=ticker,
                sector=get_sector(ticker),
                shares=shares,
                value=total_value,
                avg_composite_score=round(avg_score, 2),
                sentiment_direction=dominant_direction,
                signal_count=signal_count,
                estimated_impact_pct=round(impact_pct, 4),
                estimated_impact_usd=impact_usd,
                urgency=urgency,
                action=action,
            )
        )

    # Sort: critical → high → moderate → low, then by score desc
    _urgency_order = {"critical": 0, "high": 1, "moderate": 2, "low": 3}
    impact_positions.sort(
        key=lambda p: (_urgency_order.get(p.urgency, 4), -p.avg_composite_score)
    )

    total_value = sum(p.value for p in impact_positions)
    # "At risk" = positions where action is reduce/hedge/watch with bearish direction
    at_risk_value = sum(
        p.value for p in impact_positions
        if p.action in ("reduce", "hedge") or (p.action == "watch" and p.sentiment_direction == "bearish")
    )

    hedging_suggestions = generate_hedging_suggestions(impact_positions)

    return PortfolioImpactReport(
        user_id=user_id,
        generated_at=datetime.now(timezone.utc),
        total_portfolio_value=round(total_value, 2),
        total_at_risk_value=round(at_risk_value, 2),
        positions=impact_positions,
        hedging_suggestions=hedging_suggestions,
    )
