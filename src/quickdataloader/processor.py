"""Orchestration module — ties reader, stock, and writer together."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from quickdataloader.exceptions import (
    PriceFetchError,
    QuickDataLoaderError,
    TickerResolutionError,
)
from quickdataloader.reader import read_portfolio
from quickdataloader.stock import StockQuote, fetch_current_price, get_stock_data
from quickdataloader.writer import write_results


@dataclass
class FailureDetail:
    row: int
    company: str
    reason: str


@dataclass
class ProcessingResult:
    file_path: str
    rows_total: int = 0
    rows_ok: int = 0
    rows_failed: int = 0
    failures: list[FailureDetail] = field(default_factory=list)


def process_file(
    file_path: str | Path,
    delay: float = 0.5,
    on_progress: Callable | None = None,
) -> ProcessingResult:
    """Main entry point. Read portfolio, fetch prices, write results.

    Args:
        file_path: Path to the Excel file.
        delay: Seconds between API requests (rate limiting).
        on_progress: Optional callback(row_index, total, company_name) for progress.

    Returns:
        ProcessingResult with summary of successes and failures.
    """
    file_path = Path(file_path)
    df = read_portfolio(file_path)
    has_ticker = "ticker" in df.columns

    result = ProcessingResult(file_path=str(file_path), rows_total=len(df))
    quotes: list[StockQuote | None] = []

    for i, row in df.iterrows():
        company = row["company"]
        ticker = row.get("ticker") if has_ticker else None
        if on_progress:
            on_progress(i, len(df), company)

        try:
            if ticker and str(ticker) != "None" and str(ticker) != "nan":
                # Use pre-extracted ticker directly (faster, skips resolve)
                quote = fetch_current_price(str(ticker))
                if delay > 0:
                    import time
                    time.sleep(delay)
            else:
                # Resolve ticker from company name
                quote = get_stock_data(company, delay=delay)
            quotes.append(quote)
            result.rows_ok += 1
        except (TickerResolutionError, PriceFetchError) as e:
            # If direct ticker failed, try resolving by company name as fallback
            if ticker:
                try:
                    quote = get_stock_data(company, delay=delay)
                    quotes.append(quote)
                    result.rows_ok += 1
                    continue
                except (TickerResolutionError, PriceFetchError, QuickDataLoaderError):
                    pass
            quotes.append(None)
            result.rows_failed += 1
            result.failures.append(
                FailureDetail(row=i + 1, company=company, reason=str(e))
            )
        except QuickDataLoaderError as e:
            quotes.append(None)
            result.rows_failed += 1
            result.failures.append(
                FailureDetail(row=i + 1, company=company, reason=str(e))
            )

    write_results(file_path, df, quotes)
    return result
