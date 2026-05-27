"""Database adapter for stock data persistence.

This module provides a seamless bridge between the existing data_fetcher
and the new database layer. It maintains backward compatibility while
adding persistent storage capabilities.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

import pandas as pd

from data_fetcher import (
    StockBasicInfo,
    StockQuote,
    get_all_stocks as _get_all_stocks,
    get_stock_history as _get_stock_history,
    get_stock_quote as _get_stock_quote,
)
from database import (
    get_stock_history_from_db,
    has_stock_history,
    save_quote,
    save_stock_history,
    save_stock_info,
)

# Configuration
ENABLE_DB_PERSISTENCE = True  # Toggle database persistence
MIN_HISTORY_DAYS_IN_DB = 30   # Minimum days of history to consider DB sufficient


def get_all_stocks(max_age_seconds: int = 300) -> list[StockBasicInfo]:
    """Get all stocks with database persistence.
    
    This wraps the original function and persists stock info to database.
    """
    stocks = _get_all_stocks(max_age_seconds)
    
    if ENABLE_DB_PERSISTENCE:
        for stock in stocks:
            try:
                save_stock_info(stock.code, stock.name, stock.market)
            except Exception:
                # Don't fail if DB save fails
                pass
    
    return stocks


def get_stock_history(
    code: str, 
    days: int = 60, 
    max_age_seconds: int = 1800,
    prefer_db: bool = True,
) -> pd.DataFrame:
    """Get stock history with database fallback and persistence.
    
    Strategy:
    1. If DB has sufficient data and prefer_db=True, return from DB
    2. Otherwise fetch from API and save to DB
    3. Always update DB with fresh data
    
    Args:
        code: Stock code
        days: Number of days of history
        max_age_seconds: Cache max age (for API fallback)
        prefer_db: Prefer database data if available
        
    Returns:
        DataFrame with historical data
    """
    normalized_code = code.strip().zfill(6)
    
    # Check if DB has sufficient data
    if ENABLE_DB_PERSISTENCE and prefer_db:
        try:
            if has_stock_history(normalized_code, days=MIN_HISTORY_DAYS_IN_DB):
                df = get_stock_history_from_db(normalized_code, days=days)
                if len(df) >= days * 0.8:  # Allow 20% gap for holidays/weekends
                    return df
        except Exception:
            # Fall through to API fetch on DB error
            pass
    
    # Fetch from API
    df = _get_stock_history(normalized_code, days=days, max_age_seconds=max_age_seconds)
    
    # Persist to database
    if ENABLE_DB_PERSISTENCE and not df.empty:
        try:
            save_stock_history(normalized_code, df)
        except Exception:
            # Don't fail if DB save fails
            pass
    
    return df


def get_stock_quote(
    code: str, 
    max_age_seconds: int = 8,
    persist: bool = True,
) -> Optional[StockQuote]:
    """Get stock quote with optional database persistence.
    
    Args:
        code: Stock code
        max_age_seconds: Cache max age
        persist: Whether to persist quote to database
        
    Returns:
        StockQuote object or None
    """
    quote = _get_stock_quote(code, max_age_seconds)
    
    if ENABLE_DB_PERSISTENCE and persist and quote:
        try:
            save_quote(
                code=quote.code,
                name=quote.name,
                market=quote.market,
                last_price=quote.last_price,
                open_price=quote.open_price,
                high_price=quote.high_price,
                low_price=quote.low_price,
                prev_close=quote.prev_close,
                change=quote.change,
                change_percent=quote.change_percent,
                volume=quote.volume,
                amount=quote.amount,
            )
        except Exception:
            # Don't fail if DB save fails
            pass
    
    return quote


def prefetch_stock_history(
    codes: list[str],
    days: int = 60,
    force_refresh: bool = False,
) -> dict[str, int]:
    """Prefetch and persist historical data for multiple stocks.
    
    Useful for warming up the database with historical data.
    
    Args:
        codes: List of stock codes
        days: Number of days to fetch
        force_refresh: Force refresh even if DB has data
        
    Returns:
        Dictionary mapping code to number of days saved
    """
    results = {}
    
    for code in codes:
        normalized_code = code.strip().zfill(6)
        
        # Skip if already in DB and not forcing refresh
        if not force_refresh:
            try:
                if has_stock_history(normalized_code, days=days):
                    results[normalized_code] = 0
                    continue
            except Exception:
                pass
        
        # Fetch and save
        try:
            df = _get_stock_history(normalized_code, days=days)
            if not df.empty:
                saved = save_stock_history(normalized_code, df)
                results[normalized_code] = saved
            else:
                results[normalized_code] = -1  # Empty result
        except Exception as exc:
            results[normalized_code] = -2  # Error
    
    return results


def sync_stock_list_to_db() -> int:
    """Sync all stock basic info to database.
    
    Returns:
        Number of stocks synced
    """
    if not ENABLE_DB_PERSISTENCE:
        return 0
    
    stocks = _get_all_stocks()
    count = 0
    
    for stock in stocks:
        try:
            save_stock_info(stock.code, stock.name, stock.market)
            count += 1
        except Exception:
            pass
    
    return count
