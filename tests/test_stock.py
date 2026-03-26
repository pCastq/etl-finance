"""Tests for the stock module (mocked yfinance calls)."""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from quickdataloader.exceptions import PriceFetchError, TickerResolutionError
from quickdataloader.stock import (
    StockQuote,
    clear_cache,
    fetch_current_price,
    get_stock_data,
    resolve_ticker,
)


@pytest.fixture(autouse=True)
def _clear_ticker_cache():
    """Clear the ticker cache before each test."""
    clear_cache()
    yield
    clear_cache()


class TestResolveTicker:
    @patch("quickdataloader.stock.yf")
    def test_direct_ticker(self, mock_yf):
        """If the name is already a valid ticker, return it directly."""
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.return_value = 150.0
        mock_yf.Ticker.return_value = mock_ticker
        assert resolve_ticker("AAPL") == "AAPL"

    @patch("quickdataloader.stock.yf")
    def test_search_fallback(self, mock_yf):
        """If direct ticker fails, search by name."""
        # Direct ticker fails
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.return_value = None
        mock_yf.Ticker.return_value = mock_ticker

        # Search succeeds
        mock_search = MagicMock()
        mock_search.quotes = [
            {"symbol": "AAPL", "quoteType": "EQUITY", "shortName": "Apple Inc."}
        ]
        mock_yf.Search.return_value = mock_search

        assert resolve_ticker("Apple") == "AAPL"

    @patch("quickdataloader.stock.yf")
    def test_unresolvable_raises(self, mock_yf):
        """If nothing works, raise TickerResolutionError."""
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.return_value = None
        mock_yf.Ticker.return_value = mock_ticker
        mock_search = MagicMock()
        mock_search.quotes = []
        mock_yf.Search.return_value = mock_search

        with pytest.raises(TickerResolutionError):
            resolve_ticker("FakeCompanyXYZ123")

    @patch("quickdataloader.stock.yf")
    def test_cache_hit(self, mock_yf):
        """Second call for the same name should use cache."""
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.return_value = 150.0
        mock_yf.Ticker.return_value = mock_ticker

        resolve_ticker("MSFT")
        resolve_ticker("MSFT")
        # Ticker() should be called only once for the direct check
        assert mock_yf.Ticker.call_count == 1


class TestFetchCurrentPrice:
    @patch("quickdataloader.stock.yf")
    def test_success(self, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.side_effect = lambda k, d=None: {
            "lastPrice": 175.50,
            "currency": "USD",
        }.get(k, d)
        mock_yf.Ticker.return_value = mock_ticker

        quote = fetch_current_price("AAPL")
        assert quote.symbol == "AAPL"
        assert quote.price == 175.50
        assert quote.currency == "USD"

    @patch("quickdataloader.stock.yf")
    def test_no_price_raises(self, mock_yf):
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.return_value = None
        mock_ticker.info = {}
        mock_yf.Ticker.return_value = mock_ticker

        with pytest.raises(PriceFetchError):
            fetch_current_price("INVALID")


class TestGetStockData:
    @patch("quickdataloader.stock.time.sleep")
    @patch("quickdataloader.stock.yf")
    def test_combines_resolve_and_fetch(self, mock_yf, mock_sleep):
        mock_ticker = MagicMock()
        mock_ticker.fast_info.get.side_effect = lambda k, d=None: {
            "lastPrice": 300.0,
            "currency": "USD",
        }.get(k, d)
        mock_yf.Ticker.return_value = mock_ticker

        quote = get_stock_data("TSLA", delay=0.1)
        assert quote.price == 300.0
        mock_sleep.assert_called_once_with(0.1)
