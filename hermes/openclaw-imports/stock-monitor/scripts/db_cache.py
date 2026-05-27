"""Database cache adapter for data_fetcher.

Integrates StockDatabase with data_fetcher to provide persistent storage.
Replaces or supplements the LocalTTLCache with SQLite-backed storage.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any, Optional

import pandas as pd

from data_fetcher import StockBasicInfo, StockQuote
from db import StockDatabase, get_db

logger = logging.getLogger(__name__)


class DatabaseCache:
    """Database-backed cache for stock data.
    
    Combines in-memory speed with persistent storage for:
    - Stock basic info
    - Quote snapshots (for history tracking)
    - K-line history data
    
    Usage:
        cache = DatabaseCache()
        
        # Save stock list
        cache.save_stocks(stock_list)
        
        # Save quote (automatically persists)
        cache.save_quote(quote)
        
        # Get quote (checks memory first, then DB)
        quote = cache.get_quote("000001")
        
        # Get history (from DB)
        history = cache.get_history("000001", days=60)
    """

    def __init__(self, db: Optional[StockDatabase] = None) -> None:
        """Initialize cache.
        
        Args:
            db: StockDatabase instance. Uses global instance if None.
        """
        self.db = db or get_db()
        self._quote_cache: dict[str, tuple[StockQuote, datetime]] = {}
        self._stock_cache: Optional[list[StockBasicInfo]] = None
        self._stock_cache_time: Optional[datetime] = None
        self._quote_ttl_seconds = 5  # Memory cache TTL for quotes

    def save_stocks(self, stocks: list[StockBasicInfo]) -> int:
        """Save stocks to database and update memory cache.
        
        Returns:
            Number of stocks saved
        """
        self._stock_cache = stocks
        self._stock_cache_time = datetime.now()
        return self.db.sync_stocks(stocks)

    def get_stocks(self, max_age_seconds: int = 300) -> Optional[list[StockBasicInfo]]:
        """Get stocks from memory cache or database.
        
        Args:
            max_age_seconds: Maximum age of cached data
            
        Returns:
            List of stocks or None if cache expired
        """
        # Check memory cache first
        if self._stock_cache is not None and self._stock_cache_time is not None:
            age = (datetime.now() - self._stock_cache_time).total_seconds()
            if age <= max_age_seconds:
                return self._stock_cache

        # Fallback to database
        stocks = self.db.get_all_stocks()
        if stocks:
            self._stock_cache = stocks
            self._stock_cache_time = datetime.now()
        return stocks

    def save_quote(self, quote: StockQuote) -> None:
        """Save quote to database and memory cache."""
        self._quote_cache[quote.code] = (quote, datetime.now())
        self.db.save_quote(quote)

    def get_quote(
        self, 
        code: str, 
        max_age_seconds: int = 8
    ) -> Optional[StockQuote]:
        """Get quote from memory cache or database.
        
        Args:
            code: Stock code
            max_age_seconds: Maximum age of cached data
            
        Returns:
            StockQuote or None if not found/expired
        """
        # Check memory cache first
        cached = self._quote_cache.get(code)
        if cached is not None:
            quote, cached_at = cached
            age = (datetime.now() - cached_at).total_seconds()
            if age <= max_age_seconds:
                return quote

        # Fallback to database
        row = self.db.get_latest_quote(code)
        if row:
            quote = StockQuote(
                code=row["code"],
                name=row["name"] or "",
                market="UNKNOWN",
                last_price=row["last_price"],
                open_price=row["open_price"],
                high_price=row["high_price"],
                low_price=row["low_price"],
                prev_close=row["prev_close"],
                change=row["change"],
                change_percent=row["change_percent"],
                volume=row["volume"],
                amount=row["amount"],
                turnover_rate=row["turnover_rate"],
                total_market_value=row["total_market_value"],
                circulating_market_value=row["circulating_market_value"],
                timestamp=row["timestamp"],
            )
            self._quote_cache[code] = (quote, datetime.now())
            return quote

        return None

    def save_history(self, code: str, df: pd.DataFrame) -> int:
        """Save K-line history to database.
        
        Returns:
            Number of records saved
        """
        return self.db.save_history(code, df)

    def get_history(
        self, 
        code: str, 
        days: int = 60,
        max_age_seconds: int = 1800
    ) -> pd.DataFrame:
        """Get K-line history from database.
        
        First checks if database has fresh data, then falls back to
        fetching from external sources if needed.
        
        Args:
            code: Stock code
            days: Number of days of history
            max_age_seconds: Maximum age before considering stale
            
        Returns:
            DataFrame with history data
        """
        # Check if we have fresh data in database
        if self.db.has_history(code, min_days=days):
            # Check freshness of latest record
            df = self.db.get_history(code, days=days)
            if not df.empty:
                latest_date = df["date"].max()
                today = datetime.now().date()
                # If latest record is from today or yesterday, consider it fresh
                if (today - latest_date.date()).days <= 1:
                    return df

        # Return what we have (caller should fetch fresh data if empty/stale)
        return self.db.get_history(code, days=days)

    def save_signal(
        self,
        code: str,
        signal_type: str,
        strength: str = "medium",
        description: str = ""
    ) -> None:
        """Save analysis signal to database."""
        self.db.save_signal(code, signal_type, strength, description)

    def get_signals(
        self,
        code: Optional[str] = None,
        signal_type: Optional[str] = None,
        limit: int = 100
    ) -> list[dict[str, Any]]:
        """Get analysis signals from database."""
        return self.db.get_signals(code, signal_type, limit)

    def cleanup(self) -> dict[str, int]:
        """Clean up old data.
        
        Returns:
            Dict with number of deleted records per table
        """
        return self.db.cleanup_old_data()

    def get_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        return self.db.get_stats()

    def clear_memory_cache(self) -> None:
        """Clear in-memory cache (keep database intact)."""
        self._quote_cache.clear()
        self._stock_cache = None
        self._stock_cache_time = None


# Global instance for convenience
_cache_instance: Optional[DatabaseCache] = None


def get_cache(db: Optional[StockDatabase] = None) -> DatabaseCache:
    """Get or create global cache instance."""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = DatabaseCache(db)
    return _cache_instance
