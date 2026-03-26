"""Tests for the processor module."""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from quickdataloader.exceptions import TickerResolutionError
from quickdataloader.processor import process_file
from quickdataloader.stock import StockQuote


class TestProcessFile:
    @patch("quickdataloader.processor.get_stock_data")
    def test_all_succeed(self, mock_get, tmp_path):
        # Create input file
        src = tmp_path / "portfolio.xlsx"
        pd.DataFrame(
            {
                "Azienda": ["Apple", "Microsoft"],
                "Prezzo": ["328$", "98$"],
                "Data": ["21/03/2026", "21/03/2026"],
            }
        ).to_excel(src, index=False)

        now = datetime(2026, 3, 23, tzinfo=timezone.utc)
        mock_get.side_effect = [
            StockQuote("AAPL", 330.0, "USD", now),
            StockQuote("MSFT", 90.0, "USD", now),
        ]

        result = process_file(src, delay=0)
        assert result.rows_total == 2
        assert result.rows_ok == 2
        assert result.rows_failed == 0

        # Verify the file was updated
        updated = pd.read_excel(src)
        assert "New Price" in updated.columns

    @patch("quickdataloader.processor.get_stock_data")
    def test_partial_failure(self, mock_get, tmp_path):
        src = tmp_path / "portfolio.xlsx"
        pd.DataFrame(
            {
                "Azienda": ["Apple", "FakeCo"],
                "Prezzo": ["328$", "10$"],
                "Data": ["21/03/2026", "21/03/2026"],
            }
        ).to_excel(src, index=False)

        now = datetime(2026, 3, 23, tzinfo=timezone.utc)
        mock_get.side_effect = [
            StockQuote("AAPL", 330.0, "USD", now),
            TickerResolutionError("FakeCo"),
        ]

        result = process_file(src, delay=0)
        assert result.rows_ok == 1
        assert result.rows_failed == 1
        assert result.failures[0].company == "FakeCo"

        # File should still be updated (with N/A for failed row)
        updated = pd.read_excel(src)
        # Excel/pandas converts "N/A" string to NaN on read-back
        assert pd.isna(updated["New Price"].iloc[1])
