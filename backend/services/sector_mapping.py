"""
Static sector mapping for tickers used in portfolio impact analysis.
Maps ticker symbols to their GICS sector.
"""

SECTOR_MAP: dict[str, str] = {
    # Technology
    "AAPL": "Technology",
    "MSFT": "Technology",
    "NVDA": "Technology",
    "AVGO": "Technology",
    "ORCL": "Technology",
    "CRM": "Technology",
    "AMD": "Technology",
    "INTC": "Technology",
    "QCOM": "Technology",
    "TXN": "Technology",
    "AMAT": "Technology",
    "MU": "Technology",
    "SNOW": "Technology",
    "NOW": "Technology",
    "ADBE": "Technology",
    # Communication Services
    "GOOGL": "Communication Services",
    "GOOG": "Communication Services",
    "META": "Communication Services",
    "NFLX": "Communication Services",
    "DIS": "Communication Services",
    "CMCSA": "Communication Services",
    "T": "Communication Services",
    "VZ": "Communication Services",
    # Consumer Discretionary
    "AMZN": "Consumer Discretionary",
    "TSLA": "Consumer Discretionary",
    "HD": "Consumer Discretionary",
    "MCD": "Consumer Discretionary",
    "NKE": "Consumer Discretionary",
    "SBUX": "Consumer Discretionary",
    "TGT": "Consumer Discretionary",
    "BKNG": "Consumer Discretionary",
    # Consumer Staples
    "WMT": "Consumer Staples",
    "PG": "Consumer Staples",
    "KO": "Consumer Staples",
    "PEP": "Consumer Staples",
    "COST": "Consumer Staples",
    "PM": "Consumer Staples",
    # Healthcare
    "JNJ": "Healthcare",
    "LLY": "Healthcare",
    "UNH": "Healthcare",
    "MRK": "Healthcare",
    "ABBV": "Healthcare",
    "PFE": "Healthcare",
    "TMO": "Healthcare",
    "ABT": "Healthcare",
    # Financials
    "JPM": "Financials",
    "BAC": "Financials",
    "WFC": "Financials",
    "GS": "Financials",
    "MS": "Financials",
    "BRK.B": "Financials",
    "V": "Financials",
    "MA": "Financials",
    "AXP": "Financials",
    # Energy
    "XOM": "Energy",
    "CVX": "Energy",
    "COP": "Energy",
    "SLB": "Energy",
    "OXY": "Energy",
    # Industrials
    "CAT": "Industrials",
    "BA": "Industrials",
    "HON": "Industrials",
    "GE": "Industrials",
    "RTX": "Industrials",
    "UPS": "Industrials",
    # Materials
    "LIN": "Materials",
    "APD": "Materials",
    "FCX": "Materials",
    "NEM": "Materials",
    # Index / ETF
    "SPY": "ETF",
    "QQQ": "ETF",
    "IWM": "ETF",
    "DIA": "ETF",
    "GLD": "ETF",
    "TLT": "ETF",
    "XLF": "ETF",
    "XLE": "ETF",
    "XLK": "ETF",
}

# Reverse map: sector → list of tickers
_SECTOR_TO_TICKERS: dict[str, list[str]] = {}
for _ticker, _sector in SECTOR_MAP.items():
    _SECTOR_TO_TICKERS.setdefault(_sector, []).append(_ticker)


def get_sector(ticker: str) -> str:
    """Return the sector for a ticker, or 'Unknown' if not mapped."""
    return SECTOR_MAP.get(ticker.upper(), "Unknown")


def get_sector_tickers(sector: str) -> list[str]:
    """Return all tickers mapped to a given sector."""
    return list(_SECTOR_TO_TICKERS.get(sector, []))
