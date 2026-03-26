"""Tests for the reader module."""

import pandas as pd
import pytest
from pathlib import Path

from quickdataloader.reader import read_portfolio, _parse_price, _detect_currency
from quickdataloader.exceptions import FileReadError

FIXTURES = Path(__file__).parent / "fixtures"


class TestParsePrice:
    def test_float_passthrough(self):
        assert _parse_price(328.0) == 328.0

    def test_int_passthrough(self):
        assert _parse_price(100) == 100.0

    def test_dollar_suffix(self):
        assert _parse_price("328$") == 328.0

    def test_dollar_prefix(self):
        assert _parse_price("$328") == 328.0

    def test_euro(self):
        assert _parse_price("98€") == 98.0

    def test_decimal_with_symbol(self):
        assert _parse_price("11.8$") == 11.8

    def test_european_decimal(self):
        assert _parse_price("11,80€") == 11.80

    def test_thousands_separator(self):
        assert _parse_price("1,234.56$") == 1234.56

    def test_invalid_raises(self):
        with pytest.raises(FileReadError):
            _parse_price("not_a_price")


class TestDetectCurrency:
    def test_dollar(self):
        assert _detect_currency("328$") == "$"

    def test_euro(self):
        assert _detect_currency("98€") == "€"

    def test_no_symbol_defaults_dollar(self):
        assert _detect_currency("328") == "$"


class TestReadPortfolio:
    def test_reads_sample_file(self):
        sample = FIXTURES / "sample_input.xlsx"
        if not sample.exists():
            pytest.skip("sample_input.xlsx not generated yet")
        df = read_portfolio(sample)
        assert len(df) == 5
        assert list(df.columns) == ["company", "price", "date", "currency_symbol"]
        assert df["company"].iloc[0] == "Apple"
        assert df["price"].iloc[0] == 328.0

    def test_file_not_found(self):
        with pytest.raises(FileReadError, match="File not found"):
            read_portfolio("/nonexistent/file.xlsx")

    def test_unsupported_format(self, tmp_path):
        f = tmp_path / "data.csv"
        f.write_text("a,b,c")
        with pytest.raises(FileReadError, match="Unsupported file format"):
            read_portfolio(f)

    def test_missing_columns(self, tmp_path):
        f = tmp_path / "bad.xlsx"
        pd.DataFrame({"foo": [1], "bar": [2]}).to_excel(f, index=False)
        with pytest.raises(FileReadError, match="Missing required columns"):
            read_portfolio(f)
