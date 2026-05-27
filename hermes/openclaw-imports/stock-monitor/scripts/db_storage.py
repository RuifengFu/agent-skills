"""Database persistence layer for stock monitoring system.

Provides SQLite-based persistent storage for historical data, real-time snapshots,
and backtesting data accumulation.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional
import json
import threading

# Database path
DB_DIR = Path(__file__).resolve().parent.parent / ".data"
DB_PATH = DB_DIR / "stock_monitor.db"

# Thread-local storage for connections
_local = threading.local()


@dataclass
class StockHistoryRecord:
    """Historical daily K-line record."""

    code: str
    date: str  # YYYY-MM-DD
    open_price: Optional[float]
    high_price: Optional[float]
    low_price: Optional[float]
    close_price: Optional[float]
    volume: Optional[float]
    amount: Optional[float]
    change_percent: Optional[float]
    turnover_rate: Optional[float]
    created_at: Optional[str] = None


@dataclass
class StockSnapshot:
    """Real-time quote snapshot record."""

    code: str
    name: str
    market: str
    last_price: Optional[float]
    open_price: Optional[float]
    high_price: Optional[float]
    low_price: Optional[float]
    prev_close: Optional[float]
    change: Optional[float]
    change_percent: Optional[float]
    volume: Optional[float]
    amount: Optional[float]
    turnover_rate: Optional[float]
    snapshot_time: str  # ISO format
    created_at: Optional[str] = None


@dataclass
class MarketIndexSnapshot:
    """Market index snapshot (e.g., 上证指数, 深证成指)."""

    index_code: str  # sh000001, sz399001, etc.
    index_name: str
    last_price: Optional[float]
    change_percent: Optional[float]
    volume: Optional[float]
    amount: Optional[float]
    snapshot_time: str
    created_at: Optional[str] = None


def get_connection() -> sqlite3.Connection:
    """Get thread-local database connection."""
    if not hasattr(_local, "conn") or _local.conn is None:
        DB_DIR.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(DB_PATH)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA foreign_keys = ON")
        _local.conn.execute("PRAGMA journal_mode = WAL")
    return _local.conn


def init_database() -> None:
    """Initialize database schema."""
    conn = get_connection()

    # Stock historical data table
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            date TEXT NOT NULL,
            open_price REAL,
            high_price REAL,
            low_price REAL,
            close_price REAL,
            volume REAL,
            amount REAL,
            change_percent REAL,
            turnover_rate REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(code, date)
        )
        """
    )

    # Stock real-time snapshots table
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            code TEXT NOT NULL,
            name TEXT,
            market TEXT,
            last_price REAL,
            open_price REAL,
            high_price REAL,
            low_price REAL,
            prev_close REAL,
            change REAL,
            change_percent REAL,
            volume REAL,
            amount REAL,
            turnover_rate REAL,
            snapshot_time TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Market index snapshots table
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS market_index_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            index_code TEXT NOT NULL,
            index_name TEXT,
            last_price REAL,
            change_percent REAL,
            volume REAL,
            amount REAL,
            snapshot_time TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Stock basic info cache table
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS stock_basic_info (
            code TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            market TEXT,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Backtest results table
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS backtest_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            strategy_name TEXT NOT NULL,
            stock_code TEXT,
            params TEXT,  -- JSON string
            start_date TEXT,
            end_date TEXT,
            total_return REAL,
            annualized_return REAL,
            sharpe_ratio REAL,
            max_drawdown REAL,
            win_rate REAL,
            total_trades INTEGER,
            result_data TEXT,  -- JSON string
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Create indexes for performance
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_history_code_date ON stock_history(code, date)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_snapshots_code_time ON stock_snapshots(code, snapshot_time)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_snapshots_time ON stock_snapshots(snapshot_time)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_market_index_time ON market_index_snapshots(index_code, snapshot_time)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_backtest_strategy ON backtest_results(strategy_name, created_at)"
    )

    conn.commit()


def close_connection() -> None:
    """Close thread-local database connection."""
    if hasattr(_local, "conn") and _local.conn is not None:
        _local.conn.close()
        _local.conn = None


# ============================================================================
# Stock History Operations
# ============================================================================


