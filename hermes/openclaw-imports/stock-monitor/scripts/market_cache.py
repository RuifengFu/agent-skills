"""Enhanced caching with market hours awareness.

This module provides intelligent caching that:
- Respects market trading hours
- Auto-refreshes data after market close
- Provides stale-while-revalidate pattern
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any, Optional, Callable
from functools import wraps

from data_fetcher import _CACHE, LocalTTLCache

# Market hours (China A-share)
MARKET_OPEN_HOUR = 9
MARKET_OPEN_MINUTE = 30
MARKET_CLOSE_HOUR = 15
MARKET_CLOSE_MINUTE = 0

# Cache TTLs based on market state
CACHE_TTL_STRATEGY = {
    "market_open": {
        "stock_list": 300,      # 5 minutes during trading
        "stock_quote": 30,      # 30 seconds during trading
        "stock_history": 600,   # 10 minutes during trading
    },
    "market_closed": {
        "stock_list": 3600,     # 1 hour after close
        "stock_quote": 1800,    # 30 minutes after close
        "stock_history": 3600,  # 1 hour after close
    },
}


def is_market_open() -> bool:
    """Check if the market is currently open.
    
    China A-share market hours:
    - Morning: 09:30 - 11:30
    - Afternoon: 13:00 - 15:00
    - Monday to Friday only
    """
    now = datetime.now()
    
    # Check if weekday (Monday=0, Friday=4)
    if now.weekday() > 4:
        return False
    
    hour, minute = now.hour, now.minute
    current_time = hour * 60 + minute
    
    # Morning session: 09:30 - 11:30
    morning_start = 9 * 60 + 30
    morning_end = 11 * 60 + 30
    
    # Afternoon session: 13:00 - 15:00
    afternoon_start = 13 * 60
    afternoon_end = 15 * 60
    
    return (morning_start <= current_time < morning_end or 
            afternoon_start <= current_time < afternoon_end)


def get_cache_ttl(data_type: str) -> int:
    """Get appropriate cache TTL based on market state and data type."""
    market_state = "market_open" if is_market_open() else "market_closed"
    return CACHE_TTL_STRATEGY[market_state].get(data_type, 300)


def smart_cache(data_type: str, max_age_override: Optional[int] = None):
    """Decorator for smart caching based on market hours.
    
    Args:
        data_type: Type of data (stock_list, stock_quote, stock_history)
        max_age_override: Optional override for cache TTL in seconds
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            # Build cache key
            cache_key = f"{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
            
            # Determine TTL
            if max_age_override:
                ttl = max_age_override
            else:
                ttl = get_cache_ttl(data_type)
            
            # Try cache first
            cached = _CACHE.get(cache_key, max_age_seconds=ttl)
            if cached is not None:
                return cached
            
            # Fetch and cache
            result = func(*args, **kwargs)
            if result is not None:
                _CACHE.set(cache_key, result)
            return result
        return wrapper
    return decorator


def stale_while_revalidate(
    data_type: str,
    stale_ttl: int = 86400,  # 24 hours
    revalidate_ttl: Optional[int] = None
):
    """Decorator implementing stale-while-revalidate pattern.
    
    Returns stale data immediately while refreshing in background.
    
    Args:
        data_type: Type of data
        stale_ttl: How long to keep stale data
        revalidate_ttl: How often to revalidate (defaults to market-based)
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            cache_key = f"{func.__name__}:{str(args)}:{str(sorted(kwargs.items()))}"
            
            revalidate_age = revalidate_ttl or get_cache_ttl(data_type)
            
            # Try fresh cache
            fresh = _CACHE.get(cache_key, max_age_seconds=revalidate_age)
            if fresh is not None:
                return fresh
            
            # Try stale cache
            stale = _CACHE.get(cache_key, max_age_seconds=stale_ttl)
            
            try:
                # Fetch fresh data
                result = func(*args, **kwargs)
                if result is not None:
                    _CACHE.set(cache_key, result)
                    return result
            except Exception:
                # On error, return stale data if available
                if stale is not None:
                    return stale
                raise
            
            # No fresh data, return stale
            return stale
        return wrapper
    return decorator


class MarketAwareCache:
    """Cache manager that respects market hours."""
    
    def __init__(self):
        self._last_market_check: Optional[datetime] = None
        self._market_was_open: bool = False
    
    def _check_market_transition(self) -> bool:
        """Check if market just closed (for cache invalidation)."""
        now = datetime.now()
        is_open = is_market_open()
        
        if self._last_market_check is None:
            self._last_market_check = now
            self._market_was_open = is_open
            return False
        
        # Detect market close
        transition = self._market_was_open and not is_open
        
        self._last_market_check = now
        self._market_was_open = is_open
        
        return transition
    
    def should_refresh(self, data_type: str, last_update: datetime) -> bool:
        """Determine if data should be refreshed based on market state."""
        # Always refresh if market just closed (new EOD data available)
        if self._check_market_transition():
            return True
        
        ttl = get_cache_ttl(data_type)
        age = (datetime.now() - last_update).total_seconds()
        
        return age > ttl
    
    def get_cache_info(self) -> dict:
        """Get current cache status info."""
        return {
            "market_open": is_market_open(),
            "market_transition": self._check_market_transition(),
            "current_ttl_strategy": "market_open" if is_market_open() else "market_closed",
        }


# Global instance
_market_cache = MarketAwareCache()


def get_market_cache() -> MarketAwareCache:
    """Get the global market-aware cache instance."""
    return _market_cache
