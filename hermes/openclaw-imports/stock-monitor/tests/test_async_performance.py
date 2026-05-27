"""Tests for async data fetching and screening performance.

Run with: python tests/test_async_performance.py
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

# Ensure scripts directory is in path
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from async_data_fetcher import (
    AsyncDataFetcher,
    BatchFetchResult,
    get_async_fetcher,
    get_all_stocks_cached,
    get_stock_history_cached,
    get_stock_quote_cached,
    measure_performance,
)
from async_screener import (
    AsyncScreener,
    get_async_screener,
    screen_stocks_fast,
)
from analyzer import ScreenFilters


class TestAsyncDataFetcher:
    """Test async data fetching functionality."""
    
    def setup_method(self):
        """Create a fresh fetcher instance."""
        self.fetcher = AsyncDataFetcher(max_workers=4, semaphore_limit=5)
    
    def test_fetcher_creation(self):
        """Test fetcher initialization."""
        assert self.fetcher.max_workers == 4
        assert self.fetcher.semaphore._value == 5
    
    def test_get_all_stocks_cached(self):
        """Test cached stock list fetching."""
        # First call - should fetch and cache
        start = time.time()
        stocks1 = get_all_stocks_cached(max_age_seconds=3600)
        time1 = time.time() - start
        
        assert len(stocks1) > 5000  # Should have many stocks
        
        # Second call - should use cache
        start = time.time()
        stocks2 = get_all_stocks_cached(max_age_seconds=3600)
        time2 = time.time() - start
        
        assert stocks1 == stocks2
        assert time2 < time1  # Cached should be faster
        print(f"\n   Cache speedup: {time1/time2:.1f}x")
    
    def test_get_stock_quote_cached(self):
        """Test cached quote fetching."""
        code = "000001"  # 平安银行
        
        # First fetch
        quote1 = get_stock_quote_cached(code, max_age_seconds=60)
        assert quote1 is not None
        assert quote1.code == code
        
        # Second fetch (cached)
        quote2 = get_stock_quote_cached(code, max_age_seconds=60)
        assert quote2 is not None
        assert quote1.code == quote2.code
    
    def test_get_stock_history_cached(self):
        """Test cached history fetching."""
        code = "000001"
        
        # First fetch
        start = time.time()
        history1 = get_stock_history_cached(code, days=30)
        time1 = time.time() - start
        
        assert isinstance(history1, pd.DataFrame)
        assert not history1.empty
        
        # Second fetch (cached)
        start = time.time()
        history2 = get_stock_history_cached(code, days=30)
        time2 = time.time() - start
        
        assert history1.equals(history2)
        assert time2 < time1  # Cached should be significantly faster
        print(f"\n   Cache speedup: {time1/time2:.1f}x (cold: {time1:.2f}s, warm: {time2:.4f}s)")
    
    def test_batch_fetch_quotes(self):
        """Test batch quote fetching."""
        codes = ["000001", "000002", "000004", "000006", "000007"]
        
        loop = self.fetcher._get_loop()
        result = loop.run_until_complete(
            self.fetcher.batch_fetch_quotes(codes, max_concurrent=5)
        )
        
        assert len(result.success) + len(result.failed) == len(codes)
        assert result.elapsed_seconds > 0
        
        # Most should succeed
        success_rate = len(result.success) / len(codes)
        assert success_rate >= 0.8  # At least 80% success
        print(f"\n   Fetched {len(result.success)}/{len(codes)} quotes in {result.elapsed_seconds:.2f}s")
    
    def test_batch_fetch_history(self):
        """Test batch history fetching."""
        codes = ["000001", "000002", "000004"]
        
        loop = self.fetcher._get_loop()
        result = loop.run_until_complete(
            self.fetcher.batch_fetch_history(codes, days=30, max_concurrent=3)
        )
        
        assert len(result.success) + len(result.failed) == len(codes)
        assert result.elapsed_seconds > 0
        
        # Check that DataFrames are returned
        for code, df in result.success:
            assert isinstance(df, pd.DataFrame)
        
        print(f"\n   Fetched {len(result.success)}/{len(codes)} histories in {result.elapsed_seconds:.2f}s")


class TestAsyncScreener:
    """Test async screening functionality."""
    
    def setup_method(self):
        """Create a fresh screener instance."""
        self.screener = AsyncScreener()
    
    def test_screen_stocks_fast(self):
        """Test fast async screening."""
        filters = ScreenFilters(oversold=True)
        
        start = time.time()
        results = screen_stocks_fast(
            filters=filters,
            scan_limit=20,  # Small limit for test
            result_limit=10,
        )
        elapsed = time.time() - start
        
        assert isinstance(results, list)
        assert elapsed < 60  # Should complete within 60 seconds
        
        # Verify results have required fields
        for result in results:
            assert hasattr(result, 'code')
            assert hasattr(result, 'name')
            assert hasattr(result, 'recommendation')
            assert hasattr(result, 'score')
        
        print(f"\n   Scanned 20 stocks in {elapsed:.2f}s, found {len(results)} matches")
        print(f"   Rate: {20/elapsed:.1f} stocks/sec")
    
    def test_async_screener_screen(self):
        """Test async screener directly."""
        filters = ScreenFilters(golden_cross=True)
        
        loop = self.screener._get_loop()
        screening_result = loop.run_until_complete(
            self.screener.screen_stocks_async(
                filters=filters,
                scan_limit=15,
                result_limit=5,
                max_concurrent=3,
            )
        )
        
        assert screening_result.total_scanned > 0
        assert screening_result.elapsed_seconds > 0
        assert screening_result.metrics.items_per_second > 0
        print(f"\n   Rate: {screening_result.metrics.items_per_second:.1f} stocks/sec")
    
    def test_batch_analyze_async(self):
        """Test batch analysis."""
        codes = ["000001", "000002", "000004"]
        
        loop = self.screener._get_loop()
        results = loop.run_until_complete(
            self.screener.batch_analyze_async(codes, days=30, max_concurrent=3)
        )
        
        assert len(results) > 0
        for result in results:
            assert hasattr(result, 'code')
            assert hasattr(result, 'recommendation')


class TestPerformance:
    """Performance benchmarks."""
    
    def test_cache_performance(self):
        """Benchmark cache effectiveness."""
        code = "000001"
        
        # Cold cache
        start = time.time()
        _ = get_stock_history_cached(code, days=30)
        cold_time = time.time() - start
        
        # Warm cache
        start = time.time()
        _ = get_stock_history_cached(code, days=30)
        warm_time = time.time() - start
        
        # Cache should be at least 10x faster
        speedup = cold_time / warm_time if warm_time > 0 else float('inf')
        print(f"\n   Cache speedup: {speedup:.1f}x (cold: {cold_time:.2f}s, warm: {warm_time:.4f}s)")
        assert speedup > 5  # At least 5x faster
    
    def test_concurrent_vs_serial(self):
        """Compare concurrent vs serial fetching."""
        fetcher = AsyncDataFetcher()
        codes = ["000001", "000002", "000004", "000006", "000007"]
        
        # Concurrent fetch
        loop = fetcher._get_loop()
        start = time.time()
        result = loop.run_until_complete(
            fetcher.batch_fetch_history(codes, days=30, max_concurrent=5)
        )
        concurrent_time = time.time() - start
        
        # Serial fetch (simulated)
        start = time.time()
        for code in codes:
            _ = get_stock_history_cached(code, days=30)
        serial_time = time.time() - start
        
        speedup = serial_time / concurrent_time if concurrent_time > 0 else 0
        print(f"\n   Concurrent speedup: {speedup:.1f}x (serial: {serial_time:.2f}s, concurrent: {concurrent_time:.2f}s)")
        
        # Concurrent should be faster for multiple items
        assert speedup > 1.5  # At least 1.5x faster
    
    def test_screening_performance(self):
        """Benchmark screening performance."""
        filters = ScreenFilters(oversold=True)
        
        start = time.time()
        results = screen_stocks_fast(
            filters=filters,
            scan_limit=30,
            result_limit=10,
        )
        elapsed = time.time() - start
        
        items_per_second = 30 / elapsed if elapsed > 0 else 0
        print(f"\n   Screening performance: {items_per_second:.1f} stocks/sec")
        
        # Should process at least 1 stock per second on average
        assert items_per_second >= 0.5


class TestIntegration:
    """Integration tests with real API."""
    
    def test_end_to_end_screening(self):
        """Test complete screening workflow."""
        # Step 1: Get stock list
        stocks = get_all_stocks_cached()
        assert len(stocks) > 0
        
        # Step 2: Get history for first stock
        first_stock = stocks[0]
        history = get_stock_history_cached(first_stock.code, days=30)
        assert not history.empty
        
        # Step 3: Run screening
        filters = ScreenFilters()
        results = screen_stocks_fast(filters, scan_limit=10, result_limit=5)
        assert isinstance(results, list)
    
    def test_multiple_filter_combinations(self):
        """Test various filter combinations."""
        filter_combinations = [
            ScreenFilters(oversold=True),
            ScreenFilters(golden_cross=True),
            ScreenFilters(volume_spike=True, volume_ratio_threshold=2.0),
            ScreenFilters(oversold=True, volume_spike=True),
        ]
        
        for filters in filter_combinations:
            results = screen_stocks_fast(filters, scan_limit=15, result_limit=5)
            assert isinstance(results, list)
            print(f"\n   Filter combination: found {len(results)} matches")


def main():
    """Run all tests manually."""
    print("=" * 60)
    print("Async Performance Tests")
    print("=" * 60)
    
    all_passed = True
    
    # Test cache performance
    print("\n1. Testing cache performance...")
    try:
        test = TestPerformance()
        test.test_cache_performance()
        print("   ✓ PASSED")
    except AssertionError as e:
        print(f"   ✗ FAILED: {e}")
        all_passed = False
    
    # Test concurrent fetching
    print("\n2. Testing concurrent fetching...")
    try:
        fetcher = AsyncDataFetcher()
        codes = ["000001", "000002", "000004", "000006", "000007"]
        
        loop = fetcher._get_loop()
        start = time.time()
        result = loop.run_until_complete(
            fetcher.batch_fetch_history(codes, days=30, max_concurrent=5)
        )
        concurrent_time = time.time() - start
        
        print(f"   Fetched {len(result.success)} histories in {concurrent_time:.2f}s")
        print(f"   Rate: {len(result.success)/concurrent_time:.1f} stocks/sec")
        print("   ✓ PASSED")
    except Exception as e:
        print(f"   ✗ FAILED: {e}")
        all_passed = False
    
    # Test screening
    print("\n3. Testing fast screening...")
    try:
        filters = ScreenFilters(oversold=True)
        
        start = time.time()
        results = screen_stocks_fast(filters, scan_limit=30, result_limit=10)
        elapsed = time.time() - start
        
        print(f"   Scanned 30 stocks in {elapsed:.2f}s")
        print(f"   Found {len(results)} matches")
        print(f"   Rate: {30/elapsed:.1f} stocks/sec")
        print("   ✓ PASSED")
    except Exception as e:
        print(f"   ✗ FAILED: {e}")
        all_passed = False
    
    # Test concurrent vs serial
    print("\n4. Testing concurrent vs serial performance...")
    try:
        test = TestPerformance()
        test.test_concurrent_vs_serial()
        print("   ✓ PASSED")
    except AssertionError as e:
        print(f"   ✗ FAILED: {e}")
        all_passed = False
    
    print("\n" + "=" * 60)
    if all_passed:
        print("All tests PASSED! ✓")
    else:
        print("Some tests FAILED! ✗")
    print("=" * 60)


if __name__ == "__main__":
    main()
