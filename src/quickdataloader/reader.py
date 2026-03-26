"""Excel file reader with column detection and data normalization."""

import re
from pathlib import Path

import pandas as pd

from quickdataloader.exceptions import FileReadError

# Column name aliases (case-insensitive matching)
_COLUMN_ALIASES = {
    "company": ["company", "azienda", "nome", "name", "società", "societa", "ticker"],
    "price": ["price", "prezzo", "valore", "value", "costo", "cost"],
    "date": ["date", "data", "data acquisto", "purchase date"],
}

_CURRENCY_PATTERN = re.compile(r"[^\d.,\-]+")

# Pattern to extract ticker from strings like ".AAPL - US0378331005" or "1AVAV - US0080731088"
_TICKER_ISIN_PATTERN = re.compile(r"^[.1X]*([A-Z]{2,6})\s*-?\s*[A-Z]{0,2}\d{8,12}$")
_TICKER_EXTRACT_PATTERN = re.compile(r"^[.1X]*([A-Z]{2,6})")


def _match_column(columns: list[str], aliases: list[str]) -> str | None:
    """Find a column name matching any of the given aliases (case-insensitive)."""
    lower_map = {col.strip().lower(): col for col in columns}
    for alias in aliases:
        if alias in lower_map:
            return lower_map[alias]
    return None


