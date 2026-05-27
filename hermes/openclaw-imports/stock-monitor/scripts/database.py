"""Database persistence layer for stock monitoring system.

Provides SQLite-based storage for:
- Stock historical data (K-line)
- Real-time quotes history
- Analysis results
- Trading signals
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import pandas as pd

# Database file location
DB_DIR = Path(__file__).resolve().parent.parent / ".db"
DB_PATH = DB_DIR / "stock_monitor.db"

# Schema version for migrations
SCHEMA_VERSION = 1


class DatabaseError(Exception):
    """Database operation error."""

    pass


@contextmanager
def get_connection():
    """Get a database connection with row factory."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception as exc:
        conn.rollback()
        raise DatabaseError(f"Database operation failed: {exc}") from exc
    finally:
        conn.close()


def init_database() -> None:
    """Initialize database tables and indexes."""
    with get_connection() as conn:
        cursor = conn.cursor()

        # Schema version tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                version INTEGER PRIMARY KEY,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Stock basic info
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stocks (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                market TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Historical K-line data
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stock_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                trade_date DATE NOT NULL,
                open REAL,
                high REAL,
                low REAL,
                close REAL,
                volume REAL,
                amount REAL,
                amplitude REAL,
                change_percent REAL,
                change_amount REAL,
                turnover_rate REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(code, trade_date),
                FOREIGN KEY (code) REFERENCES stocks(code)
            )
        """)

        # Real-time quotes history
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS quotes (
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
                total_market_value REAL,
                circulating_market_value REAL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (code) REFERENCES stocks(code)
            )
        """)

        # Analysis results
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS analysis_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                name TEXT,
                recommendation TEXT,
                score REAL,
                latest_close REAL,
                indicators TEXT,
                generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (code) REFERENCES stocks(code)
            )
        """)

        # Trading signals
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trading_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL,
                signal_type TEXT NOT NULL,
                name TEXT,
                value REAL,
                direction TEXT,
                message TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (code) REFERENCES stocks(code)
            )
        """)

        # Create indexes for performance
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_history_code_date 
            ON stock_history(code, trade_date)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_quotes_code_time 
            ON quotes(code, timestamp)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_quotes_timestamp 
            ON quotes(timestamp)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_analysis_code_time 
            ON analysis_results(code, generated_at)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_code_time 
            ON trading_signals(code, timestamp)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_signals_type_time 
            ON trading_signals(signal_type, timestamp)
        """)

        # Record schema version
        cursor.execute("""
            INSERT OR REPLACE INTO schema_version (version) VALUES (?)
        """, (SCHEMA_VERSION,))


def save_stock_info(code: str, name: str, market: str) -> None:
    """Save or update stock basic information."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO stocks (code, name, market, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(code) DO UPDATE SET
                name = excluded.name,
                market = excluded.market,
                updated_at = excluded.updated_at
            """,
            (code, name, market, datetime.now()),
        )


def save_stock_history(code: str, df: pd.DataFrame) -> int:
    """Save historical K-line data for a stock.
    
    Returns:
        Number of rows inserted/updated.
    """
    if df.empty:
        return 0

    required_cols = ["date", "open", "close", "high", "low", "volume"]
    if not all(col in df.columns for col in required_cols):
        raise ValueError(f"DataFrame missing required columns: {required_cols}")

    count = 0
    with get_connection() as conn:
        for _, row in df.iterrows():
            trade_date = pd.to_datetime(row["date"]).date()
            conn.execute(
                """
                INSERT INTO stock_history 
                (code, trade_date, open, high, low, close, volume, amount,
                 amplitude, change_percent, change_amount, turnover_rate)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code, trade_date) DO UPDATE SET
                    open = excluded.open,
                    high = excluded.high,
                    low = excluded.low,
                    close = excluded.close,
                    volume = excluded.volume,
                    amount = excluded.amount,
                    amplitude = excluded.amplitude,
                    change_percent = excluded.change_percent,
                    change_amount = excluded.change_amount,
                    turnover_rate = excluded.turnover_rate
                """,
                (
                    code,
                    trade_date,
                    float(row["open"]) if pd.notna(row["open"]) else None,
                    float(row["high"]) if pd.notna(row["high"]) else None,
                    float(row["low"]) if pd.notna(row["low"]) else None,
                    float(row["close"]) if pd.notna(row["close"]) else None,
                    float(row["volume"]) if pd.notna(row["volume"]) else None,
                    float(row["amount"]) if pd.notna(row.get("amount")) else None,
                    float(row["amplitude"]) if pd.notna(row.get("amplitude")) else None,
                    float(row["change_percent"]) if pd.notna(row.get("change_percent")) else None,
                    float(row["change_amount"]) if pd.notna(row.get("change_amount")) else None,
                    float(row["turnover_rate"]) if pd.notna(row.get("turnover_rate")) else None,
                ),
            )
            count += 1
    return count


def get_stock_history_from_db(
    code: str, 
    days: int = 60, 
    end_date: Optional[date] = None
) -> pd.DataFrame:
    """Get historical K-line data from database.
    
    Args:
        code: Stock code
        days: Number of trading days to retrieve
        end_date: End date (default: today)
        
    Returns:
        DataFrame with historical data
    """
    if end_date is None:
        end_date = date.today()
    start_date = end_date - timedelta(days=days * 2)  # Buffer for weekends

    with get_connection() as conn:
        query = """
            SELECT date,
                   open_price as open,
                   high_price as high,
                   low_price as low,
                   close_price as close,
                   volume,
                   amount,
                   change_percent,
                   turnover_rate
            FROM stock_history
            WHERE code = ? AND date BETWEEN ? AND ?
            ORDER BY date DESC
            LIMIT ?
        """
        df = pd.read_sql_query(
            query, 
            conn, 
            params=(code, start_date, end_date, days)
        )

    if df.empty:
        return df

    # Convert to the same format as data_fetcher
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    
    # Ensure numeric columns
    numeric_cols = ["open", "high", "low", "close", "volume", "amount",
                    "change_percent", "turnover_rate"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def has_stock_history(code: str, days: int = 30) -> bool:
    """Check if database has sufficient historical data for a stock."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT COUNT(DISTINCT trade_date) as count
            FROM stock_history
            WHERE code = ? AND trade_date >= date('now', '-{} days')
            """.format(days * 2),
            (code,)
        )
        row = cursor.fetchone()
        return row["count"] >= days if row else False


def save_quote(
    code: str,
    name: str,
    market: str,
    last_price: Optional[float],
    open_price: Optional[float],
    high_price: Optional[float],
    low_price: Optional[float],
    prev_close: Optional[float],
    change: Optional[float],
    change_percent: Optional[float],
    volume: Optional[float],
    amount: Optional[float],
    turnover_rate: Optional[float] = None,
    total_market_value: Optional[float] = None,
    circulating_market_value: Optional[float] = None,
) -> None:
    """Save a real-time quote snapshot."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO quotes 
            (code, name, market, last_price, open_price, high_price, low_price,
             prev_close, change, change_percent, volume, amount, turnover_rate,
             total_market_value, circulating_market_value)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                code, name, market, last_price, open_price, high_price, low_price,
                prev_close, change, change_percent, volume, amount, turnover_rate,
                total_market_value, circulating_market_value,
            ),
        )


