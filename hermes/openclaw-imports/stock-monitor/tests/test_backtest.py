"""Tests for the backtest module.

Run with: python -m pytest tests/test_backtest.py -v
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from backtest import (
    BacktestEngine,
    BacktestResult,
    Trade,
    SignalType,
    run_screen_backtest,
    batch_backtest,
    summarize_batch_results,
)
from analyzer import ScreenFilters


class TestTrade:
    """Tests for the Trade class."""
    
    def test_trade_creation(self):
        """Test creating a trade."""
        trade = Trade(
            entry_date=datetime(2024, 1, 1),
            entry_price=100.0,
            signal_type=SignalType.BUY,
        )
        assert trade.entry_price == 100.0
        assert trade.status == "open"
        assert trade.pnl == 0.0
    
    def test_trade_close_buy(self):
        """Test closing a buy trade."""
        trade = Trade(
            entry_date=datetime(2024, 1, 1),
            entry_price=100.0,
            signal_type=SignalType.BUY,
        )
        trade.close(datetime(2024, 1, 5), 110.0)
        
        assert trade.status == "closed"
        assert trade.pnl == 10.0
        assert trade.pnl_pct == 10.0
    
    def test_trade_close_loss(self):
        """Test closing a losing trade."""
        trade = Trade(
            entry_date=datetime(2024, 1, 1),
            entry_price=100.0,
            signal_type=SignalType.BUY,
        )
        trade.close(datetime(2024, 1, 5), 90.0)
        
        assert trade.pnl == -10.0
        assert trade.pnl_pct == -10.0


class TestBacktestResult:
    """Tests for the BacktestResult class."""
    
    def test_empty_result(self):
        """Test metrics calculation with no trades."""
        result = BacktestResult()
        result.calculate_metrics()
        
        assert result.total_trades == 0
        assert result.win_rate == 0.0
    
    def test_metrics_calculation(self):
        """Test metrics calculation with sample trades."""
        result = BacktestResult()
        
        # Add winning trades
        trade1 = Trade(
            entry_date=datetime(2024, 1, 1),
            entry_price=100.0,
            signal_type=SignalType.BUY,
        )
        trade1.close(datetime(2024, 1, 5), 110.0)
        result.trades.append(trade1)
        
        # Add losing trade
        trade2 = Trade(
            entry_date=datetime(2024, 1, 10),
            entry_price=100.0,
            signal_type=SignalType.BUY,
        )
        trade2.close(datetime(2024, 1, 15), 95.0)
        result.trades.append(trade2)
        
        result.calculate_metrics()
        
        assert result.total_trades == 2
        assert result.winning_trades == 1
        assert result.losing_trades == 1
        assert result.win_rate == 50.0
        assert result.total_pnl_pct == 5.0  # 10% - 5%
        assert result.avg_pnl_pct == 2.5
        assert result.avg_win_pct == 10.0
        assert result.avg_loss_pct == -5.0
    
    def test_to_dict(self):
        """Test converting result to dictionary."""
        result = BacktestResult(
            strategy_name="test_strategy",
            total_trades=2,
            winning_trades=1,
        )
        
        trade = Trade(
            entry_date=datetime(2024, 1, 1),
            entry_price=100.0,
        )
        trade.close(datetime(2024, 1, 5), 110.0)
        result.trades.append(trade)
        
        d = result.to_dict()
        
        assert d["strategy_name"] == "test_strategy"
        assert d["total_trades"] == 2
        assert len(d["trades"]) == 1


class TestBacktestEngine:
    """Tests for the BacktestEngine class."""
    
    @pytest.fixture
    def sample_history(self):
        """Create sample historical data for testing."""
        dates = pd.date_range(start="2024-01-01", periods=60, freq="D")
        np.random.seed(42)
        
        # Create price data with trend
        prices = 100 + np.cumsum(np.random.randn(60) * 0.5)
        
        df = pd.DataFrame({
            "date": dates,
            "open": prices * 0.99,
            "close": prices,
            "high": prices * 1.02,
            "low": prices * 0.98,
            "volume": np.random.randint(1000000, 5000000, 60),
            "amount": np.random.randint(10000000, 50000000, 60),
            "amplitude": np.random.uniform(1, 5, 60),
            "change_percent": np.random.uniform(-3, 3, 60),
            "change_amount": np.random.uniform(-5, 5, 60),
            "turnover_rate": np.random.uniform(1, 10, 60),
        })
        return df
    
    def test_engine_initialization(self):
        """Test backtest engine initialization."""
        filters = ScreenFilters(oversold=True)
        engine = BacktestEngine(
            filters=filters,
            holding_periods=10,
            stop_loss_pct=3.0,
            take_profit_pct=8.0,
        )
        
        assert engine.filters.oversold is True
        assert engine.holding_periods == 10
        assert engine.stop_loss_pct == 3.0
        assert engine.take_profit_pct == 8.0
    
    def test_run_backtest_empty_data(self):
        """Test backtest with empty data."""
        filters = ScreenFilters(oversold=True)
        engine = BacktestEngine(filters)
        
        result = engine.run_backtest("000001", pd.DataFrame())
        
        assert result.total_trades == 0
        assert len(result.trades) == 0
    
    def test_run_backtest_insufficient_data(self):
        """Test backtest with insufficient data."""
        filters = ScreenFilters(oversold=True)
        engine = BacktestEngine(filters)
        
        df = pd.DataFrame({
            "date": pd.date_range("2024-01-01", periods=10),
            "close": [100] * 10,
            "open": [99] * 10,
            "high": [102] * 10,
            "low": [98] * 10,
            "volume": [1000] * 10,
            "amount": [10000] * 10,
        })
        
        result = engine.run_backtest("000001", df)
        
        assert result.total_trades == 0


class TestRunScreenBacktest:
    """Tests for the run_screen_backtest convenience function."""
    
    @pytest.fixture
    def sample_history(self):
        """Create sample historical data."""
        dates = pd.date_range(start="2024-01-01", periods=60, freq="D")
        np.random.seed(42)
        prices = 100 + np.cumsum(np.random.randn(60) * 0.5)
        
        return pd.DataFrame({
            "date": dates,
            "open": prices * 0.99,
            "close": prices,
            "high": prices * 1.02,
            "low": prices * 0.98,
            "volume": np.random.randint(1000000, 5000000, 60),
            "amount": np.random.randint(10000000, 50000000, 60),
            "amplitude": np.random.uniform(1, 5, 60),
            "change_percent": np.random.uniform(-3, 3, 60),
            "change_amount": np.random.uniform(-5, 5, 60),
            "turnover_rate": np.random.uniform(1, 10, 60),
        })
    
    def test_run_screen_backtest(self, sample_history):
        """Test the convenience function."""
        filters = ScreenFilters(oversold=True)
        
        result = run_screen_backtest(
            "000001",
            sample_history,
            filters,
            holding_periods=5,
            stop_loss_pct=5.0,
            take_profit_pct=10.0,
            strategy_name="test_oversold",
        )
        
        assert isinstance(result, BacktestResult)
        assert result.strategy_name == "test_oversold"


class TestBatchBacktest:
    """Tests for batch backtesting."""
    
    def create_sample_df(self, seed=42):
        """Create sample data with a specific seed."""
        dates = pd.date_range(start="2024-01-01", periods=60, freq="D")
        np.random.seed(seed)
        prices = 100 + np.cumsum(np.random.randn(60) * 0.5)
        
        return pd.DataFrame({
            "date": dates,
            "open": prices * 0.99,
            "close": prices,
            "high": prices * 1.02,
            "low": prices * 0.98,
            "volume": np.random.randint(1000000, 5000000, 60),
            "amount": np.random.randint(10000000, 50000000, 60),
            "amplitude": np.random.uniform(1, 5, 60),
            "change_percent": np.random.uniform(-3, 3, 60),
            "change_amount": np.random.uniform(-5, 5, 60),
            "turnover_rate": np.random.uniform(1, 10, 60),
        })
    
    def test_batch_backtest(self):
        """Test batch backtest on multiple stocks."""
        stock_histories = {
            "000001": self.create_sample_df(42),
            "000002": self.create_sample_df(43),
            "000003": self.create_sample_df(44),
        }
        
        filters = ScreenFilters(golden_cross=True)
        results = batch_backtest(stock_histories, filters, min_trades=0)
        
        assert len(results) <= 3
        assert all(isinstance(r, BacktestResult) for r in results.values())
    
    def test_batch_backtest_min_trades_filter(self):
        """Test batch backtest with min_trades filter."""
        stock_histories = {
            "000001": self.create_sample_df(42),
            "000002": self.create_sample_df(43),
        }
        
        filters = ScreenFilters(oversold=True)
        results = batch_backtest(stock_histories, filters, min_trades=100)
        
        # Should filter out all results since no stock has 100 trades
        assert len(results) == 0


class TestSummarizeBatchResults:
    """Tests for result summarization."""
    
    def test_summarize_empty_results(self):
        """Test summarizing empty results."""
        summary = summarize_batch_results({})
        
        assert "error" in summary
    
    def test_summarize_results(self):
        """Test summarizing batch results."""
        result1 = BacktestResult(total_trades=5, winning_trades=3, total_pnl_pct=15.0)
        result2 = BacktestResult(total_trades=3, winning_trades=1, total_pnl_pct=-5.0)
        result3 = BacktestResult(total_trades=4, winning_trades=2, total_pnl_pct=10.0)
        
        results = {
            "000001": result1,
            "000002": result2,
            "000003": result3,
        }
        
        summary = summarize_batch_results(results)
        
        assert summary["total_stocks_tested"] == 3
        assert summary["profitable_stocks"] == 2
        assert summary["profitable_stocks_pct"] == 66.67
        assert summary["avg_total_pnl_pct"] == 6.67
        assert summary["best_stock"] == "000001"
        assert summary["worst_stock"] == "000002"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
