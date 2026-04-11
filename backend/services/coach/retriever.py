"""
Context retrieval layer for the AI coach.

retrieve_context()        — async; queries the DB, returns a CoachContext
format_context_for_prompt() — pure; serialises CoachContext into an LLM-ready string

Both CoachContext and format_context_for_prompt are importable without
environment variables because they rely only on pydantic and stdlib.
All DB-coupled imports are lazy (inside retrieve_context).
"""
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Output model
# ---------------------------------------------------------------------------

class CoachContext(BaseModel):
    portfolio_summary: str = ""
    recent_alerts: str = ""
    relevant_articles: str = ""
    sentiment_overview: str = ""
    impact_summary: str = ""
    hedging_suggestions: str = ""


# ---------------------------------------------------------------------------
# Pure formatting
# ---------------------------------------------------------------------------

_MAX_CONTEXT_CHARS = 12_000   # ≈ 3000 tokens @ 4 chars/token
_SECTION_HEADERS = {
    "portfolio_summary": "PORTFOLIO",
    "recent_alerts": "RECENT ALERTS",
    "relevant_articles": "RELEVANT NEWS",
    "sentiment_overview": "SENTIMENT OVERVIEW",
    "impact_summary": "PORTFOLIO IMPACT",
    "hedging_suggestions": "HEDGING SUGGESTIONS",
}
_SECTION_ORDER = list(_SECTION_HEADERS.keys())


def format_context_for_prompt(context: CoachContext) -> str:
    """
    Serialise a CoachContext into a single string suitable for injection into
    a Gemini system prompt.  If the total exceeds _MAX_CONTEXT_CHARS, the
    articles section is truncated (or dropped) so all other sections are
    preserved intact.
    """
    # Build each section once
    sections: dict[str, str] = {}
    for field in _SECTION_ORDER:
        value = getattr(context, field, "")
        if not value:
            continue
        sections[field] = f"### {_SECTION_HEADERS[field]}\n{value}"

    def _join(mapping: dict[str, str]) -> str:
        return "\n\n".join(mapping[f] for f in _SECTION_ORDER if f in mapping)

    full = _join(sections)
    if len(full) <= _MAX_CONTEXT_CHARS:
        return full

    # Calculate how much space is available for articles once all other
    # sections are included (+ "\n\n" separators between them).
    non_article = {f: s for f, s in sections.items() if f != "relevant_articles"}
    non_article_text = _join(non_article)
    separator = "\n\n" if non_article_text else ""
    budget = _MAX_CONTEXT_CHARS - len(non_article_text) - len(separator)

    _MIN_ARTICLE_BUDGET = 80  # too small to be useful → drop articles entirely
    articles_section = sections.get("relevant_articles", "")
    if articles_section and budget >= _MIN_ARTICLE_BUDGET:
        header_line = f"### {_SECTION_HEADERS['relevant_articles']}\n"
        notice = "\n[... truncated for context length]"
        content_budget = budget - len(header_line) - len(notice)
        if content_budget > 0:
            truncated_value = context.relevant_articles[:content_budget].rsplit("\n", 1)[0]
            sections["relevant_articles"] = f"{header_line}{truncated_value}{notice}"
        else:
            del sections["relevant_articles"]
    elif "relevant_articles" in sections:
        del sections["relevant_articles"]

    return _join(sections)


# ---------------------------------------------------------------------------
# Helper: extract tickers from a query string
# ---------------------------------------------------------------------------

_CASHTAG_RE = re.compile(r"\$([A-Z]{1,5})\b")
_UPPER_WORD_RE = re.compile(r"\b([A-Z]{2,5})\b")


def _extract_query_tickers(query: str, known_tickers: Optional[set[str]] = None) -> list[str]:
    """Return ticker symbols referenced in a free-text query."""
    from services.sector_mapping import SECTOR_MAP
    all_known: set[str] = set(SECTOR_MAP.keys())
    if known_tickers:
        all_known.update(known_tickers)

    found: set[str] = set()
    for m in _CASHTAG_RE.finditer(query):
        found.add(m.group(1))
    for m in _UPPER_WORD_RE.finditer(query):
        if m.group(1) in all_known:
            found.add(m.group(1))
    return sorted(found)


# ---------------------------------------------------------------------------
# Async retrieval entry point
# ---------------------------------------------------------------------------