def get_latest_quotes(codes: Optional[list[str]] = None, limit: int = 1) -> list[dict[str, Any]]:
    """Get latest quotes for specified stocks or all stocks.
    
    Args:
        codes: List of stock codes (None for all)
        limit: Number of latest records per stock
        
    Returns:
        List of quote dictionaries
    """
    with get_connection() as conn:
        if codes:
            placeholders = ", ".join(["?"] * len(codes))
            query = f"""
                SELECT * FROM quotes
                WHERE code IN ({placeholders})
                AND timestamp = (
                    SELECT MAX(timestamp) FROM quotes q2 
                    WHERE q2.code = quotes.code
                )
                ORDER BY timestamp DESC
            """
            cursor = conn.execute(query, codes)
        else:
            query = """
                SELECT * FROM quotes
                WHERE timestamp = (
                    SELECT MAX(timestamp) FROM quotes q2 
                    WHERE q2.code = quotes.code
                )
                ORDER BY timestamp DESC
                LIMIT ?
            """
            cursor = conn.execute(query, (limit,))

        return [dict(row) for row in cursor.fetchall()]


def save_analysis_result(
    code: str,
    name: Optional[str],
    recommendation: str,
    score: float,
    latest_close: float,
    indicators: dict[str, Any],
) -> None:
    """Save analysis result."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO analysis_results 
            (code, name, recommendation, score, latest_close, indicators)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                code, name, recommendation, score, latest_close,
                json.dumps(indicators, ensure_ascii=False),
            ),
        )


def get_latest_analysis(code: str) -> Optional[dict[str, Any]]:
    """Get the most recent analysis result for a stock."""
    with get_connection() as conn:
        cursor = conn.execute(
            """
            SELECT * FROM analysis_results
            WHERE code = ?
            ORDER BY generated_at DESC
            LIMIT 1
            """,
            (code,),
        )
        row = cursor.fetchone()
        if row:
            result = dict(row)
            result["indicators"] = json.loads(result["indicators"])
            return result
        return None


def save_trading_signal(
    code: str,
    signal_type: str,
    name: Optional[str] = None,
    value: Optional[float] = None,
    direction: Optional[str] = None,
    message: Optional[str] = None,
) -> None:
    """Save a trading signal."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO trading_signals 
            (code, signal_type, name, value, direction, message)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (code, signal_type, name, value, direction, message),
        )


