"""Database module for stock monitoring system.

Provides persistent storage for stocks, quotes, history, and signals.
Uses SQLite for simplicity, supports migration to PostgreSQL.

Features:
- Stock basic info persistence
- Real-time quote history
- K-line data storage
- Analysis signal tracking
- Automatic data cleanup
"""

from __future__ import annotations

import sqlite3
import logging
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from data_fetcher import StockBasicInfo, StockQuote

logger = logging.getLogger(__name__)

# Database schema version for migrations
SCHEMA_VERSION = 1


class StockDatabase:
    """SQLite database for stock monitoring system."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        """Initialize database connection.
        
        Args:
            db_path: Path to SQLite database file. 
                    Defaults to ~/.openclaw/workspace/skills/stock-monitor/data/stocks.db
        """
        if db_path is None:
            base_dir = Path(__file__).resolve().parent.parent
            db_path = base_dir / "data" / "stocks.db"
        
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Enable WAL mode for better concurrency
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
        
        self.init_schema()
        logger.info(f"Database initialized at {self.db_path}")

    @contextmanager
    def _connect(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Create database tables if not exist."""
        with self._connect() as conn:
            # Stocks table - basic info
            conn.execute("""
                CREATE TABLE IF NOT EXISTS stocks (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    market TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Quotes table - real-time snapshots
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quotes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL,
                    name TEXT,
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
                    timestamp TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (code) REFERENCES stocks(code)
                )
            """)

            # History table - daily K-line data
            conn.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL,
                    date TEXT NOT NULL,
                    open REAL,
                    high REAL,
                    low REAL,
                    close REAL,
                    volume REAL,
                    amount REAL,
                    turnover_rate REAL,
                    change_percent REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(code, date),
                    FOREIGN KEY (code) REFERENCES stocks(code)
                )
            """)

            # Signals table - analysis signals
            conn.execute("""
                CREATE TABLE IF NOT EXISTS signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL,
                    signal_type TEXT NOT NULL,
                    strength TEXT,
                    description TEXT,
                    timestamp TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (code) REFERENCES stocks(code)
                )
            """)

            # Schema version tracking
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Create indexes for performance
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_quotes_code_ts 
                ON quotes(code, timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_quotes_timestamp 
                ON quotes(timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_history_code_date 
                ON history(code, date)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_history_date 
                ON history(date)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_signals_code_type_ts 
                ON signals(code, signal_type, timestamp)
            """)

            # Insert schema version if not exists
            conn.execute("""
                INSERT OR IGNORE INTO schema_version (version) VALUES (?)
            """, (SCHEMA_VERSION,))

    # === Stock Operations ===

    def upsert_stock(self, stock: StockBasicInfo) -> None:
        """Insert or update stock basic info."""
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO stocks (code, name, market, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(code) DO UPDATE SET
                    name = excluded.name,
                    market = excluded.market,
                    updated_at = CURRENT_TIMESTAMP
            """, (stock.code, stock.name, stock.market))

    def get_stock(self, code: str) -> Optional[StockBasicInfo]:
        """Get stock basic info by code."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM stocks WHERE code = ?",
                (code,)
            ).fetchone()
            
            if row:
                return StockBasicInfo(
                    code=row["code"],
                    name=row["name"],
                    market=row["market"],
                    last_price=None,
                    change_percent=None,
                    turnover_rate=None,
                    total_market_value=None,
                    circulating_market_value=None,
                )
            return None

    def get_all_stocks(self) -> list[StockBasicInfo]:
        """Get all stocks from database."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM stocks ORDER BY code").fetchall()
            return [
                StockBasicInfo(
                    code=row["code"],
                    name=row["name"],
                    market=row["market"],
                    last_price=None,
                    change_percent=None,
                    turnover_rate=None,
                    total_market_value=None,
                    circulating_market_value=None,
                )
                for row in rows
            ]

    def sync_stocks(self, stocks: list[StockBasicInfo]) -> int:
        """Batch sync stocks to database.
        
        Returns:
            Number of stocks synced
        """
        count = 0
        with self._connect() as conn:
            for stock in stocks:
                conn.execute("""
                    INSERT INTO stocks (code, name, market, updated_at)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(code) DO UPDATE SET
                        name = excluded.name,
                        market = excluded.market,
                        updated_at = CURRENT_TIMESTAMP
                """, (stock.code, stock.name, stock.market))
                count += 1
        return count

    # === Quote Operations ===

    def save_quote(self, quote: StockQuote) -> None:
        """Save a real-time quote snapshot."""
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO quotes (
                    code, name, last_price, open_price, high_price, low_price,
                    prev_close, change, change_percent, volume, amount,
                    turnover_rate, total_market_value, circulating_market_value, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                quote.code, quote.name, quote.last_price, quote.open_price,
                quote.high_price, quote.low_price, quote.prev_close, quote.change,
                quote.change_percent, quote.volume, quote.amount, quote.turnover_rate,
                quote.total_market_value, quote.circulating_market_value,
                quote.timestamp or datetime.now().isoformat()
            ))

    def get_latest_quote(self, code: str) -> Optional[dict[str, Any]]:
        """Get the latest quote for a stock."""
        with self._connect() as conn:
            row = conn.execute("""
                SELECT * FROM quotes 
                WHERE code = ? 
                ORDER BY timestamp DESC 
                LIMIT 1
            """, (code,)).fetchone()
            
            if row:
                return dict(row)
            return None

    def get_quote_history(
        self, 
        code: str, 
        days: int = 7
    ) -> list[dict[str, Any]]:
        """Get quote history for a stock."""
        since = (datetime.now() - timedelta(days=days)).isoformat()
        
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM quotes 
                WHERE code = ? AND timestamp > ?
                ORDER BY timestamp DESC
            """, (code, since)).fetchall()
            
            return [dict(row) for row in rows]

    # === History (K-line) Operations ===

    def save_history(self, code: str, df: pd.DataFrame) -> int:
        """Save K-line history data.
        
        Returns:
            Number of records saved
        """
        if df.empty:
            return 0
        
        count = 0
        with self._connect() as conn:
            for _, row in df.iterrows():
                try:
                    conn.execute("""
                        INSERT INTO history (
                            code, date, open, high, low, close,
                            volume, amount, turnover_rate, change_percent
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(code, date) DO UPDATE SET
                            open = excluded.open,
                            high = excluded.high,
                            low = excluded.low,
                            close = excluded.close,
                            volume = excluded.volume,
                            amount = excluded.amount,
                            turnover_rate = excluded.turnover_rate,
                            change_percent = excluded.change_percent
                    """, (
                        code,
                        str(row.get("date", ""))[:10],
                        float(row.get("open", 0)) if pd.notna(row.get("open")) else None,
                        float(row.get("high", 0)) if pd.notna(row.get("high")) else None,
                        float(row.get("low", 0)) if pd.notna(row.get("low")) else None,
                        float(row.get("close", 0)) if pd.notna(row.get("close")) else None,
                        float(row.get("volume", 0)) if pd.notna(row.get("volume")) else None,
                        float(row.get("amount", 0)) if pd.notna(row.get("amount")) else None,
                        float(row.get("turnover_rate", 0)) if pd.notna(row.get("turnover_rate")) else None,
                        float(row.get("change_percent", 0)) if pd.notna(row.get("change_percent")) else None,
                    ))
                    count += 1
                except Exception as exc:
                    logger.warning(f"Failed to save history for {code} at {row.get('date')}: {exc}")
        
        return count

    def get_history(
        self, 
        code: str, 
        days: int = 60
    ) -> pd.DataFrame:
        """Get K-line history data as DataFrame."""
        since = (datetime.now() - timedelta(days=days * 2)).strftime("%Y-%m-%d")
        
        with self._connect() as conn:
            df = pd.read_sql_query("""
                SELECT * FROM history 
                WHERE code = ? AND date >= ?
                ORDER BY date DESC
                LIMIT ?
            """, conn, params=(code, since, days))
        
        if df.empty:
            return pd.DataFrame()
        
        # Convert to expected format
        df = df.rename(columns={
            "date": "date",
            "open": "open",
            "high": "high",
            "low": "low",
            "close": "close",
            "volume": "volume",
            "amount": "amount",
            "turnover_rate": "turnover_rate",
            "change_percent": "change_percent",
        })
        
        df["date"] = pd.to_datetime(df["date"])
        return df.sort_values("date").reset_index(drop=True)

    def has_history(self, code: str, min_days: int = 30) -> bool:
        """Check if stock has sufficient history data."""
        with self._connect() as conn:
            row = conn.execute("""
                SELECT COUNT(*) as count FROM history 
                WHERE code = ?
            """, (code,)).fetchone()
            return row["count"] >= min_days if row else False

    # === Signal Operations ===

    def save_signal(
        self, 
        code: str, 
        signal_type: str, 
        strength: str = "medium",
        description: str = "",
        timestamp: Optional[str] = None
    ) -> None:
        """Save an analysis signal."""
        if timestamp is None:
            timestamp = datetime.now().isoformat()
        
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO signals (code, signal_type, strength, description, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (code, signal_type, strength, description, timestamp))

    def get_signals(
        self, 
        code: Optional[str] = None,
        signal_type: Optional[str] = None,
        limit: int = 100
    ) -> list[dict[str, Any]]:
        """Get analysis signals with optional filters."""
        query = "SELECT * FROM signals WHERE 1=1"
        params: list[Any] = []
        
        if code:
            query += " AND code = ?"
            params.append(code)
        if signal_type:
            query += " AND signal_type = ?"
            params.append(signal_type)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    # === Cleanup Operations ===

    def cleanup_old_data(self) -> dict[str, int]:
        """Clean up old data according to retention policy.
        
        Returns:
            Dict with number of deleted records per table
        """
        results: dict[str, int] = {}
        
        with self._connect() as conn:
            # Quotes: keep 7 days
            quote_cutoff = (datetime.now() - timedelta(days=7)).isoformat()
            cursor = conn.execute(
                "DELETE FROM quotes WHERE timestamp < ?",
                (quote_cutoff,)
            )
            results["quotes"] = cursor.rowcount

            # Signals: keep 90 days
            signal_cutoff = (datetime.now() - timedelta(days=90)).isoformat()
            cursor = conn.execute(
                "DELETE FROM signals WHERE timestamp < ?",
                (signal_cutoff,)
            )
            results["signals"] = cursor.rowcount

            # History: keep forever (for backtesting)
            # But we can remove duplicates if needed
            
        logger.info(f"Cleanup completed: {results}")
        return results

    def vacuum(self) -> None:
        """Run VACUUM to reclaim disk space."""
        with self._connect() as conn:
            conn.execute("VACUUM")
        logger.info("Database vacuum completed")

    # === Statistics ===

    def get_stats(self) -> dict[str, Any]:
        """Get database statistics."""
        stats: dict[str, Any] = {}
        
        with self._connect() as conn:
            # Table counts
            for table in ["stocks", "quotes", "history", "signals"]:
                row = conn.execute(
                    f"SELECT COUNT(*) as count FROM {table}"
                ).fetchone()
                stats[f"{table}_count"] = row["count"] if row else 0

            # Date ranges
            row = conn.execute(
                "SELECT MIN(timestamp) as oldest, MAX(timestamp) as newest FROM quotes"
            ).fetchone()
            if row and row["oldest"]:
                stats["quotes_oldest"] = row["oldest"]
                stats["quotes_newest"] = row["newest"]

            # Database size
            stats["db_size_bytes"] = self.db_path.stat().st_size
            stats["db_size_mb"] = round(stats["db_size_bytes"] / (1024 * 1024), 2)

        return stats


# Global instance for convenience
_db_instance: Optional[StockDatabase] = None


def get_db(db_path: Optional[str | Path] = None) -> StockDatabase:
    """Get or create global database instance."""
    global _db_instance
    if _db_instance is None:
        _db_instance = StockDatabase(db_path)
    return _db_instance
