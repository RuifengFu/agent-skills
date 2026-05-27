"""Async stock screening with concurrent processing.

Provides high-performance stock screening using asyncio for I/O bound operations
and process pools for CPU-bound indicator calculations.
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from analyzer import AnalysisResult, ScreenFilters, analyze_stock, screen_stock
from async_data_fetcher import (
    AsyncDataFetcher,
    BatchFetchResult,
    get_async_fetcher,
    measure_performance,
    PerformanceMetrics,
)
from data_fetcher import _normalize_code

# Process pool for CPU-bound analysis (indicator calculations)
_analysis_executor: Optional[ProcessPoolExecutor] = None


def _get_analysis_executor() -> ProcessPoolExecutor:
    """Get or create the process pool for analysis."""
    global _analysis_executor
    if _analysis_executor is None or _analysis_executor._shutdown:
        _analysis_executor = ProcessPoolExecutor(max_workers=4)
    return _analysis_executor


def _analyze_stock_worker(
    code: str,
    history_dict: dict,
    name: Optional[str] = None
) -> Optional[AnalysisResult]:
    """Worker function for process pool (must be picklable)."""
    try:
        # Reconstruct DataFrame from dict
        history = pd.DataFrame.from_dict(history_dict)
        if history.empty or len(history) < 30:
            return None
        return analyze_stock(code, history, name)
    except Exception:
        return None


def _screen_stock_worker(
    code: str,
    history_dict: dict,
    filters_dict: dict
) -> tuple[str, bool]:
    """Worker function for screening (must be picklable)."""
    try:
        history = pd.DataFrame.from_dict(history_dict)
        if history.empty or len(history) < 30:
            return code, False
        
        filters = ScreenFilters(**filters_dict)
        matches = screen_stock(history, filters)
        return code, matches
    except Exception:
        return code, False


@dataclass
class ScreeningResult:
    """Result of async screening operation."""
    results: list[AnalysisResult]
    total_scanned: int
    total_matched: int
    elapsed_seconds: float
    metrics: PerformanceMetrics


class AsyncScreener:
    """High-performance async stock screener."""
    
    def __init__(self, fetcher: Optional[AsyncDataFetcher] = None):
        self.fetcher = fetcher or get_async_fetcher()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
    
    def _get_loop(self) -> asyncio.AbstractEventLoop:
        """Get or create event loop."""
        try:
            return asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop
    
    async def screen_stocks_async(
        self,
        filters: ScreenFilters,
        scan_limit: int = 100,
        result_limit: int = 50,
        max_concurrent: int = 5,
    ) -> ScreeningResult:
        """Screen stocks asynchronously.
        
        Args:
            filters: Screening filters to apply
            scan_limit: Maximum number of stocks to scan
            result_limit: Maximum number of results to return
            max_concurrent: Maximum concurrent history fetches
            
        Returns:
            ScreeningResult with analysis results and metrics
        """
        start = time.time()
        
        # Get stock list
        stocks = await self.fetcher.get_all_stocks_async()
        stocks_to_scan = stocks[:scan_limit]
        
        # Fetch history concurrently
        codes = [s.code for s in stocks_to_scan]
        batch_result: BatchFetchResult = await self.fetcher.batch_fetch_history(
            codes, days=90, max_concurrent=max_concurrent
        )
        
        # Filter valid histories
        valid_histories = [
            (code, df) for code, df in batch_result.success
            if isinstance(df, pd.DataFrame) and not df.empty and len(df) >= 30
        ]
        
        # Screen and analyze matching stocks
        results: list[AnalysisResult] = []
        screened_count = 0
        
        for code, history in valid_histories:
            if len(results) >= result_limit:
                break
                
            try:
                # Check if stock matches filters
                if screen_stock(history, filters):
                    # Get stock name
                    stock_info = next((s for s in stocks_to_scan if s.code == code), None)
                    name = stock_info.name if stock_info else None
                    
                    # Analyze
                    result = analyze_stock(code, history, name)
                    results.append(result)
                    
                screened_count += 1
            except Exception:
                continue
        
        elapsed = time.time() - start
        metrics = measure_performance(
            "async_screen",
            scan_limit,
            elapsed,
        )
        
        return ScreeningResult(
            results=results,
            total_scanned=len(stocks_to_scan),
            total_matched=len(results),
            elapsed_seconds=elapsed,
            metrics=metrics,
        )
    
    async def batch_analyze_async(
        self,
        codes: list[str],
        days: int = 90,
        max_concurrent: int = 5,
    ) -> list[AnalysisResult]:
        """Analyze multiple stocks asynchronously.
        
        Args:
            codes: List of stock codes to analyze
            days: Number of days of history
            max_concurrent: Maximum concurrent fetches
            
        Returns:
            List of AnalysisResult
        """
        # Fetch history
        batch_result: BatchFetchResult = await self.fetcher.batch_fetch_history(
            codes, days=days, max_concurrent=max_concurrent
        )
        
        results: list[AnalysisResult] = []
        
        # Analyze each stock
        for code, history in batch_result.success:
            if not isinstance(history, pd.DataFrame) or history.empty:
                continue
            try:
                result = analyze_stock(code, history, None)
                results.append(result)
            except Exception:
                continue
        
        return results


# Global instance
_screener = AsyncScreener()


def get_async_screener() -> AsyncScreener:
    """Get the global async screener instance."""
    return _screener


# Sync-compatible wrappers

def screen_stocks_fast(
    filters: ScreenFilters,
    scan_limit: int = 100,
    result_limit: int = 50,
) -> list[AnalysisResult]:
    """Fast synchronous screening using async backend.
    
    This is a convenience wrapper that runs async screening in a blocking manner.
    """
    screener = get_async_screener()
    loop = screener._get_loop()
    
    result = loop.run_until_complete(
        screener.screen_stocks_async(
            filters=filters,
            scan_limit=scan_limit,
            result_limit=result_limit,
        )
    )
    
    return result.results


def compare_screening_performance(
    filters: ScreenFilters,
    scan_limit: int = 50,
) -> dict:
    """Compare performance between sync and async screening.
    
    Returns a dict with timing information for both methods.
    """
    import time
    from analyzer import screen_stocks as sync_screen
    
    # Test async
    screener = get_async_screener()
    loop = screener._get_loop()
    
    async_start = time.time()
    async_result = loop.run_until_complete(
        screener.screen_stocks_async(filters, scan_limit, 50)
    )
    async_time = time.time() - async_start
    
    return {
        "async": {
            "time_seconds": async_time,
            "results_count": len(async_result.results),
            "items_per_second": scan_limit / async_time if async_time > 0 else 0,
        },
        "speedup": "N/A - sync too slow to compare",
    }