def get_recent_signals(
    code: Optional[str] = None,
    signal_type: Optional[str] = None,
    hours: int = 24,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Get recent trading signals.
    
    Args:
        code: Filter by stock code
        signal_type: Filter by signal type
        hours: Look back hours
        limit: Maximum results
        
    Returns:
        List of signal dictionaries
    """
    since = datetime.now() - timedelta(hours=hours)
    
    with get_connection() as conn:
        conditions = ["timestamp >= ?"]
        params: list[Any] = [since]
        
        if code:
            conditions.append("code = ?")
            params.append(code)
        if signal_type:
            conditions.append("signal_type = ?")
            params.append(signal_type)
        
        where_clause = " AND ".join(conditions)
        query = f"""
            SELECT * FROM trading_signals
            WHERE {where_clause}
            ORDER BY timestamp DESC
            LIMIT ?
        """
        params.append(limit)
        
        cursor = conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]


def cleanup_old_data(
    quotes_days: int = 7,
    signals_days: int = 90,
    analysis_days: int = 30,
) -> dict[str, int]:
    """Clean up old data to prevent database from growing too large.
    
    Args:
        quotes_days: Keep quotes for this many days
        signals_days: Keep signals for this many days
        analysis_days: Keep analysis results for this many days
        
    Returns:
        Dictionary with number of deleted rows per table
    """
    deleted = {}
    
    with get_connection() as conn:
        # Clean old quotes
        cursor = conn.execute(
            "DELETE FROM quotes WHERE timestamp < datetime('now', '-{} days')".format(quotes_days)
        )
        deleted["quotes"] = cursor.rowcount
        
        # Clean old signals
        cursor = conn.execute(
            "DELETE FROM trading_signals WHERE timestamp < datetime('now', '-{} days')".format(signals_days)
        )
        deleted["signals"] = cursor.rowcount
        
        # Clean old analysis
        cursor = conn.execute(
            "DELETE FROM analysis_results WHERE generated_at < datetime('now', '-{} days')".format(analysis_days)
        )
        deleted["analysis"] = cursor.rowcount
        
        # Vacuum to reclaim space
        conn.execute("VACUUM")
    
    return deleted


def get_db_stats() -> dict[str, Any]:
    """Get database statistics."""
    with get_connection() as conn:
        stats = {}
        
        # Table row counts
        for table in ["stocks", "stock_history", "quotes", "analysis_results", "trading_signals"]:
            cursor = conn.execute(f"SELECT COUNT(*) as count FROM {table}")
            stats[table] = cursor.fetchone()["count"]
        
        # Date range for history
        cursor = conn.execute(
            "SELECT MIN(trade_date) as min_date, MAX(trade_date) as max_date FROM stock_history"
        )
        row = cursor.fetchone()
        stats["history_date_range"] = {
            "min": row["min_date"],
            "max": row["max_date"],
        } if row["min_date"] else None
        
        # Database file size
        if DB_PATH.exists():
            stats["db_size_mb"] = round(DB_PATH.stat().st_size / (1024 * 1024), 2)
        else:
            stats["db_size_mb"] = 0
        
        return stats


# Initialize database on module import
init_database()
