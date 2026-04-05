"""
Plaid API integration — broker aggregation layer supporting Robinhood, Fidelity,
Schwab, and most major US brokerages through a single API.

Dev mode: when PLAID_CLIENT_ID is unset and ENVIRONMENT=development, all methods
that would call Plaid instead return mock data so the full pipeline is exercisable
without a Plaid account.
"""
import logging

import httpx

from config import settings

logger = logging.getLogger(__name__)

# Supported security types we persist; everything else (cash, etc.) is skipped
_KEEP_TYPES = {"equity", "etf", "mutual fund", "option", "cryptocurrency", "fixed income"}


def _plaid_url(path: str) -> str:
    env = (settings.PLAID_ENV or "sandbox").lower()
    base = (
        "https://production.plaid.com"
        if env == "production"
        else f"https://{env}.plaid.com"
    )
    return f"{base}{path}"


class PlaidClient:
    def __init__(self) -> None:
        self.client_id: str | None = settings.PLAID_CLIENT_ID
        self.secret: str | None = settings.PLAID_SECRET

        if not self.client_id:
            if settings.ENVIRONMENT == "development":
                logger.info(
                    "PLAID_CLIENT_ID not set — using mock portfolio data (dev mode)"
                )
            else:
                logger.warning(
                    "PLAID_CLIENT_ID not set — portfolio integration disabled"
                )

    def _is_dev_mock(self) -> bool:
        return not self.client_id and settings.ENVIRONMENT == "development"

    def _base_body(self) -> dict:
        return {"client_id": self.client_id, "secret": self.secret}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create_link_token(self, user_id: str) -> str:
        """
        Create a Plaid Link token that the frontend uses to open the Link modal.
        Returns the link_token string, or "" on failure.
        """
        if self._is_dev_mock():
            logger.info("create_link_token: returning mock token (dev mode)")
            return "link-sandbox-mock-token"

        if not self.client_id:
            logger.warning("create_link_token called without Plaid credentials")
            return ""

        body = {
            **self._base_body(),
            "user": {"client_user_id": user_id},
            "client_name": "Intelitrade",
            "products": ["investments"],
            "country_codes": ["US"],
            "language": "en",
        }
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(_plaid_url("/link/token/create"), json=body)
                resp.raise_for_status()
                return resp.json()["link_token"]
        except Exception as exc:
            logger.error(f"create_link_token failed: {exc}")
            return ""

    async def exchange_public_token(self, public_token: str) -> str:
        """
        Exchange a one-time public_token (from Plaid Link) for a persistent
        access_token. Returns "" on failure.
        """
        if self._is_dev_mock():
            logger.info("exchange_public_token: returning mock access token (dev mode)")
            return "access-sandbox-mock"

        if not self.client_id:
            logger.warning("exchange_public_token called without Plaid credentials")
            return ""

        body = {**self._base_body(), "public_token": public_token}
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    _plaid_url("/item/public_token/exchange"), json=body
                )
                resp.raise_for_status()
                return resp.json()["access_token"]
        except Exception as exc:
            logger.error(f"exchange_public_token failed: {exc}")
            return ""

    async def get_holdings(self, access_token: str) -> list[dict]:
        """
        Fetch all investment holdings for the linked brokerage account.
        Returns a normalised list of holding dicts ready for portfolio_sync.
        """
        if self._is_dev_mock():
            logger.info("get_holdings: returning mock portfolio (dev mode)")
            from services.broker.mock_portfolio import get_mock_holdings
            return get_mock_holdings()

        if not self.client_id:
            logger.warning("get_holdings called without Plaid credentials")
            return []

        body = {**self._base_body(), "access_token": access_token}
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    _plaid_url("/investments/holdings/get"), json=body
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error(f"get_holdings failed: {exc}")
            return []

        # Build security lookup: security_id → security dict
        securities: dict[str, dict] = {
            s["security_id"]: s for s in data.get("securities", [])
        }

        holdings: list[dict] = []
        for h in data.get("holdings", []):
            sec = securities.get(h.get("security_id", ""), {})
            ticker = sec.get("ticker_symbol") or ""
            sec_type = (sec.get("type") or "").lower()

            if not ticker or sec_type not in _KEEP_TYPES:
                continue

            quantity = h.get("quantity", 0.0)
            price = h.get("close_price") or h.get("institution_price") or 0.0

            holdings.append(
                {
                    "ticker": ticker.upper(),
                    "shares": float(quantity),
                    "current_price": float(price),
                    "position_type": "short" if quantity < 0 else "long",
                    "security_name": sec.get("name", ""),
                    "security_type": sec_type,
                }
            )

        return holdings

    async def get_accounts(self, access_token: str) -> list[dict]:
        """
        Return investment account metadata from the same holdings endpoint.
        """
        if self._is_dev_mock():
            return [
                {
                    "account_id": "mock-account-001",
                    "name": "Mock Brokerage Account",
                    "type": "investment",
                    "subtype": "brokerage",
                    "balance_current": 198_900.00,
                    "balance_available": None,
                }
            ]

        if not self.client_id:
            return []

        body = {**self._base_body(), "access_token": access_token}
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    _plaid_url("/investments/holdings/get"), json=body
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.error(f"get_accounts failed: {exc}")
            return []

        return [
            {
                "account_id": a.get("account_id"),
                "name": a.get("name"),
                "type": a.get("type"),
                "subtype": a.get("subtype"),
                "balance_current": (a.get("balances") or {}).get("current"),
                "balance_available": (a.get("balances") or {}).get("available"),
            }
            for a in data.get("accounts", [])
        ]


# Module-level singleton
plaid_client = PlaidClient()
