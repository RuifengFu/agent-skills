: """Cache warmup utility for stock monitor."""

from __future__ import annotations

import os
import sys
from pathlib import Path

scripts_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(scripts_dir))

from db_adapter import get_stock_history, get_stock_quote, get_all_stocks
from async_data_fetcher import get_stock_history_cached, get_stock_quote_cached

POPULAR_STOCKS = [
    "000001",  # 平安银行
    "000002",  # 万科A
    "000858",  # 五粮液
    "002594",  # 比亚迪
    "300750",  # 宁德时代
    "600519",  # 贵州茅台
    "600036",  # 招商银行
    "601318",  # 中国平安
    "601012",  # 隆基绿能
    "600276",  # 恒瑞医药
]


def warmup_history_cache(days: int = 90) -> dict:
    """Warmup historical data cache for popular stocks."""
    results = {"success": [], "failed": []}
    
    print(f"Warming up history cache for {len(POPULAR_STOCKS)} stocks...")
    
    for code in POPULAR_STOCKS:
        try:
            # Try DB first, then API
            history = get_stock_history(code, days=days, prefer_db=True)
            if history.empty:
                history = get_stock_history_cached(code, days=days)
            
            if not history.empty:
                results["success"].append(code)
                print(f"  ✓ {code}: {len(history)} days loaded")
            else:
                results["failed"].append(code)
                print(f"  ✗ {code}: no data")
        except Exception as e:
            results["failed"].append(code)
            print(f"  ✗ {code}: {e}")
    
    return results


def warmup_quote_cache() -> dict:
    """Warmup quote cache for popular stocks."""
    results = {"success": [], "failed": []}
    
    print(f"Warming up quote cache for {len(POPULAR_STOCKS)} stocks...")
    
    for code in POPULAR_STOCKS:
        try:
            quote = get_stock_quote_cached(code, max_age_seconds=60)
            if quote:
                results["success"].append(code)
                print(f"  ✓ {code}: {quote.name} @ {quote.last_price}")
            else:
                results["failed"].append(code)
                print(f"  ✗ {code}: no quote")
        except Exception as e:
            results["failed"].append(code)
            print(f"  ✗ {code}: {e}")
    
    return results


def warmup_all_stocks_list() -> bool:
    """Warmup all stocks list cache."""
    try:
        print("Warming up all stocks list...")
        stocks = get_all_stocks()
        print(f"  ✓ Loaded {len(stocks)} stocks")
        return True
    except Exception as e:
        print(f"  ✗ Failed: {e}")
        return False


def run_full_warmup() -> dict:
    """Run full cache warmup."""
    print("=" * 50)
    print("Stock Monitor - Cache Warmup")
    print("=" * 50)
    
    results = {
        "stocks_list": warmup_all_stocks_list(),
        "history": warmup_history_cache(days=90),
        "quotes": warmup_quote_cache(),
    }
    
    print("=" * 50)
    print("Summary:")
    print(f"  History: {len(results['history']['success'])} success, {len(results['history']['failed'])} failed")
    print(f"  Quotes: {len(results['quotes']['success'])} success, {len(results['quotes']['failed'])} failed")
    print("=" * 50)
    
    return results


if __name__ == "__main__":
    run_full_warmup()
