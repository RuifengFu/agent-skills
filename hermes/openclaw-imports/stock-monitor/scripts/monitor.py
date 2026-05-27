#!/usr/bin/env python3
"""Stock monitoring script with automatic screening and notifications.

This script runs stock screening periodically and sends notifications
when matching stocks are found.

Usage:
    # Run once (for cron jobs)
    python monitor.py --once
    
    # Run with specific filters
    python monitor.py --oversold --scan-limit 500 --notify
    
    # Run continuously with interval
    python monitor.py --interval 300  # 5 minutes
    
    # Test notification channels
    python monitor.py --test-notify

Environment Variables:
    EMAIL_SMTP_SERVER: SMTP server for email
    EMAIL_SMTP_PORT: SMTP port
    EMAIL_USER: Email username
    EMAIL_PASSWORD: Email password
    EMAIL_TO: Comma-separated recipients
    DINGTALK_WEBHOOK: DingTalk webhook URL
    DINGTALK_SECRET: DingTalk webhook secret
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime
from typing import Any, Optional

from analyzer import ScreenFilters, analyze_stock, screen_stock
from data_fetcher import get_all_stocks, get_stock_history
from notifier import NotificationManager, get_notifier


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Stock Monitor - Automatic screening with notifications"
    )
    
    # Filter options
    parser.add_argument(
        "--oversold", action="store_true", help="Screen for oversold stocks (RSI < 30)"
    )
    parser.add_argument(
        "--overbought", action="store_true", help="Screen for overbought stocks (RSI > 70)"
    )
    parser.add_argument(
        "--golden-cross", action="store_true", help="Screen for golden cross signals"
    )
    parser.add_argument(
        "--death-cross", action="store_true", help="Screen for death cross signals"
    )
    parser.add_argument(
        "--breakout", action="store_true", help="Screen for breakout signals"
    )
    parser.add_argument(
        "--breakdown", action="store_true", help="Screen for breakdown signals"
    )
    parser.add_argument(
        "--volume-spike",
        type=float,
        metavar="RATIO",
        help="Volume spike threshold (default: 1.5)",
    )
    
    # Scan options
    parser.add_argument(
        "--scan-limit",
        type=int,
        default=200,
        help="Maximum number of stocks to scan (default: 200)",
    )
    parser.add_argument(
        "--min-score",
        type=int,
        default=1,
        help="Minimum analysis score to include (default: 1)",
    )
    
    # Notification options
    parser.add_argument(
        "--notify", action="store_true", help="Send notifications for matched stocks"
    )
    parser.add_argument(
        "--test-notify", action="store_true", help="Test notification channels"
    )
    parser.add_argument(
        "--notify-email", action="store_true", help="Use email notifications"
    )
    parser.add_argument(
        "--notify-dingtalk", action="store_true", help="Use DingTalk notifications"
    )
    
    # Execution options
    parser.add_argument(
        "--once", action="store_true", help="Run once and exit (for cron jobs)"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=300,
        help="Scan interval in seconds for continuous mode (default: 300 = 5 min)",
    )
    parser.add_argument(
        "--market-hours-only",
        action="store_true",
        help="Only run during market hours (9:30-11:30, 13:00-15:00 on weekdays)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without sending actual notifications"
    )
    
    # Output options
    parser.add_argument(
        "--verbose", "-v", action="store_true", help="Verbose output"
    )
    parser.add_argument(
        "--json", action="store_true", help="Output results as JSON"
    )
    
    return parser.parse_args()


def is_market_hours() -> bool:
    """Check if currently within A-share market hours."""
    now = datetime.now()
    
    # Weekdays only
    if now.weekday() >= 5:  # Saturday = 5, Sunday = 6
        return False
    
    hour = now.hour
    minute = now.minute
    time_val = hour * 100 + minute
    
    # Morning session: 09:30 - 11:30
    # Afternoon session: 13:00 - 15:00
    return (930 <= time_val <= 1130) or (1300 <= time_val <= 1500)


def build_filters(args: argparse.Namespace) -> ScreenFilters:
    """Build ScreenFilters from command line arguments."""
    # If no specific filters are set, default to oversold
    has_any_filter = any([
        args.oversold,
        args.overbought,
        args.golden_cross,
        args.death_cross,
        args.breakout,
        args.breakdown,
        args.volume_spike is not None,
    ])
    
    return ScreenFilters(
        golden_cross=args.golden_cross,
        death_cross=args.death_cross,
        oversold=args.oversold or not has_any_filter,  # Default to oversold
        overbought=args.overbought,
        volume_spike=args.volume_spike is not None,
        breakout=args.breakout,
        breakdown=args.breakdown,
        volume_ratio_threshold=args.volume_spike or 1.5,
    )


def get_active_filter_names(filters: ScreenFilters) -> list[str]:
    """Get human-readable names of active filters."""
    names = []
    if filters.oversold:
        names.append("超卖")
    if filters.overbought:
        names.append("超买")
    if filters.golden_cross:
        names.append("金叉")
    if filters.death_cross:
        names.append("死叉")
    if filters.breakout:
        names.append("突破")
    if filters.breakdown:
        names.append("跌破")
    if filters.volume_spike:
        names.append(f"放量(>{filters.volume_ratio_threshold})")
    return names


def run_screening(
    filters: ScreenFilters,
    scan_limit: int,
    min_score: int,
    verbose: bool = False,
) -> list[dict[str, Any]]:
    """Run stock screening with specified filters."""
    stocks = get_all_stocks()
    matched: list[dict[str, Any]] = []
    
    filter_names = get_active_filter_names(filters)
    if verbose:
        print(f"Running screening with filters: {', '.join(filter_names)}")
        print(f"Scanning up to {scan_limit} stocks...")
    
    scanned = 0
    for stock in stocks[:scan_limit]:
        scanned += 1
        
        try:
            history_df = get_stock_history(stock.code, days=120)
            if history_df.empty:
                continue
            
            if not screen_stock(history_df, filters=filters):
                continue
            
            analysis = analyze_stock(stock.code, history_df, name=stock.name)
            
            # Filter by minimum score
            if analysis.score < min_score:
                continue
            
            matched.append({
                "stock": {
                    "code": stock.code,
                    "name": stock.name,
                    "market": stock.market,
                    "last_price": stock.last_price,
                    "change_percent": stock.change_percent,
                },
                "analysis": {
                    "recommendation": analysis.recommendation,
                    "score": analysis.score,
                    "latest_close": analysis.latest_close,
                    "signals": [
                        {
                            "category": s.category,
                            "action": s.action,
                            "description": s.description,
                            "score": s.score,
                        }
                        for s in analysis.signals
                    ],
                    "indicators": analysis.indicators,
                },
            })
            
            if verbose:
                print(f"  ✓ Match: {stock.code} {stock.name} (score: {analysis.score})")
                
        except Exception as exc:
            if verbose:
                print(f"  ✗ Error scanning {stock.code}: {exc}")
            continue
    
    if verbose:
        print(f"Scanned {scanned} stocks, found {len(matched)} matches")
    
    # Sort by score descending
    matched.sort(key=lambda x: x["analysis"]["score"], reverse=True)
    return matched


def test_notifications(notifier: NotificationManager) -> None:
    """Test notification channels."""
    print("Testing notification channels...")
    
    test_stocks = [
        {
            "stock": {"code": "000001", "name": "平安银行", "market": "SZSE"},
            "analysis": {
                "recommendation": "buy",
                "score": 3,
                "signals": [
                    {
                        "category": "oscillator",
                        "action": "buy",
                        "description": "RSI14=25.50, oversold zone.",
                        "score": 1,
                    }
                ],
            },
        },
        {
            "stock": {"code": "600519", "name": "贵州茅台", "market": "SSE"},
            "analysis": {
                "recommendation": "strong_buy",
                "score": 5,
                "signals": [
                    {
                        "category": "trend",
                        "action": "buy",
                        "description": "Golden cross detected",
                        "score": 2,
                    }
                ],
            },
        },
    ]
    
    results = notifier.send_stock_alert(
        test_stocks,
        alert_type="oversold",
        market_summary="这是测试消息，用于验证通知渠道配置是否正确。",
    )
    
    for result in results:
        status = "✓" if result.success else "✗"
        print(f"  {status} {result.channel}: {result.message}")
        if result.error:
            print(f"    Error: {result.error}")


def main() -> int:
    """Main entry point."""
    args = parse_args()
    
    # Initialize notifier
    notifier = get_notifier()
    
    # Test notifications if requested
    if args.test_notify:
        test_notifications(notifier)
        return 0
    
    # Build filters
    filters = build_filters(args)
    
    # Determine notification channels
    notify_channels: list[str] = []
    if args.notify:
        if args.notify_email:
            notify_channels.append("email")
        if args.notify_dingtalk:
            notify_channels.append("dingtalk")
        if not notify_channels:
            # Use all available channels
            notify_channels = ["email", "dingtalk"]
    
    # Check market hours if requested
    if args.market_hours_only and not is_market_hours():
        if args.verbose:
            print("Outside market hours, skipping scan")
        return 0
    
    # Run screening
    if args.verbose:
        print(f"[{datetime.now().isoformat()}] Starting stock screening...")
    
    try:
        results = run_screening(
            filters=filters,
            scan_limit=args.scan_limit,
            min_score=args.min_score,
            verbose=args.verbose,
        )
    except Exception as exc:
        print(f"Error during screening: {exc}", file=sys.stderr)
        return 1
    
    # Output results
    if args.json:
        import json
        print(json.dumps({
            "timestamp": datetime.now().isoformat(),
            "filters": {
                "oversold": filters.oversold,
                "overbought": filters.overbought,
                "golden_cross": filters.golden_cross,
                "death_cross": filters.death_cross,
                "breakout": filters.breakout,
                "breakdown": filters.breakdown,
                "volume_spike": filters.volume_spike,
                "volume_ratio_threshold": filters.volume_ratio_threshold,
            },
            "matched": len(results),
            "stocks": results,
        }, ensure_ascii=False, indent=2))
    else:
        filter_names = get_active_filter_names(filters)
        print(f"[{datetime.now().isoformat()}] Screening complete: {len(results)} matches")
        print(f"  Filters: {', '.join(filter_names)}")
        
        for item in results[:10]:  # Show top 10
            stock = item["stock"]
            analysis = item["analysis"]
            print(f"  {stock['code']} {stock['name']}: {analysis['recommendation']} (score: {analysis['score']})")
        
        if len(results) > 10:
            print(f"  ... and {len(results) - 10} more")
    
    # Send notifications if enabled and matches found
    if args.notify and results and not args.dry_run:
        alert_type = "oversold"
        if filters.overbought:
            alert_type = "overbought"
        elif filters.golden_cross:
            alert_type = "golden_cross"
        elif filters.death_cross:
            alert_type = "death_cross"
        elif filters.breakout:
            alert_type = "breakout"
        elif filters.breakdown:
            alert_type = "breakdown"
        
        if args.verbose:
            print("Sending notifications...")
        
        notify_results = notifier.send_stock_alert(
            stocks=results,
            alert_type=alert_type,
        )
        
        for result in notify_results:
            if args.verbose:
                status = "✓" if result.success else "✗"
                print(f"  {status} {result.channel}: {result.message}")
                if result.error:
                    print(f"    Error: {result.error}")
    
    return 0


def run_continuous(args: argparse.Namespace) -> int:
    """Run in continuous mode with interval."""
    print(f"Starting continuous monitoring (interval: {args.interval}s)...")
    print("Press Ctrl+C to stop")
    
    try:
        while True:
            if args.market_hours_only and not is_market_hours():
                if args.verbose:
                    print("Outside market hours, waiting...")
                time.sleep(60)
                continue
            
            exit_code = main()
            
            if args.once:
                return exit_code
            
            time.sleep(args.interval)
            
    except KeyboardInterrupt:
        print("\nMonitoring stopped")
        return 0


if __name__ == "__main__":
    args = parse_args()
    
    if args.once:
        sys.exit(main())
    else:
        sys.exit(run_continuous(args))
