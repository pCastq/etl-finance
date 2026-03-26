"""Stock price fetching and ticker resolution via Yahoo Finance."""

import time
from datetime import datetime, timezone
from typing import NamedTuple

import yfinance as yf

from quickdataloader.exceptions import PriceFetchError, TickerResolutionError


class StockQuote(NamedTuple):
    symbol: str
    price: float
    currency: str
    timestamp: datetime


# Module-level cache for ticker resolution (persists for the session)
_ticker_cache: dict[str, str] = {}


def resolve_ticker(company_name: str) -> str:
    """Resolve a company name or ticker symbol to a Yahoo Finance ticker.

    Strategy:
    1. Try the input directly as a ticker (fast path for "AAPL", "MSFT", etc.)
    2. If that fails, use Yahoo Finance search to find the best match.
    """
    name = company_name.strip()
    if name.upper() in _ticker_cache:
        return _ticker_cache[name.upper()]

    # 1. Try as a direct ticker symbol
    try:
        ticker = yf.Ticker(name)
        fast_info = ticker.fast_info
        if fast_info.get("lastPrice") is not None:
            _ticker_cache[name.upper()] = name.upper()
            return name.upper()
    except Exception:
        pass

    # 2. Search by company name
    try:
        results = yf.Search(name, max_results=5)
        quotes = results.quotes
        if quotes:
            # Take the first equity result, or the first result overall
            for q in quotes:
                if q.get("quoteType") == "EQUITY":
                    symbol = q["symbol"]
                    _ticker_cache[name.upper()] = symbol
                    return symbol
            # Fallback to first result if no equity found
            symbol = quotes[0]["symbol"]
            _ticker_cache[name.upper()] = symbol
            return symbol
    except Exception:
        pass

    raise TickerResolutionError(company_name)


def fetch_current_price(ticker: str) -> StockQuote:
    """Fetch the latest available price for a ticker symbol."""
    try:
        t = yf.Ticker(ticker)
        fast_info = t.fast_info

        price = fast_info.get("lastPrice")
        if price is None:
            # Fallback to info dict
            info = t.info
            price = info.get("currentPrice") or info.get("regularMarketPrice")

        if price is None:
            raise PriceFetchError(ticker, f"No price data available for {ticker}")

        currency = fast_info.get("currency", "USD")
        now = datetime.now(timezone.utc)

        return StockQuote(
            symbol=ticker,
            price=float(price),
            currency=str(currency),
            timestamp=now,
        )
    except PriceFetchError:
        raise
    except Exception as e:
        raise PriceFetchError(ticker, f"Failed to fetch price for {ticker}: {e}") from e


def get_stock_data(company_name: str, delay: float = 0.5) -> StockQuote:
    """Resolve company name to ticker and fetch current price.

    Args:
        company_name: Company name or ticker symbol.
        delay: Seconds to wait after the request (rate limiting).
    """
    ticker = resolve_ticker(company_name)
    quote = fetch_current_price(ticker)
    if delay > 0:
        time.sleep(delay)
    return quote


def clear_cache() -> None:
    """Clear the ticker resolution cache."""
    _ticker_cache.clear()
