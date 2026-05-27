"""Tests for database module.

Run with: python -m pytest tests/test_db.py -v
"""

from __future__ import annotations

import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from db import StockDatabase, SCHEMA_VERSION
from data_fetcher import StockBasicInfo, StockQuote


@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db = StockDatabase(db_path)
    yield db
    # Cleanup
    Path(db_path).unlink(missing_ok=True)


class TestStockOperations:
    """Test stock basic info operations."""

    def test_upsert_and_get_stock(self, temp_db):
        """Test inserting and retrieving a stock."""
        stock = StockBasicInfo(
            code="000001",
            name="平安银行",
            market="SZSE",
            last_price=10.5,
            change_percent=1.2,
            turnover_rate=0.5,
            total_market_value=1000000000.0,
            circulating_market_value=800000000.0,
        )
        
        temp_db.upsert_stock(stock)
        
        retrieved = temp_db.get_stock("000001")
        assert retrieved is not None
        assert retrieved.code == "000001"
        assert retrieved.name == "平安银行"
        assert retrieved.market == "SZSE"

    def test_sync_stocks_batch(self, temp_db):
        """Test batch syncing stocks."""
        stocks = [
            StockBasicInfo(
                code="000001", name="平安银行", market="SZSE",
                last_price=None, change_percent=None, turnover_rate=None,
                total_market_value=None, circulating_market_value=None
            ),
            StockBasicInfo(
                code="000002", name="万科A", market="SZSE",
                last_price=None, change_percent=None, turnover_rate=None,
                total_market_value=None, circulating_market_value=None
            ),
            StockBasicInfo(
                code="600000", name="浦发银行", market="SSE",
                last_price=None, change_percent=None, turnover_rate=None,
                total_market_value=None, circulating_market_value=None
            ),
        ]
        
        count = temp_db.sync_stocks(stocks)
        assert count == 3
        
        all_stocks = temp_db.get_all_stocks()
        assert len(all_stocks) == 3
        codes = {s.code for s in all_stocks}
        assert codes == {"000001", "000002", "600000"}

    def test_update_existing_stock(self, temp_db):
        """Test that upsert updates existing stock."""
        stock1 = StockBasicInfo(
            code="000001", name="平安银行", market="SZSE",
            last_price=None, change_percent=None, turnover_rate=None,
            total_market_value=None, circulating_market_value=None
        )
        temp_db.upsert_stock(stock1)
        
        # Update with new name
        stock2 = StockBasicInfo(
            code="000001", name="平安银行股份", market="SZSE",
            last_price=None, change_percent=None, turnover_rate=None,
            total_market_value=None, circulating_market_value=None
        )
        temp_db.upsert_stock(stock2)
        
        retrieved = temp_db.get_stock("000001")
        assert retrieved.name == "平安银行股份"


class TestQuoteOperations:
    """Test quote snapshot operations."""

    def test_save_and_get_quote(self, temp_db):
        """Test saving and retrieving a quote."""
        quote = StockQuote(
            code="000001",
            name="平安银行",
            market="SZSE",
            last_price=10.5,
            open_price=10.3,
            high_price=10.8,
            low_price=10.2,
            prev_close=10.4,
            change=0.1,
            change_percent=0.96,
            volume=1000000.0,
            amount=10500000.0,
            timestamp=datetime.now().isoformat(),
        )
        
        temp_db.save_quote(quote)
        
        retrieved = temp_db.get_latest_quote("000001")
        assert retrieved is not None
        assert retrieved["code"] == "000001"
        assert retrieved["name"] == "平安银行"
        assert abs(retrieved["last_price"] - 10.5) < 0.001

    def test_get_quote_history(self, temp_db):
        """Test retrieving quote history."""
        # Save multiple quotes
        for i in range(5):
            quote = StockQuote(
                code="000001",
                name="平安银行",
                market="SZSE",
                last_price=10.0 + i,
                open_price=10.0,
                high_price=10.5 + i,
                low_price=9.5,
                prev_close=10.0,
                change=float(i),
                change_percent=float(i) * 0.1,
                volume=1000000.0,
                amount=10500000.0,
                timestamp=(datetime.now() - timedelta(hours=i)).isoformat(),
            )
            temp_db.save_quote(quote)
        
        history = temp_db.get_quote_history("000001", days=7)
        assert len(history) == 5
        # Should be ordered by timestamp DESC
        assert history[0]["last_price"] == 10.0  # Most recent

    def test_get_nonexistent_quote(self, temp_db):
        """Test retrieving quote for non-existent stock."""
        retrieved = temp_db.get_latest_quote("999999")
        assert retrieved is None


