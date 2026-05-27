"""Background scheduler for alert evaluation and notification dispatch."""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from typing import Optional

import pandas as pd

from alert_engine import AlertEngine, get_alert_engine
from notifier import get_notifier, NotificationManager


# ---- Scheduler state ---------------------------------------------------

_scheduler_thread: Optional[threading.Thread] = None
_stop_event = threading.Event()
_check_interval = int(os.getenv("ALERT_CHECK_INTERVAL", "300"))  # default 5 min


def _fetch_history_for_codes(codes: list[str], days: int = 90) -> dict[str, pd.DataFrame]:
    """Fetch historical data for a list of stock codes.
    
    Uses whichever data source is available (DB cache first, then live).
    """
    # Avoid circular imports; do imports here
    try:
        from async_data_fetcher import get_stock_history_cached
        from db_adapter import get_stock_history
    except ImportError:
        return {}
    
    result: dict[str, pd.DataFrame] = {}
    for code in codes:
        try:
            # Try DB first (fast)
            df = get_stock_history(code, days=days, prefer_db=True)
            if df.empty:
                df = get_stock_history_cached(code, days=days)
            if not df.empty:
                result[code] = df
        except Exception:
            continue
    return result


def _fetch_latest_indicators(codes: list[str]) -> dict[str, dict]:
    """Fetch latest analysis result (snapshot + indicators) for each code."""
    try:
        from analyzer import analyze_stock
        from async_data_fetcher import get_stock_quote_cached
    except ImportError:
        return {}
    
    result: dict[str, dict] = {}
    for code in codes:
        try:
            # Get historical data for indicator computation
            history = _fetch_history_for_codes([code]).get(code)
            if history is None or history.empty:
                continue
            
            from indicators import latest_indicator_snapshot, calculate_indicators
            ind_df = calculate_indicators(history)
            snapshot = latest_indicator_snapshot(history)
            if snapshot is None:
                continue
            
            # Get quote for price/change
            quote = get_stock_quote_cached(code, max_age_seconds=60)
            
            result[code] = {
                "close": snapshot.close,
                "change_percent": quote.change_percent if quote else None,
                "ma5": snapshot.ma5,
                "ma10": snapshot.ma10,
                "ma20": snapshot.ma20,
                "ma60": snapshot.ma60,
                "rsi14": snapshot.rsi14,
                "k": snapshot.k,
                "d": snapshot.d,
                "j": snapshot.j,
                "macd_dif": snapshot.macd_dif,
                "macd_dea": snapshot.macd_dea,
                "macd_hist": snapshot.macd_hist,
                "volume_ratio": snapshot.volume_ratio,
                "boll_upper": snapshot.boll_upper,
                "boll_middle": snapshot.boll_middle,
                "boll_lower": snapshot.boll_lower,
                "code": code,
                "name": quote.name if quote else "",
            }
        except Exception:
            continue
    return result


def _build_notification_text(fired_alerts: list) -> tuple[str, str]:
    """Build email body text and summary from fired alerts."""
    if not fired_alerts:
        return "", ""
    
    lines = []
    for a in fired_alerts:
        lines.append(f"- {a.message}")
    
    body = f"""股票预警通知
时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

触发预警 {len(fired_alerts)} 条:

"""
    body += "\n".join(lines)
    body += f"""

---
由 Stock Monitor 预警系统自动发送
"""
    
    subject = f"【预警】{len(fired_alerts)} 条股票预警触发 ({datetime.now().strftime('%m-%d %H:%M')})"
    return subject, body


def _run_alert_check() -> None:
    """Execute one round of alert evaluation and notification dispatch."""
    engine = get_alert_engine()
    notifier = get_notifier()
    
    try:
        # Get all rules and extract unique stock codes
        rules = engine.list_rules()
        if not rules:
            return
        
        codes = list({r.code for r in rules if r.enabled})
        if not codes:
            return
        
        # Fetch data for all monitored stocks
        history_map = _fetch_history_for_codes(codes)
        snapshot_map = _fetch_latest_indicators(codes)
        
        # Evaluate all rules
        fired = engine.evaluate_all_rules(snapshot_map, history_map)
        
        if not fired:
            return
        
        # Save to history
        for alert in fired:
            engine.add_to_history(alert)
        
        # Send notification
        subject, body = _build_notification_text(fired)
        if subject and body:
            result = notifier.send(
                subject=subject,
                body=body,
                html=False,
            )
            print(f"[AlertScheduler] Sent notification: {result.message}")
        
        print(f"[AlertScheduler] {len(fired)} alert(s) triggered")
        
    except Exception as exc:
        print(f"[AlertScheduler] Error during check: {exc}")


def _scheduler_loop() -> None:
    """Main scheduler loop running in background thread."""
    print(f"[AlertScheduler] Started (check interval: {_check_interval}s)")
    while not _stop_event.is_set():
        _stop_event.wait(_check_interval)
        if _stop_event.is_set():
            break
        _run_alert_check()
    print("[AlertScheduler] Stopped")


def start_scheduler(interval_seconds: Optional[int] = None) -> None:
    """Start the background alert scheduler."""
    global _scheduler_thread, _stop_event, _check_interval
    
    if interval_seconds is not None:
        _check_interval = interval_seconds
    
    if _scheduler_thread is not None and _scheduler_thread.is_alive():
        print("[AlertScheduler] Already running")
        return
    
    _stop_event = threading.Event()
    _scheduler_thread = threading.Thread(target=_scheduler_loop, daemon=True)
    _scheduler_thread.start()
    print(f"[AlertScheduler] Background scheduler started (interval={_check_interval}s)")


def stop_scheduler() -> None:
    """Stop the background alert scheduler."""
    global _scheduler_thread, _stop_event
    if _scheduler_thread is None:
        return
    _stop_event.set()
    _scheduler_thread.join(timeout=10)
    _scheduler_thread = None
    print("[AlertScheduler] Stopped")


def trigger_check_now() -> int:
    """Manually trigger an alert check (for API endpoint). Returns number of alerts fired."""
    engine = get_alert_engine()
    rules = engine.list_rules()
    if not rules:
        return 0
    
    codes = list({r.code for r in rules if r.enabled})
    if not codes:
        return 0
    
    history_map = _fetch_history_for_codes(codes)
    snapshot_map = _fetch_latest_indicators(codes)
    fired = engine.evaluate_all_rules(snapshot_map, history_map)
    
    for alert in fired:
        engine.add_to_history(alert)
    
    # Send notification
    if fired:
        subject, body = _build_notification_text(fired)
        notifier = get_notifier()
        notifier.send(subject=subject, body=body, html=False)
    
    return len(fired)
