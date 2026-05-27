"""Cache preheating utilities for stock monitoring system.

This module provides:
1. Scheduled cache preheating for frequently accessed stocks
2. Indicator pre-computation for hot stocks
3. Background warming of API caches
4. Performance monitoring during preheat
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Cache directories and files
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
DATA_DIR = Path(__file__).resolve().parent.parent / ".data"
PREHEAT_STATE_FILE = DATA_DIR / "preheat_state.json"


class PreheatState:
    """Tracks the state of cache preheating operations."""
    
    def __init__(self) -> None:
        self.last_preheat: Optional[str] = None
        self.stocks_warmed: int = 0
        self.duration_seconds: float = 0.0
        self.errors: list[str] = []
        
    def to_dict(self) -> dict:
        return {
            "last_preheat": self.last_preheat,
            "stocks_warmed": self.stocks_warmed,
            "duration_seconds": self.duration_seconds,
            "errors": self.errors[-10:],  # Keep last 10 errors
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "PreheatState":
        state = cls()
        state.last_preheat = data.get("last_preheat")
        state.stocks_warmed = data.get("stocks_warmed", 0)
        state.duration_seconds = data.get("duration_seconds", 0.0)
        state.errors = data.get("errors", [])
        return state
    
    def save(self) -> None:
        """Save state to file."""
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(PREHEAT_STATE_FILE, "w") as f:
            json.dump(self.to_dict(), f, indent=2)
    
    @classmethod
    def load(cls) -> "PreheatState":
        """Load state from file."""
        if PREHEAT_STATE_FILE.exists():
            try:
                with open(PREHEAT_STATE_FILE) as f:
                    return cls.from_dict(json.load(f))
            except Exception as e:
                logger.warning(f"Failed to load preheat state: {e}")
        return cls()


def get_hot_stocks(limit: int = 100) -> list[str]:
    """Get list of hot stocks based on trading volume and market cap.
    
    Returns top stocks that are most likely to be analyzed.
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    
    from data_fetcher import get_all_stocks
    
    try:
        stocks = get_all_stocks(max_age_seconds=3600)
        
        # Sort by market cap (if available) and volume
        def sort_key(stock):
            # Prioritize stocks with higher market cap and volume
            market_cap = stock.total_market_value or 0
            turnover = stock.turnover_rate or 0
            return (market_cap * turnover, market_cap)
        
        stocks.sort(key=sort_key, reverse=True)
        return [s.code for s in stocks[:limit]]
    except Exception as e:
        logger.error(f"Failed to get hot stocks: {e}")
        return []


def preheat_stock_history(
    code: str,
    days: int = 90,
    prefer_db: bool = True
) -> bool:
    """Preheat history cache for a single stock.
    
    Args:
        code: Stock code
        days: Number of days of history
        prefer_db: Whether to prefer database over API
        
    Returns:
        True if successful
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    
    from data_fetcher import get_stock_history
    from db_adapter import get_stock_history as get_db_history
    
    try:
        if prefer_db:
            # Try database first
            history = get_db_history(code, days=days, prefer_db=True)
            if not history.empty and len(history) >= days * 0.8:
                return True
        
        # Fall back to API
        history = get_stock_history(code, days=days, max_age_seconds=1800)
        return not history.empty
    except Exception as e:
        logger.warning(f"Failed to preheat history for {code}: {e}")
        return False


def preheat_stock_indicators(code: str) -> bool:
    """Precompute and cache indicators for a stock.
    
    Args:
        code: Stock code
        
    Returns:
        True if successful
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    
    from indicator_cache import calculate_indicators_for_stock, save_indicators
    from data_fetcher import get_stock_history
    
    try:
        # Get history
        history = get_stock_history(code, days=90, max_age_seconds=1800)
        if history.empty or len(history) < 30:
            return False
        
        # Calculate and save indicators
        indicators = calculate_indicators_for_stock(code, history)
        if indicators:
            save_indicators(indicators)
            return True
        return False
    except Exception as e:
        logger.warning(f"Failed to preheat indicators for {code}: {e}")
        return False


