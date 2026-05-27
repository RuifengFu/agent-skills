#!/usr/bin/env python3
"""Cache warmer for stock monitoring system.

Pre-fetches and caches data for popular stocks to improve API response times.
Should be run periodically (e.g., via cron) to keep cache warm.

Usage:
    # Warm up cache for default popular stocks
    python cache_warmer.py
    
    # Warm up specific stocks
    python cache_warmer.py --codes 000001 000858 600519 300750
    
    # Warm up top N stocks by market cap
    python cache_warmer.py --top 50
    
    # Run with verbose output
    python cache_warmer.py --verbose
    
    # Warm up with specific cache TTL
    python cache_warmer.py --history-days 90 --quote-ttl 30

Environment Variables:
    CACHE_WARMER_POPULAR_CODES: Comma-separated list of popular stock codes
    CACHE_WARMER_TOP_N: Number of top stocks to warm up (default: 50)
    CACHE_WARMER_HISTORY_DAYS: Days of history to cache (default: 90)
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Optional

# Add scripts directory to path for imports
scripts_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(scripts_dir))

from async_data_fetcher import (
    get_stock_history_cached,
    get_stock_quote_cached,
    get_all_stocks_cached,
)
from db_adapter import get_stock_history, get_stock_quote


# Default popular stocks (large-cap, frequently accessed)
DEFAULT_POPULAR_STOCKS = [
    "000001",   # 平安银行
    "000002",   # 万科A
    "000858",   # 五粮液
    "002594",   # 比亚迪
    "300750",   # 宁德时代
    "300760",   # 迈瑞医疗
    "600000",   # 浦发银行
    "600009",   # 上海机场
    "600028",   # 中国石化
    "600036",   # 招商银行
    "600276",   # 恒瑞医药
    "600519",   # 贵州茅台
    "600585",   # 海螺水泥
    "600900",   # 长江电力
    "601012",   # 隆基绿能
    "601088",   # 中国神华
    "601318",   # 中国平安
    "601398",   # 工商银行
    "601888",   # 中国中免
    "603259",   # 药明康德
]


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Cache Warmer - Pre-fetch stock data for better performance"
    )
    
    parser.add_argument(
        "--codes",
        nargs="+",
        help="Specific stock codes to warm up"
    )
    parser.add_argument(
        "--top",
        type=int,
        metavar="N",
        help=f"Warm up top N stocks by market cap (default: {os.environ.get('CACHE_WARMER_TOP_N', 50)})"
    )
    parser.add_argument(
        "--history-days",
        type=int,
        default=int(os.environ.get("CACHE_WARMER_HISTORY_DAYS", 90)),
        help="Days of historical data to cache (default: 90)"
    )
    parser.add_argument(
        "--quote-ttl",
        type=int,
        default=60,
        help="Quote cache TTL in seconds (default: 60)"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of concurrent workers (default: 4)"
    )
    parser.add_argument(
        "--prefer-db",
        action="store_true",
        default=True,
        help="Prefer database over API for history data (default: True)"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force refresh even if cache is still valid"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output results as JSON"
    )
    
    return parser.parse_args()


def get_stocks_to_warmup(args: argparse.Namespace) -> list[str]:
    """Determine which stocks to warm up."""
    codes = []
    
    # Priority 1: Explicitly specified codes
    if args.codes:
        codes = args.codes
        if args.verbose:
            print(f"Using {len(codes)} explicitly specified stocks")
    
    # Priority 2: Top N by market cap
    elif args.top:
        try:
            all_stocks = get_all_stocks_cached(max_age_seconds=3600)
            # Sort by market cap if available
            sorted_stocks = sorted(
                all_stocks,
                key=lambda s: getattr(s, 'total_market_value', 0) or 0,
                reverse=True
            )
            codes = [s.code for s in sorted_stocks[:args.top]]
            if args.verbose:
                print(f"Selected top {len(codes)} stocks by market cap")
        except Exception as exc:
            print(f"Warning: Failed to get top stocks: {exc}", file=sys.stderr)
            codes = DEFAULT_POPULAR_STOCKS[:args.top]
    
    # Priority 3: Default popular stocks
    else:
        # Check environment variable
        env_codes = os.environ.get("CACHE_WARMER_POPULAR_CODES", "")
        if env_codes:
            codes = [c.strip() for c in env_codes.split(",") if c.strip()]
        else:
            codes = DEFAULT_POPULAR_STOCKS
        if args.verbose:
            print(f"Using {len(codes)} default popular stocks")
    
    return codes


def warmup_single_stock(
    code: str,
    history_days: int,
    quote_ttl: int,
    prefer_db: bool,
    force: bool,
) -> dict:
    """Warm up cache for a single stock.
    
    Returns:
        Dict with warmup results and timing info
    """
    result = {
        "code": code,
        "success": False,
        "history_cached": False,
        "quote_cached": False,
        "error": None,
        "elapsed_ms": 0,
    }
    
    start = time.time()
    
    try:
        # Warm up historical data
        if prefer_db:
            history = get_stock_history(code, days=history_days, prefer_db=True)
            if history.empty:
                history = get_stock_history_cached(
                    code, 
                    days=history_days,
                    force_refresh=force
                )
        else:
            history = get_stock_history_cached(
                code,
                days=history_days,
                force_refresh=force
            )
        
        result["history_cached"] = not history.empty
        
        # Warm up quote data
        quote = get_stock_quote_cached(
            code,
            max_age_seconds=quote_ttl,
            force_refresh=force
        )
        result["quote_cached"] = quote is not None
        
        result["success"] = result["history_cached"] and result["quote_cached"]
        
    except Exception as exc:
        result["error"] = str(exc)
    
    result["elapsed_ms"] = int((time.time() - start) * 1000)
    return result


def warmup_cache(
    codes: list[str],
    history_days: int = 90,
    quote_ttl: int = 60,
    workers: int = 4,
    prefer_db: bool = True,
    force: bool = False,
    verbose: bool = False,
) -> dict:
    """Warm up cache for specified stocks.
    
    Args:
        codes: List of stock codes to warm up
        history_days: Days of historical data to cache
        quote_ttl: Quote cache TTL in seconds
        workers: Number of concurrent workers
        prefer_db: Prefer database over API
        force: Force refresh even if cache is valid
        verbose: Verbose output
        
    Returns:
        Summary dict with statistics
    """
    start_time = time.time()
    
    results = []
    success_count = 0
    failed_count = 0
    
    if verbose:
        print(f"Starting cache warm-up for {len(codes)} stocks...")
        print(f"  History days: {history_days}")
        print(f"  Quote TTL: {quote_ttl}s")
        print(f"  Workers: {workers}")
        print(f"  Prefer DB: {prefer_db}")
        print()
    
    # Process stocks concurrently
    with ThreadPoolExecutor(max_workers=workers) as executor:
        # Submit all tasks
        future_to_code = {
            executor.submit(
                warmup_single_stock,
                code,
                history_days,
                quote_ttl,
                prefer_db,
                force,
            ): code
            for code in codes
        }
        
        # Collect results as they complete
        for future in as_completed(future_to_code):
            result = future.result()
            results.append(result)
            
            if result["success"]:
                success_count += 1
            else:
                failed_count += 1
            
            if verbose:
                status = "✓" if result["success"] else "✗"
                error_info = f" ({result['error']})" if result["error"] else ""
                print(f"  {status} {result['code']}: {result['elapsed_ms']}ms{error_info}")
    
    total_time = time.time() - start_time
    
    summary = {
        "timestamp": datetime.now().isoformat(),
        "total_stocks": len(codes),
        "successful": success_count,
        "failed": failed_count,
        "total_time_seconds": round(total_time, 2),
        "avg_time_per_stock_ms": round((total_time / len(codes)) * 1000, 2) if codes else 0,
        "results": results,
    }
    
    return summary


def main() -> int:
    """Main entry point."""
    args = parse_args()
    
    # Determine stocks to warm up
    codes = get_stocks_to_warmup(args)
    
    if not codes:
        print("Error: No stocks to warm up", file=sys.stderr)
        return 1
    
    # Run cache warm-up
    summary = warmup_cache(
        codes=codes,
        history_days=args.history_days,
        quote_ttl=args.quote_ttl,
        workers=args.workers,
        prefer_db=args.prefer_db,
        force=args.force,
        verbose=args.verbose,
    )
    
    # Output results
    if args.json:
        import json
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(f"\nCache warm-up complete!")
        print(f"  Total stocks: {summary['total_stocks']}")
        print(f"  Successful: {summary['successful']} ✓")
        print(f"  Failed: {summary['failed']} ✗")
        print(f"  Total time: {summary['total_time_seconds']}s")
        print(f"  Avg time/stock: {summary['avg_time_per_stock_ms']}ms")
    
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
