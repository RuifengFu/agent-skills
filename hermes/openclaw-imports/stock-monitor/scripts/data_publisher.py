"""WebSocket data publisher for real-time stock data.

负责定时获取股票数据并通过 WebSocket 广播给所有连接的客户端。
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import asdict
from datetime import datetime
from typing import Any, Callable, Optional

from data_fetcher import get_all_stocks, get_stock_quote, StockQuote


class DataPublisher:
    """Real-time stock data publisher with background polling.
    
    功能：
    - 定时轮询股票数据
    - 检测数据变化
    - 通过回调函数推送更新
    - 管理订阅列表
    """
    
    def __init__(
        self,
        poll_interval: float = 5.0,
        market_hours_only: bool = True,
    ) -> None:
        """Initialize the data publisher.
        
        Args:
            poll_interval: 数据轮询间隔（秒）
            market_hours_only: 是否只在交易时段推送数据
        """
        self.poll_interval = poll_interval
        self.market_hours_only = market_hours_only
        
        self._subscribed_codes: set[str] = set()  # 用户订阅的股票代码
        self._all_codes: list[str] = []  # 全市场股票代码（用于大盘数据）
        self._last_data: dict[str, dict] = {}  # 上次推送的数据（用于变化检测）
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._callbacks: list[Callable[[str, dict], None]] = []  # 数据更新回调
        self._lock = threading.RLock()
    
    def add_callback(self, callback: Callable[[str, dict], None]) -> None:
        """Add a callback for data updates.
        
        Args:
            callback: 回调函数，接收 (event_type, data) 参数
        """
        with self._lock:
            self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[str, dict], None]) -> None:
        """Remove a data update callback."""
        with self._lock:
            if callback in self._callbacks:
                self._callbacks.remove(callback)
    
    def subscribe(self, codes: list[str]) -> None:
        """Subscribe to specific stock codes.
        
        Args:
            codes: 要订阅的股票代码列表
        """
        with self._lock:
            self._subscribed_codes.update(codes)
    
    def unsubscribe(self, codes: list[str]) -> None:
        """Unsubscribe from specific stock codes."""
        with self._lock:
            self._subscribed_codes.difference_update(codes)
    
    def get_subscriptions(self) -> list[str]:
        """Get currently subscribed stock codes."""
        with self._lock:
            return list(self._subscribed_codes)
    
    def start(self) -> None:
        """Start the background polling thread."""
        if self._running:
            return
        
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
    
    def stop(self) -> None:
        """Stop the background polling thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5.0)
            self._thread = None
    
    def _is_market_hours(self) -> bool:
        """Check if currently in market trading hours."""
        now = datetime.now()
        weekday = now.weekday()
        
        # 周末不交易
        if weekday >= 5:
            return False
        
        hour = now.hour
        minute = now.minute
        time_val = hour * 100 + minute
        
        # A股交易时间：9:30-11:30, 13:00-15:00
        morning_session = 930 <= time_val <= 1130
        afternoon_session = 1300 <= time_val <= 1500
        
        return morning_session or afternoon_session
    
    def _poll_loop(self) -> None:
        """Main polling loop running in background thread."""
        # 初始化全市场股票列表
        try:
            stocks = get_all_stocks(max_age_seconds=300)
            self._all_codes = [s.code for s in stocks]
        except Exception:
            self._all_codes = []
        
        while self._running:
            try:
                # 检查是否在交易时段
                if self.market_hours_only and not self._is_market_hours():
                    time.sleep(60)  # 非交易时段，每分钟检查一次
                    continue
                
                # 获取全市场快照
                self._publish_market_snapshot()
                
                # 获取订阅的股票详细数据
                if self._subscribed_codes:
                    self._publish_subscribed_quotes()
                
            except Exception as exc:
                self._notify("error", {"message": str(exc)})
            
            time.sleep(self.poll_interval)
    
    def _publish_market_snapshot(self) -> None:
        """Fetch and publish market-wide snapshot."""
        try:
            stocks = get_all_stocks(max_age_seconds=10)
            
            # 计算大盘统计
            total_stocks = len(stocks)
            up_count = sum(1 for s in stocks if s.change_percent and s.change_percent > 0)
            down_count = sum(1 for s in stocks if s.change_percent and s.change_percent < 0)
            flat_count = total_stocks - up_count - down_count
            
            # 涨跌停统计
            limit_up = sum(1 for s in stocks if s.change_percent and s.change_percent >= 9.5)
            limit_down = sum(1 for s in stocks if s.change_percent and s.change_percent <= -9.5)
            
            snapshot = {
                "timestamp": datetime.now().isoformat(),
                "total_stocks": total_stocks,
                "up_count": up_count,
                "down_count": down_count,
                "flat_count": flat_count,
                "limit_up": limit_up,
                "limit_down": limit_down,
                "top_gainers": [
                    {"code": s.code, "name": s.name, "change_percent": s.change_percent}
                    for s in sorted(stocks, key=lambda x: x.change_percent or 0, reverse=True)[:10]
                    if s.change_percent and s.change_percent > 0
                ],
                "top_losers": [
                    {"code": s.code, "name": s.name, "change_percent": s.change_percent}
                    for s in sorted(stocks, key=lambda x: x.change_percent or 0)[:10]
                    if s.change_percent and s.change_percent < 0
                ],
            }
            
            self._notify("market_snapshot", snapshot)
            
        except Exception as exc:
            self._notify("error", {"message": f"Failed to fetch market snapshot: {exc}"})
    
    def _publish_subscribed_quotes(self) -> None:
        """Fetch and publish quotes for subscribed stocks."""
        quotes: list[dict] = []
        
        for code in list(self._subscribed_codes):
            try:
                quote = get_stock_quote(code, max_age_seconds=5)
                if quote:
                    quote_dict = {
                        "code": quote.code,
                        "name": quote.name,
                        "price": quote.last_price,
                        "change": quote.change,
                        "change_percent": quote.change_percent,
                        "volume": quote.volume,
                        "amount": quote.amount,
                        "high": quote.high_price,
                        "low": quote.low_price,
                        "open": quote.open_price,
                        "prev_close": quote.prev_close,
                        "turnover_rate": quote.turnover_rate,
                        "market_value": quote.total_market_value,
                        "timestamp": quote.timestamp,
                    }
                    quotes.append(quote_dict)
            except Exception:
                continue
        
        if quotes:
            self._notify("quotes_update", {"quotes": quotes})
    
    def _notify(self, event_type: str, data: dict) -> None:
        """Notify all registered callbacks."""
        with self._lock:
            callbacks = self._callbacks.copy()
        
        for callback in callbacks:
            try:
                callback(event_type, data)
            except Exception:
                pass  # 忽略回调错误，避免影响其他客户端


# 全局数据发布器实例
_data_publisher: Optional[DataPublisher] = None


def get_data_publisher() -> DataPublisher:
    """Get or create the global data publisher instance."""
    global _data_publisher
    if _data_publisher is None:
        _data_publisher = DataPublisher()
    return _data_publisher
