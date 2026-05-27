"""Asynchronous data fetching with caching and concurrency control.

This module provides high-performance async data fetching with:
- Connection pooling via asyncio
- Intelligent caching with TTL
- Concurrent batch processing
- Graceful fallback to sync methods
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import wraps
from typing import Any, Callable, Coroutine, Optional, TypeVar

import pandas as pd

from data_fetcher import (
    StockBasicInfo,
    StockQuote,
    get_all_stocks,
    get_stock_history,
    get_stock_quote,
    _CACHE,
    _normalize_code,
)

T = TypeVar("T")

# Default cache TTLs
CACHE_TTL = {
    "stock_list": 3600,      # 1 hour
    "stock_quote": 60,       # 1 minute
    "stock_history": 900,    # 15 minutes
    "screening": 60,         # 1 minute
}

# Thread pool for CPU-bound operations
_executor = ThreadPoolExecutor(max_workers=4)


def async_cache(ttl_key: str):
    """Decorator to cache async function results."""
    def decorator(func: Callable[..., Coroutine[Any, Any, T]]) -> Callable[..., Coroutine[Any, Any, T]]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            # Build cache key
            cache_key = f"{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
            ttl = CACHE_TTL.get(ttl_key, 300)
            
            # Try cache
            cached = _CACHE.get(cache_key, max_age_seconds=ttl)
            if cached is not None:
                return cached
            
            # Execute and cache
            result = await func(*args, **kwargs)
            _CACHE.set(cache_key, result)
            return result
        return wrapper
    return decorator


@dataclass
class BatchFetchResult:
    """Result of batch fetching operation."""
    success: list[tuple[str, Any]]
    failed: list[tuple[str, Exception]]
    elapsed_seconds: float


class AsyncDataFetcher:
    """High-performance async data fetcher with caching."""
    
    def __init__(self, max_workers: int = 8, semaphore_limit: int = 10):
        self.max_workers = max_workers
        self.semaphore = asyncio.Semaphore(semaphore_limit)
        self._loop: Optional[asyncio.AbstractEventLoop] = None
    
    def _get_loop(self) -> asyncio.AbstractEventLoop:
        """Get or create event loop."""
        try:
            return asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop
    
    async def _fetch_with_semaphore(
        self, 
        func: Callable[..., T], 
        *args, 
        **kwargs
    ) -> T:
        """Fetch with semaphore-controlled concurrency."""
        async with self.semaphore:
            loop = self._get_loop()
            # Run blocking function in thread pool
            return await loop.run_in_executor(_executor, func, *args, **kwargs)
    
    @async_cache("stock_list")
    async def get_all_stocks_async(self) -> list[StockBasicInfo]:
        """Async version of get_all_stocks."""
        loop = self._get_loop()
        return await loop.run_in_executor(_executor, get_all_stocks)
    
    @async_cache("stock_quote")
    async def get_stock_quote_async(self, code: str) -> Optional[StockQuote]:
        """Async version of get_stock_quote."""
        normalized = _normalize_code(code)
        loop = self._get_loop()
        return await loop.run_in_executor(_executor, get_stock_quote, normalized)
    
    async def get_stock_history_async(
        self, 
        code: str, 
        days: int = 90
    ) -> pd.DataFrame:
        """Async version of get_stock_history with caching."""
        normalized = _normalize_code(code)
        cache_key = f"history:{normalized}:{days}"
        
        # Try cache
        cached = _CACHE.get(cache_key, max_age_seconds=CACHE_TTL["stock_history"])
        if cached is not None and isinstance(cached, pd.DataFrame):
            return cached
        
        # Fetch
        loop = self._get_loop()
        result = await loop.run_in_executor(_executor, get_stock_history, normalized, days)
        
        # Cache result
        if not result.empty:
            _CACHE.set(cache_key, result)
        
        return result
    
    async def batch_fetch_quotes(
        self, 
        codes: list[str],
        max_concurrent: int = 10
    ) -> BatchFetchResult:
        """Fetch multiple stock quotes concurrently.
        
        Args:
            codes: List of stock codes to fetch
            max_concurrent: Maximum concurrent requests
            
        Returns:
            BatchFetchResult with success and failed items
        """
        start = time.time()
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def fetch_one(code: str) -> tuple[str, Optional[StockQuote]]:
            async with semaphore:
                try:
                    result = await self.get_stock_quote_async(code)
                    return code, result
                except Exception as e:
                    return code, e
        
        # Fetch all concurrently
        tasks = [fetch_one(code) for code in codes]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Partition results
        success = []
        failed = []
        for code, result in results:
            if isinstance(result, Exception):
                failed.append((code, result))
            else:
                success.append((code, result))
        
        elapsed = time.time() - start
        return BatchFetchResult(success, failed, elapsed)
    
    async def batch_fetch_history(
        self, 
        codes: list[str],
        days: int = 90,
        max_concurrent: int = 5
    ) -> BatchFetchResult:
        """Fetch historical data for multiple stocks concurrently.
        
        Args:
            codes: List of stock codes to fetch
            days: Number of days of history
            max_concurrent: Maximum concurrent requests (lower than quotes due to data size)
            
        Returns:
            BatchFetchResult with success (code, DataFrame) and failed items
        """
        start = time.time()
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def fetch_one(code: str) -> tuple[str, pd.DataFrame]:
            async with semaphore:
                try:
                    result = await self.get_stock_history_async(code, days)
                    return code, result
                except Exception as e:
                    return code, e
        
        # Fetch all concurrently
        tasks = [fetch_one(code) for code in codes]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Partition results
        success = []
        failed = []
        for item in results:
            if isinstance(item, Exception):
                failed.append(("unknown", item))
            else:
                code, result = item
                if isinstance(result, Exception):
                    failed.append((code, result))
                else:
                    success.append((code, result))
        
        elapsed = time.time() - start
        return BatchFetchResult(success, failed, elapsed)


# Global instance for reuse
_fetcher = AsyncDataFetcher()


def get_async_fetcher() -> AsyncDataFetcher:
    """Get the global async fetcher instance."""
    return _fetcher


# Sync-compatible wrappers for gradual migration

def get_all_stocks_cached(max_age_seconds: int = 3600) -> list[StockBasicInfo]:
    """Get all stocks with caching (sync wrapper)."""
    cache_key = "stock_list:all"
    cached = _CACHE.get(cache_key, max_age_seconds=max_age_seconds)
    if cached is not None:
        return cached
    
    result = get_all_stocks()
    _CACHE.set(cache_key, result)
    return result


def get_stock_history_cached(code: str, days: int = 90) -> pd.DataFrame:
    """Get stock history with caching (sync wrapper)."""
    normalized = _normalize_code(code)
    cache_key = f"history:{normalized}:{days}"
    
    cached = _CACHE.get(cache_key, max_age_seconds=CACHE_TTL["stock_history"])
    if cached is not None and isinstance(cached, pd.DataFrame):
        return cached
    
    result = get_stock_history(normalized, days)
    if not result.empty:
        _CACHE.set(cache_key, result)
    return result


def get_stock_quote_cached(code: str, max_age_seconds: int = 60) -> Optional[StockQuote]:
    """Get stock quote with caching (sync wrapper)."""
    normalized = _normalize_code(code)
    cache_key = f"quote:{normalized}"
    
    cached = _CACHE.get(cache_key, max_age_seconds=max_age_seconds)
    if cached is not None:
        return cached
    
    result = get_stock_quote(normalized)
    if result is not None:
        _CACHE.set(cache_key, result)
    return result


# Performance measurement utilities

@dataclass
class PerformanceMetrics:
    """Metrics for performance measurement."""
    operation: str
    items_processed: int
    elapsed_seconds: float
    items_per_second: float
    cache_hits: int = 0
    cache_misses: int = 0


def measure_performance(
    operation: str,
    items: int,
    elapsed: float,
    cache_hits: int = 0,
    cache_misses: int = 0
) -> PerformanceMetrics:
    """Create performance metrics."""
    return PerformanceMetrics(
        operation=operation,
        items_processed=items,
        elapsed_seconds=elapsed,
        items_per_second=items / elapsed if elapsed > 0 else 0,
        cache_hits=cache_hits,
        cache_misses=cache_misses,
    )
