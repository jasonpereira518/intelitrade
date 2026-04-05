"""
Realistic mock portfolio used in development when PLAID_CLIENT_ID is not set.
Returns the same structure as PlaidClient.get_holdings() so the sync pipeline
works identically in dev and production.
"""


def get_mock_holdings() -> list[dict]:
    return [
        {
            "ticker": "AAPL",
            "shares": 50.0,
            "current_price": 185.00,
            "position_type": "long",
            "security_name": "Apple Inc.",
            "security_type": "equity",
        },
        {
            "ticker": "MSFT",
            "shares": 30.0,
            "current_price": 420.00,
            "position_type": "long",
            "security_name": "Microsoft Corporation",
            "security_type": "equity",
        },
        {
            "ticker": "GOOGL",
            "shares": 20.0,
            "current_price": 175.00,
            "position_type": "long",
            "security_name": "Alphabet Inc.",
            "security_type": "equity",
        },
        {
            "ticker": "AMZN",
            "shares": 25.0,
            "current_price": 185.00,
            "position_type": "long",
            "security_name": "Amazon.com Inc.",
            "security_type": "equity",
        },
        {
            "ticker": "NVDA",
            "shares": 40.0,
            "current_price": 880.00,
            "position_type": "long",
            "security_name": "NVIDIA Corporation",
            "security_type": "equity",
        },
        {
            "ticker": "META",
            "shares": 15.0,
            "current_price": 500.00,
            "position_type": "long",
            "security_name": "Meta Platforms Inc.",
            "security_type": "equity",
        },
        {
            "ticker": "JPM",
            "shares": 35.0,
            "current_price": 195.00,
            "position_type": "long",
            "security_name": "JPMorgan Chase & Co.",
            "security_type": "equity",
        },
        {
            "ticker": "SPY",
            "shares": 100.0,
            "current_price": 520.00,
            "position_type": "long",
            "security_name": "SPDR S&P 500 ETF Trust",
            "security_type": "etf",
        },
        {
            "ticker": "QQQ",
            "shares": 50.0,
            "current_price": 445.00,
            "position_type": "long",
            "security_name": "Invesco QQQ Trust",
            "security_type": "etf",
        },
        {
            "ticker": "TSLA",
            "shares": 20.0,
            "current_price": 175.00,
            "position_type": "long",
            "security_name": "Tesla Inc.",
            "security_type": "equity",
        },
    ]