def save_stock_history(records: list[StockHistoryRecord]) -> int:
    """Save historical data records. Returns number of records inserted."""
    if not records:
        return 0

    conn = get_connection()
    cursor = conn.cursor()
    inserted = 0

    for record in records:
        try:
            cursor.execute(
                """
                INSERT OR REPLACE INTO stock_history
                (code, date, open_price, high_price, low_price, close_price,
                 volume, amount, change_percent, turnover_rate)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.code,
                    record.date,
                    record.open_price,
                    record.high_price,
                    record.low_price,
                    record.close_price,
                    record.volume,
                    record.amount,
                    record.change_percent,
                    record.turnover_rate,
                ),
            )
            inserted += 1
        except sqlite3.Error:
            continue

    conn.commit()
    return inserted


def get_stock_history_from_db(
    code: str, start_date: Optional[str] = None, end_date: Optional[str] = None, limit: int = 1000
) -> list[StockHistoryRecord]:
    """Get historical data from database."""
    conn = get_connection()
    query = "SELECT * FROM stock_history WHERE code = ?"
    params: list[Any] = [code]

    if start_date:
        query += " AND date >= ?"
        params.append(start_date)
    if end_date:
        query += " AND date <= ?"
        params.append(end_date)

    query += " ORDER BY date DESC LIMIT ?"
    params.append(limit)

    cursor = conn.execute(query, params)
    rows = cursor.fetchall()

    records = []
    for row in rows:
        records.append(
            StockHistoryRecord(
                code=row["code"],
                date=row["date"],
                open_price=row["open_price"],
                high_price=row["high_price"],
                low_price=row["low_price"],
                close_price=row["close_price"],
                volume=row["volume"],
                amount=row["amount"],
                change_percent=row["change_percent"],
                turnover_rate=row["turnover_rate"],
                created_at=row["created_at"],
            )
        )

    return records


def get_latest_history_date(code: str) -> Optional[str]:
    """Get the latest available history date for a stock."""
    conn = get_connection()
    cursor = conn.execute(
        "SELECT MAX(date) as latest_date FROM stock_history WHERE code = ?",
        (code,),
    )
    row = cursor.fetchone()
    return row["latest_date"] if row else None


def get_stocks_with_history(days: int = 30) -> list[str]:
    """Get list of stocks that have history data within specified days."""
    conn = get_connection()
    cutoff_date = (date.today() - timedelta(days=days)).isoformat()
    cursor = conn.execute(
        "SELECT DISTINCT code FROM stock_history WHERE date >= ?",
        (cutoff_date,),
    )
    return [row["code"] for row in cursor.fetchall()]


# ============================================================================
# Stock Snapshot Operations
# ============================================================================


def save_stock_snapshot(snapshot: StockSnapshot) -> bool:
    """Save a real-time snapshot."""
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO stock_snapshots
            (code, name, market, last_price, open_price, high_price, low_price,
             prev_close, change, change_percent, volume, amount, turnover_rate, snapshot_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot.code,
                snapshot.name,
                snapshot.market,
                snapshot.last_price,
                snapshot.open_price,
                snapshot.high_price,
                snapshot.low_price,
                snapshot.prev_close,
                snapshot.change,
                snapshot.change_percent,
                snapshot.volume,
                snapshot.amount,
                snapshot.turnover_rate,
                snapshot.snapshot_time,
            ),
        )
        conn.commit()
        return True
    except sqlite3.Error:
        return False


def save_stock_snapshots(snapshots: list[StockSnapshot]) -> int:
    """Save multiple snapshots. Returns number of records inserted."""
    if not snapshots:
        return 0

    conn = get_connection()
    cursor = conn.cursor()
    inserted = 0

    for snapshot in snapshots:
        try:
            cursor.execute(
                """
                INSERT INTO stock_snapshots
                (code, name, market, last_price, open_price, high_price, low_price,
                 prev_close, change, change_percent, volume, amount, turnover_rate, snapshot_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.code,
                    snapshot.name,
                    snapshot.market,
                    snapshot.last_price,
                    snapshot.open_price,
                    snapshot.high_price,
                    snapshot.low_price,
                    snapshot.prev_close,
                    snapshot.change,
                    snapshot.change_percent,
                    snapshot.volume,
                    snapshot.amount,
                    snapshot.turnover_rate,
                    snapshot.snapshot_time,
                ),
            )
            inserted += 1
        except sqlite3.Error:
            continue

    conn.commit()
    return inserted