def preheat_stock_quote(code: str) -> bool:
    """Preheat quote cache for a stock.
    
    Args:
        code: Stock code
        
    Returns:
        True if successful
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    
    from data_fetcher import get_stock_quote
    
    try:
        quote = get_stock_quote(code, max_age_seconds=300)
        return quote is not None
    except Exception as e:
        logger.warning(f"Failed to preheat quote for {code}: {e}")
        return False


def preheat_stocks(
    codes: list[str],
    include_history: bool = True,
    include_indicators: bool = True,
    include_quotes: bool = True,
    max_workers: int = 4,
) -> dict:
    """Preheat cache for multiple stocks.
    
    Args:
        codes: List of stock codes
        include_history: Whether to preheat history
        include_indicators: Whether to precompute indicators
        include_quotes: Whether to preheat quotes
        max_workers: Number of parallel workers
        
    Returns:
        Dict with preheat statistics
    """
    start_time = time.time()
    state = PreheatState.load()
    state.errors = []
    
    results = {
        "history": {"success": 0, "failed": 0},
        "indicators": {"success": 0, "failed": 0},
        "quotes": {"success": 0, "failed": 0},
    }
    
    def preheat_one(code: str) -> None:
        """Preheat a single stock."""
        if include_history:
            if preheat_stock_history(code):
                results["history"]["success"] += 1
            else:
                results["history"]["failed"] += 1
        
        if include_indicators:
            if preheat_stock_indicators(code):
                results["indicators"]["success"] += 1
            else:
                results["indicators"]["failed"] += 1
        
        if include_quotes:
            if preheat_stock_quote(code):
                results["quotes"]["success"] += 1
            else:
                results["quotes"]["failed"] += 1
    
    # Preheat in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        list(executor.map(preheat_one, codes))
    
    elapsed = time.time() - start_time
    
    # Update state
    state.last_preheat = datetime.now().isoformat()
    state.stocks_warmed = len(codes)
    state.duration_seconds = elapsed
    state.save()
    
    stats = {
        "total_stocks": len(codes),
        "elapsed_seconds": round(elapsed, 2),
        "stocks_per_second": round(len(codes) / elapsed, 2) if elapsed > 0 else 0,
        "results": results,
        "timestamp": state.last_preheat,
    }
    
    logger.info(f"Preheat complete: {stats}")
    return stats


def preheat_hot_stocks(
    limit: int = 100,
    include_history: bool = True,
    include_indicators: bool = True,
    include_quotes: bool = True,
) -> dict:
    """Preheat cache for hot stocks.
    
    Args:
        limit: Number of hot stocks to preheat
        include_history: Whether to preheat history
        include_indicators: Whether to precompute indicators
        include_quotes: Whether to preheat quotes
        
    Returns:
        Dict with preheat statistics
    """
    codes = get_hot_stocks(limit)
    logger.info(f"Preheating {len(codes)} hot stocks...")
    return preheat_stocks(
        codes,
        include_history=include_history,
        include_indicators=include_indicators,
        include_quotes=include_quotes,
    )


def preheat_all_stocks(
    batch_size: int = 100,
    max_stocks: int = 1000,
) -> dict:
    """Preheat cache for all stocks in batches.
    
    Args:
        batch_size: Number of stocks per batch
        max_stocks: Maximum total stocks to preheat
        
    Returns:
        Dict with preheat statistics
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    
    from data_fetcher import get_all_stocks
    
    start_time = time.time()
    
    try:
        stocks = get_all_stocks(max_age_seconds=3600)
        codes = [s.code for s in stocks[:max_stocks]]
    except Exception as e:
        logger.error(f"Failed to get stock list: {e}")
        return {"error": str(e)}
    
    logger.info(f"Preheating all {len(codes)} stocks in batches of {batch_size}...")
    
    total_stats = {
        "total_stocks": 0,
        "history_success": 0,
        "indicators_success": 0,
        "quotes_success": 0,
        "batches": [],
    }
    
    # Process in batches
    for i in range(0, len(codes), batch_size):
        batch = codes[i:i + batch_size]
        logger.info(f"Processing batch {i // batch_size + 1}: {len(batch)} stocks")
        
        stats = preheat_stocks(
            batch,
            include_history=True,
            include_indicators=True,
            include_quotes=True,
            max_workers=4,
        )
        
        total_stats["batches"].append({
            "batch_number": i // batch_size + 1,
            "stocks": len(batch),
            "stats": stats,
        })
        total_stats["total_stocks"] += stats["total_stocks"]
        total_stats["history_success"] += stats["results"]["history"]["success"]
        total_stats["indicators_success"] += stats["results"]["indicators"]["success"]
        total_stats["quotes_success"] += stats["results"]["quotes"]["success"]
    
    elapsed = time.time() - start_time
    total_stats["total_elapsed_seconds"] = round(elapsed, 2)
    total_stats["average_time_per_stock"] = round(elapsed / len(codes), 3) if codes else 0
    
    # Update state
    state = PreheatState.load()
    state.last_preheat = datetime.now().isoformat()
    state.stocks_warmed = total_stats["total_stocks"]
    state.duration_seconds = elapsed
    state.save()
    
    logger.info(f"All-stocks preheat complete: {total_stats['total_stocks']} stocks in {elapsed:.1f}s")
    return total_stats