async def retrieve_context(db, user_id: str, query: str) -> CoachContext:  # type: ignore[type-arg]
    """
    Assemble a CoachContext by pulling live data from the database.
    All imports are lazy so this file remains testable without env vars.
    """
    from datetime import timedelta

    from sqlalchemy import desc, select

    from models.db_models import Alert, Article, SentimentScore
    from services.broker.portfolio_sync import (
        _to_uuid,
        get_user_portfolio,
        sync_portfolio,
        get_portfolio_tickers,
    )
    from services.portfolio_impact import analyze_portfolio_impact
    from services.scoring import compute_composite_score
    from services.sector_mapping import get_sector
    from config import settings

    user_uuid = _to_uuid(user_id)

    # ---- 1. Portfolio summary ------------------------------------------------
    positions = await get_user_portfolio(db, user_id)
    if not positions and settings.ENVIRONMENT == "development" and not settings.PLAID_CLIENT_ID:
        await sync_portfolio(db, user_id, "dev-mock")
        positions = await get_user_portfolio(db, user_id)

    portfolio_summary = ""
    if positions:
        total_val = sum(p["total_value"] for p in positions)
        lines = [f"Your portfolio ({len(positions)} positions, total value ${total_val:,.0f}):"]
        for p in positions:
            sector = get_sector(p["ticker"])
            lines.append(
                f"- {p['ticker']}: {p['shares']:.0f} shares"
                f" @ ${p['current_price'] or 0:.2f}"
                f" (${p['total_value']:,.0f}) — {sector}"
            )
        portfolio_summary = "\n".join(lines)

    # ---- 2. Recent alerts ---------------------------------------------------
    recent_alerts = ""
    alert_result = await db.execute(
        select(Alert, SentimentScore.affected_tickers, SentimentScore.sentiment_direction, SentimentScore.score)
        .join(SentimentScore, Alert.score_id == SentimentScore.id)
        .where(Alert.user_id == user_uuid)
        .order_by(desc(Alert.triggered_at))
        .limit(5)
    )
    alert_rows = recent_alerts_result = alert_result.all()
    if alert_rows:
        now = datetime.now(timezone.utc)
        lines = ["Recent alerts:"]
        for alert, tickers, direction, score in alert_rows:
            hours_ago = int((now - alert.triggered_at.replace(tzinfo=timezone.utc)).total_seconds() / 3600)
            ticker_str = ", ".join(tickers or []) or "N/A"
            urgency = alert.status
            lines.append(
                f"- [{hours_ago}h ago] {ticker_str}: {direction},"
                f" score {score}/10, status={alert.status}"
            )
        recent_alerts = "\n".join(lines)

    # ---- 3. Relevant articles -----------------------------------------------
    portfolio_tickers = [p["ticker"] for p in positions]
    query_tickers = _extract_query_tickers(query, set(portfolio_tickers))
    cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)

    relevant_articles = ""
    if query_tickers:
        art_result = await db.execute(
            select(Article, SentimentScore)
            .join(SentimentScore, SentimentScore.article_id == Article.id)
            .where(SentimentScore.affected_tickers.overlap(query_tickers))
            .where(Article.published_at >= cutoff_24h)
            .order_by(desc(SentimentScore.score))
            .limit(8)
        )
        art_rows = art_result.all()
    else:
        # No specific tickers — recent high-relevance articles
        art_result = await db.execute(
            select(Article, SentimentScore)
            .join(SentimentScore, SentimentScore.article_id == Article.id)
            .where(Article.published_at >= cutoff_24h)
            .order_by(desc(SentimentScore.score))
            .limit(10)
        )
        art_rows = art_result.all()

    if art_rows:
        now = datetime.now(timezone.utc)
        lines = ["Relevant news:"]
        for article, score_row in art_rows:
            pub = article.published_at
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
            hours_ago = int((now - pub).total_seconds() / 3600)
            tickers_str = ", ".join(score_row.affected_tickers or []) or "N/A"
            lines.append(
                f"- [{hours_ago}h ago] '{article.title[:80]}'"
                f" — {score_row.sentiment_direction},"
                f" score {score_row.score}/10,"
                f" affects {tickers_str}"
            )
        relevant_articles = "\n".join(lines)

    # ---- 4. Sentiment overview ----------------------------------------------
    sentiment_overview = ""
    if portfolio_tickers:
        lines = ["Sentiment overview:"]
        for ticker in portfolio_tickers:
            scores_result = await db.execute(
                select(SentimentScore)
                .where(SentimentScore.affected_tickers.contains([ticker]))
                .where(SentimentScore.scored_at >= cutoff_24h)
                .order_by(desc(SentimentScore.scored_at))
                .limit(10)
            )
            score_rows = scores_result.scalars().all()
            if not score_rows:
                lines.append(f"- {ticker}: no signals in last 24h")
                continue

            composites: list[float] = []
            directions: list[str] = []
            for s in score_rows:
                recency = max(0, (datetime.now(timezone.utc) - s.scored_at.replace(tzinfo=timezone.utc)).total_seconds() / 3600)
                cs = compute_composite_score(
                    significance_score=s.score,
                    sentiment_direction=s.sentiment_direction,
                    confidence=s.confidence or 0.5,
                    event_type=(s.raw_response or {}).get("event_type", "other"),
                    recency_hours=recency,
                )
                composites.append(cs.final_score)
                directions.append(s.sentiment_direction)

            avg = sum(composites) / len(composites)
            dominant = max(set(directions), key=directions.count)
            lines.append(
                f"- {ticker}: {dominant} (avg {avg:.0f}/100, {len(score_rows)} signals)"
            )
        sentiment_overview = "\n".join(lines)

    # ---- 5 & 6. Impact + hedging from the impact engine --------------------
    impact_summary = ""
    hedging_text = ""
    try:
        report = await analyze_portfolio_impact(db, user_id)
        if report.positions:
            bearish_pos = [p for p in report.positions if p.action in ("reduce", "hedge")]
            bull_pos = [p for p in report.positions if p.action == "accumulate"]
            impact_summary = (
                f"Portfolio impact: estimated ${abs(report.total_at_risk_value):,.0f} at risk\n"
                f"At risk: {len(bearish_pos)} positions (reduce/hedge recommended)\n"
                f"Opportunity: {len(bull_pos)} positions (accumulate signals)"
            )
        if report.hedging_suggestions:
            lines = ["Active hedging suggestions:"]
            for h in report.hedging_suggestions[:5]:
                lines.append(
                    f"- {h.ticker} ({h.urgency}): consider {h.hedge_ticker}"
                    f" [{h.hedge_type.replace('_', ' ')}] — {h.rationale[:80]}"
                )
            hedging_text = "\n".join(lines)
    except Exception:
        pass  # non-fatal — context works without it

    return CoachContext(
        portfolio_summary=portfolio_summary,
        recent_alerts=recent_alerts,
        relevant_articles=relevant_articles,
        sentiment_overview=sentiment_overview,
        impact_summary=impact_summary,
        hedging_suggestions=hedging_text,
    )
