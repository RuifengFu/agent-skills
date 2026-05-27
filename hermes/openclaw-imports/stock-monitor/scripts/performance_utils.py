"""Performance optimization utilities for stock monitoring system.

This module provides:
- Timeout control for analysis operations
- Cache warming strategies
- Performance monitoring
- Optimized data fetching with fallbacks
"""

from __future__ import annotations

import functools
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from typing import Any, Callable, Optional, TypeVar

import pandas as pd

T = TypeVar("T")

# Global thread pool for async operations
_analysis_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="stock_analysis_")


class TimeoutError(Exception):
    """Raised when an operation times out."""
    pass


def with_timeout(seconds: float) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator to add timeout to a function using thread pool.
    
    Args:
        seconds: Timeout in seconds
        
    Example:
        @with_timeout(10)
        def slow_operation():
            # This will raise TimeoutError if it takes > 10 seconds
            pass
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            future = _analysis_executor.submit(func, *args, **kwargs)
            try:
                return future.result(timeout=seconds)
            except FutureTimeoutError:
                raise TimeoutError(f"Operation timed out after {seconds} seconds")
        return wrapper
    return decorator


def analyze_stock_with_timeout(
    code: str,
    history: pd.DataFrame,
    name: Optional[str] = None,
    timeout_seconds: float = 10.0,
) -> Any:
    """Analyze a stock with timeout protection.
    
    Args:
        code: Stock code
        history: Historical data DataFrame
        name: Stock name
        timeout_seconds: Maximum time allowed for analysis
        
    Returns:
        Analysis result
        
    Raises:
        TimeoutError: If analysis takes longer than timeout_seconds
    """
    from analyzer import AnalysisResult, analyze_stock
    
    future = _analysis_executor.submit(analyze_stock, code, history, name)
    try:
        return future.result(timeout=timeout_seconds)
    except FutureTimeoutError:
        raise TimeoutError(f"Analysis for {code} timed out after {timeout_seconds} seconds")


def get_stock_history_optimized(
    code: str,
    days: int = 90,
    prefer_db: bool = True,
    max_age_seconds: int = 1800,
) -> pd.DataFrame:
    """Optimized stock history fetching with multiple fallback strategies.
    
    Strategy:
    1. Try database first (if prefer_db=True and data is fresh)
    2. Try memory cache
    3. Fetch from API as last resort
    4. Return partial data if available
    
    Args:
        code: Stock code
        days: Number of days of history
        prefer_db: Whether to prefer database over API
        max_age_seconds: Maximum cache age for API fallback
        
    Returns:
        DataFrame with historical data (may be empty if all sources fail)
    """
    from async_data_fetcher import get_stock_history_cached
    from db_adapter import get_stock_history
    
    normalized_code = code.strip().zfill(6)
    
    # Strategy 1: Database (fastest, if prefer_db is True)
    if prefer_db:
        try:
            df = get_stock_history(normalized_code, days=days, prefer_db=True)
            if not df.empty and len(df) >= days * 0.5:  # Accept partial data (50%)
                return df
        except Exception:
            pass
    
    # Strategy 2: Memory cache
    try:
        df = get_stock_history_cached(normalized_code, days=days, max_age_seconds=max_age_seconds)
        if not df.empty and len(df) >= days * 0.5:
            return df
    except Exception:
        pass
    
    # Strategy 3: Try database again even if prefer_db is False (as fallback)
    try:
        df = get_stock_history(normalized_code, days=days, prefer_db=True)
        if not df.empty:
            return df
    except Exception:
        pass
    
    # Strategy 4: Return whatever we can get
    return get_stock_history_cached(normalized_code, days=days, max_age_seconds=max_age_seconds)


# Popular stocks for cache warming
POPULAR_STOCKS = [
    "000001",  # 平安银行
    "000002",  # 万科A
    "000858",  # 五粮液
    "002594",  # 比亚迪
    "300750",  # 宁德时代
    "600000",  # 浦发银行
    "600519",  # 贵州茅台
    "600036",  # 招商银行
    "601318",  # 中国平安
    "601888",  # 中国中免
]


