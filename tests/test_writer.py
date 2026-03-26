"""Tests for the writer module."""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quickdataloader.stock import StockQuote
from quickdataloader.writer import write_results, _format_price, _format_gain_loss


class TestFormatPrice:
    def test_integer_price(self):
        assert _format_price(328.0, "$") == "328$"

    def test_decimal_price(self):
        assert _format_price(11.80, "$") == "11.80$"

    def test_euro(self):
        assert _format_price(98.0, "€") == "98€"


class TestFormatGainLoss:
    def test_gain(self):
        assert _format_gain_loss(100, 110) == "+10.00%"

    def test_loss(self):
        assert _format_gain_loss(100, 90) == "-10.00%"

    def test_zero_change(self):
        assert _format_gain_loss(100, 100) == "+0.00%"

    def test_zero_old_price(self):
        assert _format_gain_loss(0, 100) == "N/A"


class TestWriteResults:
    def test_writes_updated_file(self, tmp_path):
        # Create a source Excel file
        src = tmp_path / "portfolio.xlsx"
        raw_data = {
            "Azienda": ["Apple", "Microsoft"],
            "Prezzo": ["328$", "98$"],
            "Data": ["21/03/2026", "21/03/2026"],
        }
        pd.DataFrame(raw_data).to_excel(src, index=False)

        # Prepare normalized df (as reader would produce)
        df = pd.DataFrame(
            {
                "company": ["Apple", "Microsoft"],
                "price": [328.0, 98.0],
                "date": pd.to_datetime(["2026-03-21", "2026-03-21"]),
                "currency_symbol": ["$", "$"],
            }
        )
        df.attrs["currency_symbol"] = "$"
        df.attrs["raw_columns"] = {
            "company": "Azienda",
            "price": "Prezzo",
            "date": "Data",
        }

        now = datetime(2026, 3, 23, 12, 0, 0, tzinfo=timezone.utc)
        results = [
            StockQuote("AAPL", 330.0, "USD", now),
            StockQuote("MSFT", 90.0, "USD", now),
        ]

        write_results(src, df, results)

        # Read back and verify
        updated = pd.read_excel(src)
        assert "New Price" in updated.columns
        assert "New Date" in updated.columns
        assert "Gain/Loss %" in updated.columns
        assert updated["New Price"].iloc[0] == "330$"
        assert updated["Gain/Loss %"].iloc[0] == "+0.61%"
        assert updated["Gain/Loss %"].iloc[1] == "-8.16%"

    def test_handles_none_results(self, tmp_path):
        src = tmp_path / "portfolio.xlsx"
        pd.DataFrame(
            {"Azienda": ["FakeCo"], "Prezzo": ["10$"], "Data": ["01/01/2026"]}
        ).to_excel(src, index=False)

        df = pd.DataFrame(
            {
                "company": ["FakeCo"],
                "price": [10.0],
                "date": pd.to_datetime(["2026-01-01"]),
                "currency_symbol": ["$"],
            }
        )
        df.attrs["currency_symbol"] = "$"
        df.attrs["raw_columns"] = {
            "company": "Azienda",
            "price": "Prezzo",
            "date": "Data",
        }

        write_results(src, df, [None])

        updated = pd.read_excel(src)
        # Excel/pandas converts "N/A" string to NaN on read-back
        assert pd.isna(updated["New Price"].iloc[0])
        assert pd.isna(updated["Gain/Loss %"].iloc[0])

    def test_creates_backup(self, tmp_path):
        src = tmp_path / "portfolio.xlsx"
        pd.DataFrame(
            {"Azienda": ["Apple"], "Prezzo": ["328$"], "Data": ["21/03/2026"]}
        ).to_excel(src, index=False)

        df = pd.DataFrame(
            {
                "company": ["Apple"],
                "price": [328.0],
                "date": pd.to_datetime(["2026-03-21"]),
                "currency_symbol": ["$"],
            }
        )
        df.attrs["currency_symbol"] = "$"
        df.attrs["raw_columns"] = {
            "company": "Azienda",
            "price": "Prezzo",
            "date": "Data",
        }

        now = datetime(2026, 3, 23, tzinfo=timezone.utc)
        write_results(src, df, [StockQuote("AAPL", 330.0, "USD", now)])

        backups = list(tmp_path.glob("portfolio_backup_*.xlsx"))
        assert len(backups) == 1
