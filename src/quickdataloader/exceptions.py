class QuickDataLoaderError(Exception):
    """Base exception for QuickDataLoader."""


class FileReadError(QuickDataLoaderError):
    """Raised when the input file cannot be read or has an invalid format."""


class TickerResolutionError(QuickDataLoaderError):
    """Raised when a company name cannot be resolved to a ticker symbol."""

    def __init__(self, company_name: str, message: str | None = None):
        self.company_name = company_name
        super().__init__(message or f"Cannot resolve ticker for: {company_name}")


class PriceFetchError(QuickDataLoaderError):
    """Raised when stock price data cannot be fetched."""

    def __init__(self, ticker: str, message: str | None = None):
        self.ticker = ticker
        super().__init__(message or f"Cannot fetch price for ticker: {ticker}")
