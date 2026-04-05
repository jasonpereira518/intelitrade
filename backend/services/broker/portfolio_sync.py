"""
Portfolio sync service.

sync_portfolio        — pull holdings from Plaid (or mock) and upsert DB records
get_user_portfolio    — query current positions for a user
get_portfolio_tickers — return just the ticker symbols a user holds
store_access_token /
get_access_token      — ephemeral in-memory token store (dev/staging only;
                        replace with encrypted DB column before production)
"""
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.db_models import PortfolioPosition
from services.broker.plaid_client import plaid_client

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Ephemeral access-token store  (NOT production-safe — see docstring above)
# ---------------------------------------------------------------------------
_token_store: dict[str, str] = {}  # user_id (str) → access_token


def store_access_token(user_id: str, access_token: str) -> None:
    _token_store[user_id] = access_token


def get_access_token(user_id: str) -> str | None:
    return _token_store.get(user_id)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_uuid(user_id: str) -> uuid.UUID:
    """
    Convert any string user-id to a deterministic UUID.
    Accepts proper UUID strings unchanged; converts arbitrary strings
    (e.g. 'test-user') via UUID5 so they are stable across restarts.
    """
    try:
        return uuid.UUID(user_id)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_DNS, user_id)


# ---------------------------------------------------------------------------
# Core sync
# ---------------------------------------------------------------------------

async def sync_portfolio(
    db: AsyncSession,
    user_id: str,
    access_token: str,
    broker_source: str = "plaid",
) -> dict:
    """
    Pull holdings from Plaid (or mock in dev mode), upsert portfolio_positions,
    and mark positions that vanished (user sold) with shares=0.
    """
    user_uuid = _to_uuid(user_id)

    holdings = await plaid_client.get_holdings(access_token)

    # Fetch all existing positions for this user
    existing_result = await db.execute(
        select(PortfolioPosition).where(PortfolioPosition.user_id == user_uuid)
    )
    existing: dict[str, PortfolioPosition] = {
        pos.ticker: pos for pos in existing_result.scalars().all()
    }

    new_tickers = {h["ticker"] for h in holdings if h.get("ticker")}
    existing_tickers = set(existing.keys())

    new_positions = 0
    updated_positions = 0
    removed_positions = 0
    total_value = 0.0

    # Upsert current holdings
    for holding in holdings:
        ticker = (holding.get("ticker") or "").upper()
        if not ticker:
            continue

        price = holding.get("current_price") or 0.0
        shares = holding.get("shares", 0.0)
        total_value += shares * price

        if ticker in existing:
            pos = existing[ticker]
            pos.shares = shares
            pos.current_price = price
            pos.synced_at = datetime.now(timezone.utc)
            updated_positions += 1
        else:
            pos = PortfolioPosition(
                user_id=user_uuid,
                ticker=ticker,
                shares=shares,
                avg_cost_basis=price,  # best approximation without purchase history
                current_price=price,
                position_type=holding.get("position_type", "long"),
                broker_source=broker_source,
                synced_at=datetime.now(timezone.utc),
                metadata_json={
                    "security_name": holding.get("security_name"),
                    "security_type": holding.get("security_type"),
                },
            )
            db.add(pos)
            new_positions += 1

    # Mark positions that disappeared (preserve history, set shares=0)
    for ticker in existing_tickers - new_tickers:
        pos = existing[ticker]
        if pos.shares != 0:
            pos.shares = 0.0
            pos.synced_at = datetime.now(timezone.utc)
            removed_positions += 1

    await db.commit()

    logger.info(
        f"Portfolio sync user={user_id}: "
        f"new={new_positions}, updated={updated_positions}, "
        f"removed={removed_positions}, total_value=${total_value:,.2f}"
    )

    return {
        "positions_synced": new_positions + updated_positions,
        "new_positions": new_positions,
        "updated_positions": updated_positions,
        "removed_positions": removed_positions,
        "total_value": round(total_value, 2),
    }


# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------

async def get_user_portfolio(db: AsyncSession, user_id: str) -> list[dict]:
    """Return active positions (shares > 0) for the user."""
    user_uuid = _to_uuid(user_id)
    result = await db.execute(
        select(PortfolioPosition)
        .where(
            PortfolioPosition.user_id == user_uuid,
            PortfolioPosition.shares > 0,
        )
        .order_by(PortfolioPosition.ticker)
    )
    positions = result.scalars().all()

    return [
        {
            "ticker": p.ticker,
            "shares": p.shares,
            "avg_cost_basis": p.avg_cost_basis,
            "current_price": p.current_price,
            "position_type": p.position_type,
            "broker_source": p.broker_source,
            "total_value": round(p.shares * (p.current_price or 0), 2),
            "security_name": (p.metadata_json or {}).get("security_name"),
            "security_type": (p.metadata_json or {}).get("security_type"),
            "synced_at": p.synced_at,
        }
        for p in positions
    ]


async def get_portfolio_tickers(db: AsyncSession, user_id: str) -> list[str]:
    """Return ticker symbols for all active positions (shares > 0)."""
    user_uuid = _to_uuid(user_id)
    result = await db.execute(
        select(PortfolioPosition.ticker).where(
            PortfolioPosition.user_id == user_uuid,
            PortfolioPosition.shares > 0,
        )
    )
    return [row[0] for row in result.all()]