def get_latest_snapshot(code: str) -> Optional[StockSnapshot]:
    """Get the latest snapshot for a stock."""
    conn = get_connection()
    cursor = conn.execute(
        """
        SELECT * FROM stock_snapshots
        WHERE code = ?
        ORDER BY snapshot_time DESC
        LIMIT 1
        """,
        (code,),
    )
    row = cursor.fetchone()

    if not row:
        return None

    return StockSnapshot(
        code=row["code"],
        name=row["name"],
        market=row["market"],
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
        snapshot_time=row["snapshot_time"],
        created_at=row["created_at"],
    )


def get_snapshots_in_timeframe(
    code: str, start_time: str, end_time: str
) -> list[StockSnapshot]:
    """Get snapshots within a time range."""
    conn = get_connection()
    cursor = conn.execute(
        """
        SELECT * FROM stock_snapshots
        WHERE code = ? AND snapshot_time >= ? AND snapshot_time <= ?
        ORDER BY snapshot_time ASC
        """,
        (code, start_time, end_time),
    )

    snapshots = []
    for row in cursor.fetchall():
        snapshots.append(
            StockSnapshot(
                code=row["code"],
                name=row["name"],
                market=row["market"],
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
                snapshot_time=row["snapshot_time"],
                created_at=row["created_at"],
            )
        )

    return snapshots


# ============================================================================
# Market Index Operations
# ============================================================================


def save_market_index_snapshot(snapshot: MarketIndexSnapshot) -> bool:
    """Save market index snapshot."""
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO market_index_snapshots
            (index_code, index_name, last_price, change_percent, volume, amount, snapshot_time)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot.index_code,
                snapshot.index_name,
                snapshot.last_price,
                snapshot.change_percent,
                snapshot.volume,
                snapshot.amount,
                snapshot.snapshot_time,
            ),
        )
        conn.commit()
        return True
    except sqlite3.Error:
        return False


def get_latest_market_snapshot(index_code: str) -> Optional[MarketIndexSnapshot]:
    """Get latest market index snapshot."""
    conn = get_connection()
    cursor = conn.execute(
        """
        SELECT * FROM market_index_snapshots
        WHERE index_code = ?
        ORDER BY snapshot_time DESC
        LIMIT 1
        """,
        (index_code,),
    )
    row = cursor.fetchone()

    if not row:
        return None

    return MarketIndexSnapshot(
        index_code=row["index_code"],
        index_name=row["index_name"],
        last_price=row["last_price"],
        change_percent=row["change_percent"],
        volume=row["volume"],
        amount=row["amount"],
        snapshot_time=row["snapshot_time"],
        created_at=row["created_at"],
    )


# ============================================================================
# Data Maintenance Operations
# ============================================================================


def cleanup_old_snapshots(days_to_keep: int = 7) -> int:
    """Remove old snapshots to manage database size. Returns deleted count."""
    conn = get_connection()
    cutoff_time = (datetime.now() - timedelta(days=days_to_keep)).isoformat()

    cursor = conn.execute(
        "DELETE FROM stock_snapshots WHERE snapshot_time < ?",
        (cutoff_time,),
    )
    conn.commit()
    return cursor.rowcount


def cleanup_old_history(years_to_keep: int = 5) -> int:
    """Remove very old history data. Returns deleted count."""
    conn = get_connection()
    cutoff_date = (date.today() - timedelta(days=years_to_keep * 365)).isoformat()

    cursor = conn.execute(
        "DELETE FROM stock_history WHERE date < ?",
        (cutoff_date,),
    )
    conn.commit()
    return cursor.rowcount


def get_database_stats() -> dict[str, Any]:
    """Get database statistics."""
    conn = get_connection()
    stats = {}

    # Table row counts
    for table in [
        "stock_history",
        "stock_snapshots",
        "market_index_snapshots",
        "stock_basic_info",
        "backtest_results",
    ]:
        cursor = conn.execute(f"SELECT COUNT(*) as count FROM {table}")
        stats[f"{table}_count"] = cursor.fetchone()["count"]

    # Database file size
    if DB_PATH.exists():
        stats["db_size_mb"] = round(DB_PATH.stat().st_size / (1024 * 1024), 2)
    else:
        stats["db_size_mb"] = 0

    # Date ranges
    cursor = conn.execute("SELECT MIN(date) as min_date, MAX(date) as max_date FROM stock_history")
    row = cursor.fetchone()
    stats["history_date_range"] = {"min": row["min_date"], "max": row["max_date"]}

    return stats


# ============================================================================
# Initialization
# ============================================================================

# Auto-initialize on import
init_database()