def _parse_price(value: object) -> float:
    """Strip currency symbols and parse a price value to float."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    text = _CURRENCY_PATTERN.sub("", text).strip()
    # Handle comma as decimal separator (European format)
    if "," in text and "." in text:
        text = text.replace(",", "")  # 1,234.56
    elif "," in text:
        text = text.replace(",", ".")  # 12,50 -> 12.50
    try:
        return float(text)
    except ValueError:
        raise FileReadError(f"Cannot parse price value: {value}")


def _detect_currency(value: object) -> str:
    """Extract currency symbol from a price value."""
    text = str(value).strip()
    match = re.search(r"[$€£¥]", text)
    return match.group(0) if match else "$"


def _extract_ticker(value: str) -> str | None:
    """Extract a clean ticker symbol from strings like '.AAPL - US0378331005'.

    Handles various prefix patterns: .AAPL, 1AVAV, X.ASME, AMZN, etc.
    Returns None for pure ISINs like 'US0320951017'.
    """
    text = value.strip()
    if not text or text == "nan":
        return None

    # Skip pure ISINs (2 letter country + 10 alphanumeric): "US0320951017", "IL0010811243"
    if re.match(r"^[A-Z]{2}[A-Z0-9]{10}$", text):
        return None

    # Pattern: ".AAPL - US0378331005" or "1AVAV - US0080731088" or "URNU - IE000NDWFGA5"
    # Split on " - " to separate ticker part from ISIN part
    if " - " in text:
        ticker_part = text.split(" - ")[0].strip()
    else:
        ticker_part = text

    # Strip leading dots, digits, "X." prefix
    # ".AAPL" -> "AAPL", "1AVAV" -> "AVAV", "X.ASME" -> "ASME"
    cleaned = re.sub(r"^[.0-9]*X?\.?", "", ticker_part).strip()
    if cleaned and cleaned.isalpha() and 2 <= len(cleaned) <= 6:
        return cleaned.upper()

    return None


def _is_headerless(df: pd.DataFrame) -> bool:
    """Detect if a DataFrame was read without proper headers.

    Heuristic: if column names look like data (not standard header names),
    the file likely has no header row.
    """
    cols = [str(c).strip().lower() for c in df.columns]
    known_aliases = set()
    for aliases in _COLUMN_ALIASES.values():
        known_aliases.update(aliases)

    # If any column matches a known alias, it has headers
    for col in cols:
        if col in known_aliases:
            return False

    # If first column name is a long string (looks like company name), headerless
    first_col = str(df.columns[0]).strip()
    if len(first_col) > 10 and any(c.isalpha() for c in first_col):
        return True

    return False


def _read_headerless(file_path: Path) -> pd.DataFrame:
    """Read a headerless Excel file and normalize it.

    Expected format: col0=company name, col1=ticker/ISIN, col2=price (numeric).
    No date column.
    """
    try:
        df = pd.read_excel(file_path, header=None)
    except Exception as e:
        raise FileReadError(f"Cannot read Excel file: {e}") from e

    # Drop completely empty rows
    df = df.dropna(how="all").reset_index(drop=True)

    if df.empty:
        raise FileReadError("The file contains no data")

    if len(df.columns) < 2:
        raise FileReadError(
            f"Headerless file needs at least 2 columns (company + price), found {len(df.columns)}"
        )

    # Detect which column is the price (numeric)
    price_col = None
    for i in range(len(df.columns) - 1, -1, -1):
        if pd.api.types.is_numeric_dtype(df[i]):
            price_col = i
            break
    if price_col is None:
        raise FileReadError("Cannot detect a numeric price column")

    company_col = 0
    ticker_col = 1 if len(df.columns) >= 3 and price_col != 1 else None

    # Build result
    result = pd.DataFrame()
    result["company"] = df[company_col].astype(str).str.strip()
    result["price"] = df[price_col].apply(_parse_price)
    result["date"] = pd.NaT  # No date column in headerless files
    result["currency_symbol"] = "$"

    # Extract tickers: first try from ticker/ISIN column, fallback to parentheses in company name
    if ticker_col is not None:
        tickers = []
        for idx in range(len(df)):
            # Try from col1 (ticker/ISIN column)
            col1_val = str(df.iloc[idx, ticker_col])
            ticker = _extract_ticker(col1_val) if col1_val != "nan" else None

            # Fallback: extract ticker from parentheses in company name
            # e.g. "Amphenol Corporation (1APH)" -> "APH", "CrowdStrike Holdings Inc (1CRWD)" -> "CRWD"
            if ticker is None:
                company_val = str(df.iloc[idx, company_col])
                paren_match = re.search(r"\(([^)]+)\)", company_val)
                if paren_match:
                    raw_ticker = paren_match.group(1).strip()
                    # Strip leading digits/dots (e.g. "1APH" -> "APH", "0ZQq" -> "ZQq")
                    cleaned = re.sub(r"^[.0-9X]*", "", raw_ticker).strip()
                    if cleaned and len(cleaned) >= 2:
                        ticker = cleaned.upper()

            tickers.append(ticker)
        result["ticker"] = tickers

    # Attach metadata
    result.attrs["raw_columns"] = {"company": company_col, "price": price_col}
    if ticker_col is not None:
        result.attrs["raw_columns"]["ticker"] = ticker_col
    result.attrs["currency_symbol"] = "$"
    result.attrs["headerless"] = True

    return result


def read_portfolio(file_path: str | Path) -> pd.DataFrame:
    """Read an Excel portfolio file and return a normalized DataFrame.

    Returns a DataFrame with columns: company, price, date, currency_symbol
    Optionally includes 'ticker' column if extracted from the file.
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileReadError(f"File not found: {file_path}")
    if file_path.suffix.lower() not in (".xls", ".xlsx"):
        raise FileReadError(f"Unsupported file format: {file_path.suffix}")

    try:
        df = pd.read_excel(file_path)
    except Exception as e:
        raise FileReadError(f"Cannot read Excel file: {e}") from e

    if df.empty:
        raise FileReadError("The file contains no data")

    # Check if the file is headerless (first row is data, not column names)
    if _is_headerless(df):
        return _read_headerless(file_path)

    # Standard path: file has proper headers
    col_company = _match_column(df.columns.tolist(), _COLUMN_ALIASES["company"])
    col_price = _match_column(df.columns.tolist(), _COLUMN_ALIASES["price"])
    col_date = _match_column(df.columns.tolist(), _COLUMN_ALIASES["date"])

    if not col_company or not col_price:
        missing = []
        if not col_company:
            missing.append("company/azienda")
        if not col_price:
            missing.append("price/prezzo")
        raise FileReadError(
            f"Missing required columns: {', '.join(missing)}. "
            f"Found columns: {list(df.columns)}"
        )

    # Store original column names for the writer
    raw_columns = {
        "company": col_company,
        "price": col_price,
    }
    if col_date:
        raw_columns["date"] = col_date

    # Detect currency from first non-null price
    first_price = df[col_price].dropna().iloc[0] if not df[col_price].dropna().empty else "$"
    currency_symbol = _detect_currency(first_price)

    # Normalize
    result = pd.DataFrame()
    result["company"] = df[col_company].astype(str).str.strip()
    result["price"] = df[col_price].apply(_parse_price)

    if col_date:
        result["date"] = pd.to_datetime(df[col_date], dayfirst=True)
    else:
        result["date"] = pd.NaT

    result["currency_symbol"] = currency_symbol

    # Attach metadata
    result.attrs["raw_columns"] = raw_columns
    result.attrs["currency_symbol"] = currency_symbol
    result.attrs["headerless"] = False

    return result