def get_preheat_status() -> dict:
    """Get current preheat status.
    
    Returns:
        Dict with preheat status information
    """
    state = PreheatState.load()
    
    last_preheat = None
    if state.last_preheat:
        try:
            last_dt = datetime.fromisoformat(state.last_preheat)
            minutes_ago = (datetime.now() - last_dt).total_seconds() / 60
            last_preheat = {
                "timestamp": state.last_preheat,
                "minutes_ago": round(minutes_ago, 1),
            }
        except:
            last_preheat = {"timestamp": state.last_preheat}
    
    return {
        "last_preheat": last_preheat,
        "stocks_warmed_last_run": state.stocks_warmed,
        "duration_last_run": round(state.duration_seconds, 2),
        "recent_errors": state.errors,
    }


async def scheduled_preheat_task(
    interval_minutes: int = 30,
    hot_stock_limit: int = 100,
) -> None:
    """Background task for scheduled cache preheating.
    
    Args:
        interval_minutes: How often to run preheat
        hot_stock_limit: Number of hot stocks to preheat
    """
    while True:
        try:
            logger.info(f"Running scheduled preheat for {hot_stock_limit} hot stocks...")
            stats = preheat_hot_stocks(limit=hot_stock_limit)
            logger.info(f"Scheduled preheat complete: {stats['total_stocks']} stocks")
        except Exception as e:
            logger.error(f"Scheduled preheat failed: {e}")
        
        await asyncio.sleep(interval_minutes * 60)


def run_preheat_from_cli() -> None:
    """CLI entry point for cache preheating."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Cache preheating for stock monitor")
    parser.add_argument(
        "--hot",
        type=int,
        metavar="N",
        help="Preheat top N hot stocks",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Preheat all stocks",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Show preheat status",
    )
    parser.add_argument(
        "--codes",
        nargs="+",
        help="Specific stock codes to preheat",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of parallel workers (default: 4)",
    )
    parser.add_argument(
        "--no-history",
        action="store_true",
        help="Skip history preheating",
    )
    parser.add_argument(
        "--no-indicators",
        action="store_true",
        help="Skip indicator precomputation",
    )
    parser.add_argument(
        "--no-quotes",
        action="store_true",
        help="Skip quote preheating",
    )
    
    args = parser.parse_args()
    
    if args.status:
        status = get_preheat_status()
        print(json.dumps(status, indent=2, ensure_ascii=False))
        return
    
    include_history = not args.no_history
    include_indicators = not args.no_indicators
    include_quotes = not args.no_quotes
    
    if args.codes:
        print(f"Preheating {len(args.codes)} specified stocks...")
        stats = preheat_stocks(
            args.codes,
            include_history=include_history,
            include_indicators=include_indicators,
            include_quotes=include_quotes,
            max_workers=args.workers,
        )
        print(json.dumps(stats, indent=2, ensure_ascii=False))
    elif args.all:
        print("Preheating all stocks...")
        stats = preheat_all_stocks()
        print(json.dumps(stats, indent=2, ensure_ascii=False))
    elif args.hot:
        print(f"Preheating top {args.hot} hot stocks...")
        stats = preheat_hot_stocks(
            limit=args.hot,
            include_history=include_history,
            include_indicators=include_indicators,
            include_quotes=include_quotes,
        )
        print(json.dumps(stats, indent=2, ensure_ascii=False))
    else:
        # Default: preheat hot stocks
        print("Preheating top 100 hot stocks...")
        stats = preheat_hot_stocks(
            limit=100,
            include_history=include_history,
            include_indicators=include_indicators,
            include_quotes=include_quotes,
        )
        print(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    run_preheat_from_cli()
