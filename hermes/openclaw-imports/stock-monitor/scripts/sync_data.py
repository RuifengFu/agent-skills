#!/usr/bin/env python3
"""Data synchronization tool - migrate cache data to database and sync history."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

# Add parent directory to path
scripts_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(scripts_dir))

from data_fetcher import get_all_stocks, get_stock_history, _normalize_code
from db_storage import (
    init_database,
    save_stock_history,
    save_stock_snapshots,
    StockHistoryRecord,
    StockSnapshot,
    get_latest_history_date,
    get_database_stats,
    cleanup_old_snapshots,
)


def sync_stock_list_to_db() -> int:
    """Sync current stock list and save snapshot to database."""
    print("📊 Fetching stock list...")
    stocks = get_all_stocks(max_age_seconds=60)

    snapshots = []
    for stock in stocks:
        snapshot = StockSnapshot(
            code=stock.code,
            name=stock.name,
            market=stock.market,
            last_price=stock.last_price,
            open_price=None,
            high_price=None,
            low_price=None,
            prev_close=None,
            change=None,
            change_percent=stock.change_percent,
            volume=None,
            amount=None,
            turnover_rate=stock.turnover_rate,
            snapshot_time=datetime.now().isoformat(timespec="seconds"),
        )
        snapshots.append(snapshot)

    print(f"💾 Saving {len(snapshots)} stock snapshots to database...")
    count = save_stock_snapshots(snapshots)
    print(f"✅ Saved {count} snapshots")
    return count


def sync_history_for_stock(code: str, days: int = 365) -> int:
    """Sync historical data for a single stock."""
    normalized_code = _normalize_code(code)

    # Check latest date in database
    latest_date = get_latest_history_date(normalized_code)

    if latest_date:
        # Calculate days needed
        latest = datetime.strptime(latest_date, "%Y-%m-%d").date()
        today = date.today()
        days_needed = (today - latest).days + 7  # Add buffer
        if days_needed <= 0:
            print(f"  ⏭️  {normalized_code}: already up to date (latest: {latest_date})")
            return 0
        days_to_fetch = min(days_needed, days)
        print(f"  🔄 {normalized_code}: fetching last {days_to_fetch} days (db has until {latest_date})")
    else:
        days_to_fetch = days
        print(f"  🔄 {normalized_code}: fetching {days_to_fetch} days history")

    try:
        df = get_stock_history(normalized_code, days=days_to_fetch, max_age_seconds=0)
        if df.empty:
            print(f"  ⚠️  {normalized_code}: no data returned")
            return 0

        records = []
        for _, row in df.iterrows():
            date_val = row.get("date")
            if pd.isna(date_val):
                continue
            if hasattr(date_val, "strftime"):
                date_str = date_val.strftime("%Y-%m-%d")
            else:
                date_str = str(date_val)[:10]

            record = StockHistoryRecord(
                code=normalized_code,
                date=date_str,
                open_price=float(row["open"]) if pd.notna(row.get("open")) else None,
                high_price=float(row["high"]) if pd.notna(row.get("high")) else None,
                low_price=float(row["low"]) if pd.notna(row.get("low")) else None,
                close_price=float(row["close"]) if pd.notna(row.get("close")) else None,
                volume=float(row["volume"]) if pd.notna(row.get("volume")) else None,
                amount=float(row["amount"]) if pd.notna(row.get("amount")) else None,
                change_percent=float(row["change_percent"]) if pd.notna(row.get("change_percent")) else None,
                turnover_rate=float(row["turnover_rate"]) if pd.notna(row.get("turnover_rate")) else None,
            )
            records.append(record)

        count = save_stock_history(records)
        print(f"  ✅ {normalized_code}: saved {count} records")
        return count

    except Exception as exc:
        print(f"  ❌ {normalized_code}: error - {exc}")
        return 0


def sync_all_history(top_n: Optional[int] = None, days: int = 365) -> int:
    """Sync historical data for all stocks or top N stocks."""
    print("📊 Fetching stock list...")
    stocks = get_all_stocks(max_age_seconds=300)

    if top_n:
        # Sort by market cap if available, otherwise take first N
        stocks_with_cap = [s for s in stocks if s.total_market_value is not None]
        if stocks_with_cap:
            stocks_with_cap.sort(key=lambda s: s.total_market_value or 0, reverse=True)
            target_stocks = stocks_with_cap[:top_n]
        else:
            target_stocks = stocks[:top_n]
        print(f"🎯 Selected top {len(target_stocks)} stocks by market cap")
    else:
        target_stocks = stocks
        print(f"🎯 Syncing all {len(target_stocks)} stocks")

    total_records = 0
    success_count = 0

    for i, stock in enumerate(target_stocks, 1):
        print(f"\n[{i}/{len(target_stocks)}] ", end="")
        count = sync_history_for_stock(stock.code, days=days)
        if count > 0:
            total_records += count
            success_count += 1

    print(f"\n{'='*50}")
    print(f"📈 Summary: {success_count} stocks synced, {total_records} total records")
    return total_records


def incremental_sync(days: int = 7) -> int:
    """Perform incremental sync for recently active stocks."""
    print("🔄 Starting incremental sync...")

    # Get stocks with recent snapshots
    from db_storage import get_connection
    conn = get_connection()
    cutoff_time = (datetime.now() - timedelta(days=3)).isoformat()
    cursor = conn.execute(
        "SELECT DISTINCT code FROM stock_snapshots WHERE snapshot_time > ?",
        (cutoff_time,),
    )
    recent_codes = [row["code"] for row in cursor.fetchall()]

    if not recent_codes:
        print("⚠️  No recent stock activity found, syncing top 100 stocks")
        return sync_all_history(top_n=100, days=days)

    print(f"🎯 Found {len(recent_codes)} recently active stocks")

    total_records = 0
    for i, code in enumerate(recent_codes, 1):
        print(f"\n[{i}/{len(recent_codes)}] ", end="")
        count = sync_history_for_stock(code, days=days)
        total_records += count

    print(f"\n{'='*50}")
    print(f"📈 Incremental sync: {total_records} records updated")
    return total_records


def show_stats() -> None:
    """Display database statistics."""
    stats = get_database_stats()

    print("📊 Database Statistics")
    print("=" * 40)
    print(f"Database file size: {stats['db_size_mb']:.2f} MB")
    print(f"Stock history records: {stats['stock_history_count']:,}")
    print(f"Stock snapshots: {stats['stock_snapshots_count']:,}")
    print(f"Market index snapshots: {stats['market_index_snapshots_count']:,}")
    print(f"Backtest results: {stats['backtest_results_count']:,}")

    if stats['history_date_range']['min']:
        print(f"\nHistory date range:")
        print(f"  From: {stats['history_date_range']['min']}")
        print(f"  To:   {stats['history_date_range']['max']}")


def cleanup_data(snapshots_days: int = 7) -> None:
    """Clean up old data to manage database size."""
    print("🧹 Cleaning up old data...")

    deleted_snapshots = cleanup_old_snapshots(days_to_keep=snapshots_days)
    print(f"  Deleted {deleted_snapshots} old snapshots (>{snapshots_days} days)")

    # Vacuum to reclaim space
    from db_storage import get_connection
    conn = get_connection()
    conn.execute("VACUUM")
    conn.commit()
    print("  Database vacuumed")


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Stock monitor database synchronization tool"
    )
    parser.add_argument(
        "action",
        choices=["snapshot", "history", "incremental", "stats", "cleanup", "full"],
        help="Action to perform",
    )
    parser.add_argument(
        "--top",
        type=int,
        metavar="N",
        help="Sync only top N stocks by market cap",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=365,
        help="Number of days of history to sync (default: 365)",
    )
    parser.add_argument(
        "--code",
        type=str,
        help="Sync specific stock code only",
    )

    args = parser.parse_args()

    # Initialize database
    init_database()

    if args.action == "snapshot":
        sync_stock_list_to_db()

    elif args.action == "history":
        if args.code:
            count = sync_history_for_stock(args.code, days=args.days)
            print(f"\nTotal records: {count}")
        else:
            sync_all_history(top_n=args.top, days=args.days)

    elif args.action == "incremental":
        incremental_sync(days=args.days)

    elif args.action == "stats":
        show_stats()

    elif args.action == "cleanup":
        cleanup_data(snapshots_days=7)
        show_stats()

    elif args.action == "full":
        print("🚀 Full sync: snapshot + history")
        sync_stock_list_to_db()
        print()
        sync_all_history(top_n=args.top, days=args.days)

    return 0


if __name__ == "__main__":
    sys.exit(main())
