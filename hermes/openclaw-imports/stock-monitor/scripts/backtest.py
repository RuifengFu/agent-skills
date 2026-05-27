"""Backtesting engine for validating stock screening strategies.

This module provides backtesting capabilities to validate the effectiveness
of screening strategies using historical data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, Callable, List, Dict, Any
from enum import Enum
import json

import pandas as pd

from indicators import calculate_indicators
from analyzer import ScreenFilters, screen_stock


class SignalType(Enum):
    """Types of trading signals."""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


@dataclass
class Trade:
    """Represents a single trade in the backtest."""
    entry_date: datetime
    entry_price: float
    exit_date: Optional[datetime] = None
    exit_price: Optional[float] = None
    signal_type: SignalType = SignalType.BUY
    holding_periods: int = 0
    pnl: float = 0.0
    pnl_pct: float = 0.0
    status: str = "open"  # open, closed, stopped

    def close(self, date: datetime, price: float, reason: str = "exit_signal") -> None:
        """Close the trade and calculate P&L."""
        self.exit_date = date
        self.exit_price = price
        self.status = "closed"
        
        if self.signal_type == SignalType.BUY:
            self.pnl = price - self.entry_price
            self.pnl_pct = (self.pnl / self.entry_price) * 100 if self.entry_price > 0 else 0
        else:  # SELL (short)
            self.pnl = self.entry_price - price
            self.pnl_pct = (self.pnl / self.entry_price) * 100 if self.entry_price > 0 else 0


@dataclass
class BacktestResult:
    """Results from a backtest run."""
    # Basic metrics
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    win_rate: float = 0.0
    
    # P&L metrics
    total_pnl: float = 0.0
    total_pnl_pct: float = 0.0
    avg_pnl_pct: float = 0.0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    max_win_pct: float = 0.0
    max_loss_pct: float = 0.0
    
    # Risk metrics
    max_drawdown: float = 0.0
    sharpe_ratio: float = 0.0
    
    # Trade details
    trades: List[Trade] = field(default_factory=list)
    
    # Strategy info
    strategy_name: str = ""
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    
    def calculate_metrics(self) -> None:
        """Calculate derived metrics from trades."""
        if not self.trades:
            return
            
        closed_trades = [t for t in self.trades if t.status == "closed"]
        self.total_trades = len(closed_trades)
        
        if self.total_trades == 0:
            return
            
        winning = [t for t in closed_trades if t.pnl > 0]
        losing = [t for t in closed_trades if t.pnl <= 0]
        
        self.winning_trades = len(winning)
        self.losing_trades = len(losing)
        self.win_rate = self.winning_trades / self.total_trades * 100 if self.total_trades > 0 else 0
        
        self.total_pnl = sum(t.pnl for t in closed_trades)
        self.total_pnl_pct = sum(t.pnl_pct for t in closed_trades)
        self.avg_pnl_pct = self.total_pnl_pct / self.total_trades
        
        if winning:
            self.avg_win_pct = sum(t.pnl_pct for t in winning) / len(winning)
            self.max_win_pct = max(t.pnl_pct for t in winning)
            
        if losing:
            self.avg_loss_pct = sum(t.pnl_pct for t in losing) / len(losing)
            self.max_loss_pct = min(t.pnl_pct for t in losing)
            
        # Calculate max drawdown
        cumulative = 0
        peak = 0
        for trade in closed_trades:
            cumulative += trade.pnl_pct
            peak = max(peak, cumulative)
            drawdown = peak - cumulative
            self.max_drawdown = max(self.max_drawdown, drawdown)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert results to dictionary."""
        return {
            "strategy_name": self.strategy_name,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "win_rate": round(self.win_rate, 2),
            "total_pnl_pct": round(self.total_pnl_pct, 2),
            "avg_pnl_pct": round(self.avg_pnl_pct, 2),
            "avg_win_pct": round(self.avg_win_pct, 2),
            "avg_loss_pct": round(self.avg_loss_pct, 2),
            "max_win_pct": round(self.max_win_pct, 2),
            "max_loss_pct": round(self.max_loss_pct, 2),
            "max_drawdown": round(self.max_drawdown, 2),
            "trades": [
                {
                    "entry_date": t.entry_date.isoformat(),
                    "entry_price": t.entry_price,
                    "exit_date": t.exit_date.isoformat() if t.exit_date else None,
                    "exit_price": t.exit_price,
                    "pnl_pct": round(t.pnl_pct, 2),
                    "status": t.status,
                }
                for t in self.trades
            ],
        }
    
    def to_json(self, indent: int = 2) -> str:
        """Convert results to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)


class BacktestEngine:
    """Engine for running backtests on screening strategies."""
    
    def __init__(
        self,
        filters: ScreenFilters,
        holding_periods: int = 5,
        stop_loss_pct: float = 5.0,
        take_profit_pct: float = 10.0,
    ):
        """
        Initialize the backtest engine.
        
        Args:
            filters: ScreenFilters to test
            holding_periods: Maximum holding periods (days)
            stop_loss_pct: Stop loss percentage
            take_profit_pct: Take profit percentage
        """
        self.filters = filters
        self.holding_periods = holding_periods
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
    
    def run_backtest(
        self,
        stock_code: str,
        history_df: pd.DataFrame,
        strategy_name: str = "default",
    ) -> BacktestResult:
        """
        Run backtest on a single stock's historical data.
        
        Args:
            stock_code: Stock code
            history_df: Historical price data
            strategy_name: Name of the strategy being tested
            
        Returns:
            BacktestResult with performance metrics
        """
        result = BacktestResult(strategy_name=strategy_name)
        
        if history_df.empty or len(history_df) < 30:
            return result
            
        result.start_date = pd.to_datetime(history_df["date"].iloc[0])
        result.end_date = pd.to_datetime(history_df["date"].iloc[-1])
        
        # Calculate indicators
        indicator_df = calculate_indicators(history_df)
        
        current_trade: Optional[Trade] = None
        
        for i in range(20, len(indicator_df)):  # Start after enough data for indicators
            row = indicator_df.iloc[i]
            date = pd.to_datetime(row["date"])
            close = float(row["close"])
            
            # Check if we should open a position
            if current_trade is None:
                # Test screening criteria on this slice of data
                test_df = indicator_df.iloc[:i+1].copy()
                if screen_stock(test_df, self.filters):
                    # Signal triggered - open long position
                    current_trade = Trade(
                        entry_date=date,
                        entry_price=close,
                        signal_type=SignalType.BUY,
                    )
            else:
                # Manage existing position
                current_trade.holding_periods += 1
                
                # Check exit conditions
                price_change_pct = ((close - current_trade.entry_price) / 
                                   current_trade.entry_price) * 100
                
                should_exit = False
                exit_reason = ""
                
                # Stop loss
                if price_change_pct <= -self.stop_loss_pct:
                    should_exit = True
                    exit_reason = "stop_loss"
                
                # Take profit
                elif price_change_pct >= self.take_profit_pct:
                    should_exit = True
                    exit_reason = "take_profit"
                
                # Maximum holding period
                elif current_trade.holding_periods >= self.holding_periods:
                    should_exit = True
                    exit_reason = "max_holding"
                
                # Exit signal (if filters no longer match)
                else:
                    test_df = indicator_df.iloc[:i+1].copy()
                    if not screen_stock(test_df, self.filters):
                        should_exit = True
                        exit_reason = "exit_signal"
                
                if should_exit:
                    current_trade.close(date, close, exit_reason)
                    result.trades.append(current_trade)
                    current_trade = None
        
        # Close any open trade at the end
        if current_trade is not None:
            last_row = indicator_df.iloc[-1]
            current_trade.close(
                pd.to_datetime(last_row["date"]),
                float(last_row["close"]),
                "end_of_data"
            )
            result.trades.append(current_trade)
        
        result.calculate_metrics()
        return result


def run_screen_backtest(
    stock_code: str,
    history_df: pd.DataFrame,
    filters: ScreenFilters,
    holding_periods: int = 5,
    stop_loss_pct: float = 5.0,
    take_profit_pct: float = 10.0,
    strategy_name: str = "screen_backtest",
) -> BacktestResult:
    """
    Convenience function to run a backtest with given filters.
    
    Args:
        stock_code: Stock code
        history_df: Historical price data
        filters: Screening filters to test
        holding_periods: Maximum holding periods
        stop_loss_pct: Stop loss percentage
        take_profit_pct: Take profit percentage
        strategy_name: Name for the strategy
        
    Returns:
        BacktestResult with performance metrics
    """
    engine = BacktestEngine(
        filters=filters,
        holding_periods=holding_periods,
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
    )
    return engine.run_backtest(stock_code, history_df, strategy_name)


def batch_backtest(
    stock_histories: Dict[str, pd.DataFrame],
    filters: ScreenFilters,
    holding_periods: int = 5,
    stop_loss_pct: float = 5.0,
    take_profit_pct: float = 10.0,
    min_trades: int = 3,
) -> Dict[str, BacktestResult]:
    """
    Run backtest on multiple stocks and return aggregate results.
    
    Args:
        stock_histories: Dict mapping stock codes to their historical data
        filters: Screening filters to test
        holding_periods: Maximum holding periods
        stop_loss_pct: Stop loss percentage
        take_profit_pct: Take profit percentage
        min_trades: Minimum number of trades to include in results
        
    Returns:
        Dictionary of stock_code -> BacktestResult
    """
    results = {}
    
    for code, history in stock_histories.items():
        try:
            result = run_screen_backtest(
                code,
                history,
                filters,
                holding_periods,
                stop_loss_pct,
                take_profit_pct,
                strategy_name=f"batch_{code}",
            )
            
            # Only include if enough trades
            if result.total_trades >= min_trades:
                results[code] = result
        except Exception as e:
            # Skip stocks that fail backtest
            continue
    
    return results


def summarize_batch_results(results: Dict[str, BacktestResult]) -> Dict[str, Any]:
    """
    Summarize results from a batch backtest.
    
    Args:
        results: Dictionary from batch_backtest()
        
    Returns:
        Summary statistics dictionary
    """
    if not results:
        return {"error": "No valid results to summarize"}
    
    total_trades = sum(r.total_trades for r in results.values())
    winning_stocks = sum(1 for r in results.values() if r.total_pnl_pct > 0)
    
    win_rates = [r.win_rate for r in results.values() if r.total_trades > 0]
    pnls = [r.total_pnl_pct for r in results.values()]
    
    return {
        "total_stocks_tested": len(results),
        "total_trades": total_trades,
        "profitable_stocks": winning_stocks,
        "profitable_stocks_pct": round(winning_stocks / len(results) * 100, 2) if results else 0,
        "avg_win_rate": round(sum(win_rates) / len(win_rates), 2) if win_rates else 0,
        "avg_total_pnl_pct": round(sum(pnls) / len(pnls), 2) if pnls else 0,
        "best_stock": max(results.items(), key=lambda x: x[1].total_pnl_pct)[0] if results else None,
        "worst_stock": min(results.items(), key=lambda x: x[1].total_pnl_pct)[0] if results else None,
    }
