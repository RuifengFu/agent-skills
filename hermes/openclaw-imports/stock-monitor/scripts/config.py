"""Configuration for stock monitor data sources."""

from __future__ import annotations

import os
from typing import Dict, Optional


class DataSourceConfig:
    """Configuration for HTTP proxies and data source priorities."""
    
    # HTTP Proxy settings (from environment or direct config)
    HTTP_PROXY: Optional[str] = os.getenv("HTTP_PROXY") or os.getenv("http_proxy")
    HTTPS_PROXY: Optional[str] = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    
    # Request timeouts (seconds)
    CONNECT_TIMEOUT: float = 10.0
    READ_TIMEOUT: float = 30.0
    
    # Data source priority (first available is used)
    SPOT_SOURCES: list[str] = [
        "em",      # 东方财富 (most complete fields)
        "sina",    # 新浪财经 (fallback)
        "tx",      # 腾讯财经 (fallback)
    ]
    
    HISTORY_SOURCES: list[str] = [
        "em",      # 东方财富
        "tx",      # 腾讯财经
    ]
    
    # Cache TTL settings (seconds)
    CACHE_TTL_SPOT: int = 10          # 实时行情缓存
    CACHE_TTL_STOCK_LIST: int = 300   # 股票列表缓存
    CACHE_TTL_QUOTE: int = 8          # 个股报价缓存
    CACHE_TTL_HISTORY: int = 1800     # 历史数据缓存
    
    @classmethod
    def get_proxies(cls) -> Optional[Dict[str, str]]:
        """Return proxy dict for requests/httpx."""
        proxies = {}
        if cls.HTTP_PROXY:
            proxies["http"] = cls.HTTP_PROXY
        if cls.HTTPS_PROXY:
            proxies["https"] = cls.HTTPS_PROXY
        return proxies if proxies else None
    
    @classmethod
    def apply_to_akshare(cls) -> None:
        """Apply proxy settings to AKShare's underlying requests."""
        import os
        if cls.HTTP_PROXY:
            os.environ["HTTP_PROXY"] = cls.HTTP_PROXY
        if cls.HTTPS_PROXY:
            os.environ["HTTPS_PROXY"] = cls.HTTPS_PROXY


# Global config instance
config = DataSourceConfig()