class TestHistoryOperations:
    """Test K-line history operations."""

    def test_save_and_get_history(self, temp_db):
        """Test saving and retrieving K-line history."""
        # Create sample history DataFrame
        dates = pd.date_range(end=datetime.now(), periods=30, freq="D")
        df = pd.DataFrame({
            "date": dates,
            "open": [10.0 + i * 0.1 for i in range(30)],
            "high": [10.5 + i * 0.1 for i in range(30)],
            "low": [9.5 + i * 0.1 for i in range(30)],
            "close": [10.2 + i * 0.1 for i in range(30)],
            "volume": [1000000.0] * 30,
            "amount": [10500000.0] * 30,
            "turnover_rate": [0.5] * 30,
            "change_percent": [1.0] * 30,
        })
        
        count = temp_db.save_history("000001", df)
        assert count == 30
        
        retrieved = temp_db.get_history("000001", days=30)
        assert len(retrieved) == 30
        assert "open" in retrieved.columns
        assert "close" in retrieved.columns

    def test_history_upsert(self, temp_db):
        """Test that history upserts on conflict."""
        date = datetime.now().strftime("%Y-%m-%d")
        df1 = pd.DataFrame({
            "date": [date],
            "open": [10.0],
            "high": [11.0],
            "low": [9.0],
            "close": [10.5],
            "volume": [1000000.0],
            "amount": [10500000.0],
            "turnover_rate": [0.5],
            "change_percent": [1.0],
        })
        
        temp_db.save_history("000001", df1)
        
        # Update same date
        df2 = pd.DataFrame({
            "date": [date],
            "open": [10.5],  # Changed
            "high": [11.5],  # Changed
            "low": [9.5],    # Changed
            "close": [11.0], # Changed
            "volume": [1100000.0],
            "amount": [11500000.0],
            "turnover_rate": [0.6],
            "change_percent": [2.0],
        })
        
        temp_db.save_history("000001", df2)
        
        retrieved = temp_db.get_history("000001", days=1)
        assert len(retrieved) == 1
        assert abs(retrieved.iloc[0]["close"] - 11.0) < 0.001

    def test_has_history(self, temp_db):
        """Test checking if history exists."""
        # Initially no history
        assert not temp_db.has_history("000001", min_days=30)
        
        # Add some history
        dates = pd.date_range(end=datetime.now(), periods=50, freq="D")
        df = pd.DataFrame({
            "date": dates,
            "open": [10.0] * 50,
            "high": [11.0] * 50,
            "low": [9.0] * 50,
            "close": [10.5] * 50,
            "volume": [1000000.0] * 50,
            "amount": [10500000.0] * 50,
            "turnover_rate": [0.5] * 50,
            "change_percent": [1.0] * 50,
        })
        temp_db.save_history("000001", df)
        
        assert temp_db.has_history("000001", min_days=30)
        assert not temp_db.has_history("000001", min_days=100)


class TestSignalOperations:
    """Test analysis signal operations."""

    def test_save_and_get_signals(self, temp_db):
        """Test saving and retrieving signals."""
        temp_db.save_signal(
            code="000001",
            signal_type="oversold",
            strength="strong",
            description="RSI below 30",
            timestamp=datetime.now().isoformat(),
        )
        
        signals = temp_db.get_signals(code="000001")
        assert len(signals) == 1
        assert signals[0]["signal_type"] == "oversold"
        assert signals[0]["strength"] == "strong"

    def test_get_signals_filter(self, temp_db):
        """Test filtering signals."""
        # Save multiple signals
        for signal_type in ["oversold", "overbought", "golden_cross"]:
            temp_db.save_signal(
                code="000001",
                signal_type=signal_type,
                strength="medium",
                description=f"Test {signal_type}",
            )
        
        # Filter by type
        signals = temp_db.get_signals(code="000001", signal_type="oversold")
        assert len(signals) == 1
        
        # Filter by code
        temp_db.save_signal(code="000002", signal_type="oversold", strength="weak")
        all_oversold = temp_db.get_signals(signal_type="oversold")
        assert len(all_oversold) == 2


class TestCleanupOperations:
    """Test data cleanup operations."""

    def test_cleanup_old_quotes(self, temp_db):
        """Test cleaning up old quotes."""
        # Save old quote
        old_quote = StockQuote(
            code="000001",
            name="平安银行",
            market="SZSE",
            last_price=10.0,
            open_price=10.0,
            high_price=10.5,
            low_price=9.5,
            prev_close=10.0,
            change=0.0,
            change_percent=0.0,
            volume=1000000.0,
            amount=10000000.0,
            timestamp=(datetime.now() - timedelta(days=10)).isoformat(),
        )
        temp_db.save_quote(old_quote)
        
        # Save recent quote
        recent_quote = StockQuote(
            code="000001",
            name="平安银行",
            market="SZSE",
            last_price=11.0,
            open_price=11.0,
            high_price=11.5,
            low_price=10.5,
            prev_close=11.0,
            change=0.0,
            change_percent=0.0,
            volume=1000000.0,
            amount=10000000.0,
            timestamp=datetime.now().isoformat(),
        )
        temp_db.save_quote(recent_quote)
        
        results = temp_db.cleanup_old_data()
        assert results["quotes"] == 1  # Old quote deleted
        
        history = temp_db.get_quote_history("000001", days=7)
        assert len(history) == 1  # Only recent quote remains

    def test_vacuum(self, temp_db):
        """Test database vacuum operation."""
        # Vacuum should not raise any errors
        temp_db.vacuum()


class TestStatistics:
    """Test database statistics."""

    def test_get_stats(self, temp_db):
        """Test getting database statistics."""
        # Add some data
        stock = StockBasicInfo(
            code="000001", name="平安银行", market="SZSE",
            last_price=None, change_percent=None, turnover_rate=None,
            total_market_value=None, circulating_market_value=None
        )
        temp_db.upsert_stock(stock)
        
        quote = StockQuote(
            code="000001", name="平安银行", market="SZSE",
            last_price=10.0, open_price=10.0, high_price=10.5, low_price=9.5,
            prev_close=10.0, change=0.0, change_percent=0.0,
            volume=1000000.0, amount=10000000.0,
            timestamp=datetime.now().isoformat(),
        )
        temp_db.save_quote(quote)
        
        stats = temp_db.get_stats()
        assert stats["stocks_count"] == 1
        assert stats["quotes_count"] == 1
        assert "db_size_bytes" in stats
        assert "db_size_mb" in stats


class TestSchemaVersion:
    """Test schema version tracking."""

    def test_schema_version_set(self, temp_db):
        """Test that schema version is recorded."""
        with temp_db._connect() as conn:
            row = conn.execute(
                "SELECT version FROM schema_version"
            ).fetchone()
            assert row["version"] == SCHEMA_VERSION


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
