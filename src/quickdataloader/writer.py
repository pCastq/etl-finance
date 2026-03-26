"""Excel writer — adds new price columns and saves results back to file."""

import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

from quickdataloader.exceptions import FileReadError
from quickdataloader.stock import StockQuote

# Currency symbol map (ISO code -> symbol)
_CURRENCY_SYMBOLS = {
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "JPY": "¥",
}


def _format_price(price: float, currency_symbol: str) -> str:
    """Format a price with its currency symbol."""
    if price == int(price):
        return f"{int(price)}{currency_symbol}"
    return f"{price:.2f}{currency_symbol}"


def _format_gain_loss(old_price: float, new_price: float) -> str:
    """Calculate and format the gain/loss percentage."""
    if old_price == 0:
        return "N/A"
    pct = ((new_price - old_price) / old_price) * 100
    sign = "+" if pct >= 0 else ""
    return f"{sign}{pct:.2f}%"


def write_results(
    file_path: str | Path,
    original_df: pd.DataFrame,
    results: list[StockQuote | None],
) -> Path:
    """Write updated portfolio back to the Excel file.

    Creates a backup before overwriting. Rows where results[i] is None
    get "N/A" in the new columns.

    Args:
        file_path: Path to the original Excel file.
        original_df: The normalized DataFrame from reader.read_portfolio().
        results: List of StockQuote (or None for failed rows), one per row.

    Returns:
        Path to the written file.
    """
    file_path = Path(file_path)
    currency_symbol = original_df.attrs.get("currency_symbol", "$")
    raw_columns = original_df.attrs.get("raw_columns", {})
    is_headerless = original_df.attrs.get("headerless", False)

    # Read the original file to preserve formatting
    try:
        if is_headerless:
            raw_df = pd.read_excel(file_path, header=None)
            raw_df = raw_df.dropna(how="all").reset_index(drop=True)
        else:
            raw_df = pd.read_excel(file_path)
    except Exception as e:
        raise FileReadError(f"Cannot re-read file for writing: {e}") from e

    # Build new columns
    new_prices = []
    new_dates = []
    gain_losses = []

    for i, quote in enumerate(results):
        if quote is None:
            new_prices.append("N/A")
            new_dates.append("N/A")
            gain_losses.append("N/A")
        else:
            # Use the currency symbol from the quote or fall back to original
            sym = _CURRENCY_SYMBOLS.get(quote.currency, currency_symbol)
            new_prices.append(_format_price(quote.price, sym))
            new_dates.append(quote.timestamp.strftime("%d/%m/%Y"))
            gain_losses.append(
                _format_gain_loss(original_df["price"].iloc[i], quote.price)
            )

    # For headerless files, use numeric column indices
    if is_headerless:
        next_col = len(raw_df.columns)
        raw_df[next_col] = new_prices
        raw_df[next_col + 1] = new_dates
        raw_df[next_col + 2] = gain_losses
    else:
        raw_df["New Price"] = new_prices
        raw_df["New Date"] = new_dates
        raw_df["Gain/Loss %"] = gain_losses

    # Create backup
    backup_name = f"{file_path.stem}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_path.suffix}"
    backup_path = file_path.parent / backup_name
    shutil.copy2(file_path, backup_path)

    # Write back
    try:
        raw_df.to_excel(
            file_path,
            index=False,
            header=not is_headerless,
            engine="openpyxl",
        )
    except PermissionError:
        raise FileReadError(
            f"Cannot write to {file_path} — the file may be open in Excel. "
            "Please close it and try again."
        )

    return file_path
