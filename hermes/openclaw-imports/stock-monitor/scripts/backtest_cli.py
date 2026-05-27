#!/usr/bin/env python3
"""Backtesting CLI for stock screening strategies.

This script provides command-line interface for backtesting screening strategies
using historical data.

Usage:
    # Backtest a single stock with oversold filter
    python backtest_cli.py --code 000001 --oversold --days 60
    
    # Backtest multiple stocks with golden cross filter
    python backtest_cli.py --code 000001,000002,600519 --golden-cross --holding-periods 10
    
    # Batch backtest top 100 stocks
    python backtest_cli.py --top 100 --oversold --stop-loss 3 --take-profit 8
    
    # Compare multiple strategies
    python backtest_cli.py --compare-strategies --top 50
    
    # Export results to JSON
    python backtest_cli.py --top 100 --oversold --output results.json

Environment Variables:
    HTTP_PROXY: HTTP proxy for data fetching
    HTTPS_PROXY: HTTPS proxy for data fetching
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Any

from analyzer import ScreenFilters
from backtest import (
    BacktestEngine,
    BacktestResult,
    batch_backtest,
    summarize_batch_results,
)
from data_fetcher import get_all_stocks, get_stock_history


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Backtest CLI - Validate screening strategies with historical data"
    )
    
    # Stock selection
    parser.add_argument(
        "--code",
        type=str,
        help="Comma-separated stock codes to backtest (e.g., 000001,000002)",
    )
    parser.add_argument(
        "--top",
        type=int,
        help="Backtest top N stocks by market cap",
    )
    parser.add_argument(
        "--random",
        type=int,
        help="Randomly select N stocks for backtest",
    )
    
    # Filter options
    parser.add_argument(
        "--oversold", action="store_true", help="Use oversold filter (RSI < 30)"
    )
    parser.add_argument(
        "--overbought", action="store_true", help="Use overbought filter (RSI > 70)"
    )
    parser.add_argument(
        "--golden-cross", action="store_true", help="Use golden cross filter"
    )
    parser.add_argument(
        "--death-cross", action="store_true", help="Use death cross filter"
    )
    parser.add_argument(
        "--breakout", action="store_true", help="Use breakout filter"
    )
    parser.add_argument(
        "--breakdown", action="store_true", help="Use breakdown filter"
    )
    parser.add_argument(
        "--volume-spike",
        type=float,
        metavar="RATIO",
        help="Volume spike threshold (default: 1.5)",
    )
    
    # Backtest parameters
    parser.add_argument(
        "--days",
        type=int,
        default=120,
        help="Historical data days to use (default: 120)",
    )
    parser.add_argument(
        "--holding-periods",
        type=int,
        default=5,
        help="Maximum holding periods (default: 5)",
    )
    parser.add_argument(
        "--stop-loss",
        type=float,
        default=5.0,
        help="Stop loss percentage (default: 5.0)",
    )
    parser.add_argument(
        "--take-profit",
        type=float,
        default=10.0,
        help="Take profit percentage (default: 10.0)",
    )
    parser.add_argument(
        "--min-trades",
        type=int,
        default=3,
        help="Minimum trades to include in results (default: 3)",
    )
    
    # Strategy comparison
    parser.add_argument(
        "--compare-strategies",
        action="store_true",
        help="Compare multiple predefined strategies",
    )
    
    # Output options
    parser.add_argument(
        "--output",
        type=str,
        help="Output file path (JSON format)",
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Verbose output"
    )
    parser.add_argument(
        "--format",
        choices=["table", "json"],
        default="table",
        help="Output format (default: table)",
    )
    
    return parser.parse_args()


def build_filters(args: argparse.Namespace) -> ScreenFilters:
    """Build ScreenFilters from command line arguments."""
    return ScreenFilters(
        golden_cross=args.golden_cross,
        death_cross=args.death_cross,
        oversold=args.oversold,
        overbought=args.overbought,
        volume_spike=args.volume_spike is not None,
        breakout=args.breakout,
        breakdown=args.breakdown,
        volume_ratio_threshold=args.volume_spike or 1.5,
    )


def get_stock_list(args: argparse.Namespace) -> list[str]:
    """Get list of stock codes to backtest."""
    if args.code:
        return [c.strip() for c in args.code.split(",")]
    
    all_stocks = get_all_stocks()
    
    if args.top:
        # Sort by market cap (approximated by total market value)
        return [s.code for s in all_stocks[:args.top]]
    
    if args.random:
        import random
        selected = random.sample(all_stocks, min(args.random, len(all_stocks)))
        return [s.code for s in selected]
    
    # Default: top 50 stocks
    return [s.code for s in all_stocks[:50]]


def print_result_table(result: BacktestResult, stock_code: str) -> None:
    """Print backtest result in table format."""
    print(f"\n{'='*60}")
    print(f"Stock: {stock_code} | Strategy: {result.strategy_name}")
    print(f"{'='*60}")
    
    if result.total_trades == 0:
        print("No trades generated during backtest period.")
        return
    
    print(f"Period: {result.start_date.date()} ~ {result.end_date.date()}")
    print(f"Total Trades: {result.total_trades}")
    print(f"Winning Trades: {result.winning_trades} ({result.win_rate:.1f}%)")
    print(f"Losing Trades: {result.losing_trades}")
    print(f"-" * 60)
    print(f"Total P&L: {result.total_pnl_pct:+.2f}%")
    print(f"Average P&L: {result.avg_pnl_pct:+.2f}%")
    print(f"Average Win: {result.avg_win_pct:+.2f}%")
    print(f"Average Loss: {result.avg_loss_pct:+.2f}%")
    print(f"Max Win: {result.max_win_pct:+.2f}%")
    print(f"Max Loss: {result.max_loss_pct:+.2f}%")
    print(f"Max Drawdown: {result.max_drawdown:.2f}%")
    print(f"-" * 60)
    
    if result.trades:
        print("Recent Trades:")
        for trade in result.trades[-5:]:  # Show last 5 trades
            status = "✓" if trade.pnl > 0 else "✗"
            print(f"  {status} {trade.entry_date.date()}: "
                  f"{trade.entry_price:.2f} -> {trade.exit_date.date()}: "
                  f"{trade.exit_price:.2f} ({trade.pnl_pct:+.2f}%)")


def print_summary_table(summary: dict[str, Any]) -> None:
    """Print batch summary in table format."""
    print(f"\n{'='*60}")
    print("Batch Backtest Summary")
    print(f"{'='*60}")
    
    if "error" in summary:
        print(f"Error: {summary['error']}")
        return
    
    print(f"Total Stocks Tested: {summary['total_stocks_tested']}")
    print(f"Total Trades: {summary['total_trades']}")
    print(f"Profitable Stocks: {summary['profitable_stocks']} ({summary['profitable_stocks_pct']}%)")
    print(f"Average Win Rate: {summary['avg_win_rate']:.1f}%")
    print(f"Average Total P&L: {summary['avg_total_pnl_pct']:+.2f}%")
    print(f"Best Stock: {summary['best_stock']}")
    print(f"Worst Stock: {summary['worst_stock']}")


def run_single_backtest(args: argparse.Namespace) -> dict[str, BacktestResult]:
    """Run backtest with single strategy."""
    filters = build_filters(args)
    stock_codes = get_stock_list(args)
    
    if args.verbose:
        print(f"Fetching historical data for {len(stock_codes)} stocks...")
    
    # Fetch historical data
    stock_histories: dict[str, Any] = {}
    for code in stock_codes:
        try:
            df = get_stock_history(code, days=args.days)
            if not df.empty and len(df) >= 30:
                stock_histories[code] = df
        except Exception as e:
            if args.verbose:
                print(f"  ✗ Failed to fetch {code}: {e}")
            continue
    
    if args.verbose:
        print(f"Successfully fetched data for {len(stock_histories)} stocks")
        print(f"Running backtest with {args.holding_periods}d holding, "
              f"{args.stop_loss}% stop-loss, {args.take_profit}% take-profit...")
    
    # Run batch backtest
    results = batch_backtest(
        stock_histories,
        filters,
        holding_periods=args.holding_periods,
        stop_loss_pct=args.stop_loss,
        take_profit_pct=args.take_profit,
        min_trades=args.min_trades,
    )
    
    return results


def run_strategy_comparison(args: argparse.Namespace) -> dict[str, dict[str, BacktestResult]]:
    """Compare multiple predefined strategies."""
    stock_codes = get_stock_list(args)
    
    # Predefined strategies
    strategies = {
        "oversold": ScreenFilters(oversold=True),
        "overbought": ScreenFilters(overbought=True),
        "golden_cross": ScreenFilters(golden_cross=True),
        "death_cross": ScreenFilters(death_cross=True),
        "breakout": ScreenFilters(breakout=True),
        "volume_spike": ScreenFilters(volume_spike=True, volume_ratio_threshold=2.0),
    }
    
    if args.verbose:
        print(f"Fetching historical data for {len(stock_codes)} stocks...")
    
    # Fetch historical data
    stock_histories: dict[str, Any] = {}
    for code in stock_codes:
        try:
            df = get_stock_history(code, days=args.days)
            if not df.empty and len(df) >= 30:
                stock_histories[code] = df
        except Exception as e:
            continue
    
    if args.verbose:
        print(f"Successfully fetched data for {len(stock_histories)} stocks")
    
    # Run backtest for each strategy
    all_results: dict[str, dict[str, BacktestResult]] = {}
    
    for name, filters in strategies.items():
        if args.verbose:
            print(f"\nTesting strategy: {name}...")
        
        results = batch_backtest(
            stock_histories,
            filters,
            holding_periods=args.holding_periods,
            stop_loss_pct=args.stop_loss,
            take_profit_pct=args.take_profit,
            min_trades=args.min_trades,
        )
        all_results[name] = results
    
    return all_results


def main() -> int:
    """Main entry point."""
    args = parse_args()
    
    # Validate arguments
    if not args.compare_strategies:
        has_filter = any([
            args.oversold, args.overbought,
            args.golden_cross, args.death_cross,
            args.breakout, args.breakdown,
            args.volume_spike is not None,
        ])
        if not has_filter:
            print("Error: At least one filter must be specified (or use --compare-strategies)",
                  file=sys.stderr)
            return 1
    
    try:
        if args.compare_strategies:
            # Strategy comparison mode
            results = run_strategy_comparison(args)
            
            print(f"\n{'='*80}")
            print("Strategy Comparison Results")
            print(f"{'='*80}")
            
            for name, strategy_results in results.items():
                summary = summarize_batch_results(strategy_results)
                print(f"\n{name.upper()}:")
                if "error" not in summary:
                    print(f"  Stocks: {summary['total_stocks_tested']} | "
                          f"Trades: {summary['total_trades']} | "
                          f"Win Rate: {summary['avg_win_rate']:.1f}% | "
                          f"Avg P&L: {summary['avg_total_pnl_pct']:+.2f}%")
                else:
                    print(f"  No valid results")
            
            # Save to file if requested
            if args.output:
                output_data = {
                    name: {code: r.to_dict() for code, r in strategy_results.items()}
                    for name, strategy_results in results.items()
                }
                with open(args.output, "w", encoding="utf-8") as f:
                    json.dump(output_data, f, ensure_ascii=False, indent=2)
                print(f"\nResults saved to: {args.output}")
        
        else:
            # Single strategy mode
            results = run_single_backtest(args)
            
            # Print results
            if args.format == "table":
                for code, result in results.items():
                    print_result_table(result, code)
                
                # Print summary
                summary = summarize_batch_results(results)
                print_summary_table(summary)
            
            else:  # json format
                output_data = {
                    code: result.to_dict()
                    for code, result in results.items()
                }
                print(json.dumps(output_data, ensure_ascii=False, indent=2))
            
            # Save to file if requested
            if args.output:
                output_data = {
                    code: result.to_dict()
                    for code, result in results.items()
                }
                with open(args.output, "w", encoding="utf-8") as f:
                    json.dump(output_data, f, ensure_ascii=False, indent=2)
                print(f"\nResults saved to: {args.output}")
    
    except KeyboardInterrupt:
        print("\nBacktest interrupted by user", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