def warmup_cache_for_stocks(
    codes: Optional[list[str]] = None,
    days: int = 90,
    max_workers: int = 3,
) -> dict[str, Any]:
    """Warm up cache for specified stocks.
    
    This pre-fetches data for popular stocks to improve response times.
    
    Args:
        codes: List of stock codes to warm up (defaults to POPULAR_STOCKS)
        days: Number of days of history to fetch
        max_workers: Number of concurrent workers
        
    Returns:
        Dictionary with results for each stock
    """
    if codes is None:
        codes = POPULAR_STOCKS
    
    results = {}
    
    def fetch_one(code: str) -> dict[str, Any]:
        start = time.time()
        try:
            # Fetch history
            history = get_stock_history_optimized(code, days=days, prefer_db=True)
            elapsed = time.time() - start
            
            if history.empty:
                return {"status": "empty", "elapsed_ms": int(elapsed * 1000)}
            
            return {
                "status": "ok",
                "rows": len(history),
                "elapsed_ms": int(elapsed * 1000),
            }
        except Exception as exc:
            elapsed = time.time() - start
            return {"status": "error", "error": str(exc), "elapsed_ms": int(elapsed * 1000)}
    
    # Use thread pool for concurrent fetching
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(fetch_one, code): code for code in codes}
        for future in futures:
            code = futures[future]
            try:
                results[code] = future.result(timeout=30)
            except FutureTimeoutError:
                results[code] = {"status": "timeout"}
            except Exception as exc:
                results[code] = {"status": "error", "error": str(exc)}
    
    return results


def warmup_cache_in_background(
    codes: Optional[list[str]] = None,
    days: int = 90,
) -> threading.Thread:
    """Start cache warming in a background thread.
    
    Args:
        codes: List of stock codes to warm up
        days: Number of days of history
        
    Returns:
        The background thread (already started)
    """
    def _warmup():
        results = warmup_cache_for_stocks(codes, days)
        # Log summary
        ok_count = sum(1 for r in results.values() if r.get("status") == "ok")
        print(f"[Cache Warmup] Completed: {ok_count}/{len(results)} stocks warmed up")
    
    thread = threading.Thread(target=_warmup, name="cache_warmup", daemon=True)
    thread.start()
    return thread


class PerformanceMonitor:
    """Monitor API performance and track statistics."""
    
    def __init__(self):
        self.stats: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
    
    def record(self, endpoint: str, elapsed_ms: float, success: bool = True) -> None:
        """Record a performance measurement.
        
        Args:
            endpoint: API endpoint name
            elapsed_ms: Response time in milliseconds
            success: Whether the request succeeded
        """
        with self._lock:
            if endpoint not in self.stats:
                self.stats[endpoint] = {
                    "count": 0,
                    "success": 0,
                    "failure": 0,
                    "total_ms": 0,
                    "min_ms": float("inf"),
                    "max_ms": 0,
                }
            
            stat = self.stats[endpoint]
            stat["count"] += 1
            stat["total_ms"] += elapsed_ms
            if success:
                stat["success"] += 1
            else:
                stat["failure"] += 1
            stat["min_ms"] = min(stat["min_ms"], elapsed_ms)
            stat["max_ms"] = max(stat["max_ms"], elapsed_ms)
    
    def get_stats(self) -> dict[str, dict[str, Any]]:
        """Get current statistics with averages calculated."""
        with self._lock:
            result = {}
            for endpoint, stat in self.stats.items():
                avg_ms = stat["total_ms"] / stat["count"] if stat["count"] > 0 else 0
                result[endpoint] = {
                    **stat,
                    "avg_ms": round(avg_ms, 2),
                }
            return result
    
    def reset(self) -> None:
        """Reset all statistics."""
        with self._lock:
            self.stats.clear()


# Global performance monitor instance
perf_monitor = PerformanceMonitor()


def timed_endpoint(endpoint_name: str):
    """Decorator to automatically time and record API endpoint performance.
    
    Example:
        @timed_endpoint("analyze")
        def api_analyze(code: str):
            # This will be automatically timed
            pass
    """
    def decorator(func: Callable[..., tuple[Any, int]]) -> Callable[..., tuple[Any, int]]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> tuple[Any, int]:
            start = time.time()
            success = True
            try:
                response, status_code = func(*args, **kwargs)
                success = status_code < 400
                return response, status_code
            except Exception:
                success = False
                raise
            finally:
                elapsed_ms = (time.time() - start) * 1000
                perf_monitor.record(endpoint_name, elapsed_ms, success)
        return wrapper
    return decorator


# Convenience function for backward compatibility
def optimize_analyzer_imports():
    """Ensure analyzer module is imported with optimized settings."""
    import analyzer
    # Analyzer module is already optimized
    return analyzer
