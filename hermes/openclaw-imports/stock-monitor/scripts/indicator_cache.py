"""Precomputed indicators cache for fast screening.

This module provides:
1. Batch calculation of technical indicators for all stocks
2. SQLite-based persistent storage of latest indicators
3. Fast screening without real-time computation
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd

DB_DIR = Path(__file__).resolve().parent.parent / ".data"
DB_PATH = DB_DIR / "stock_monitor.db"


@dataclass
class StockIndicators:
    """Precomputed technical indicators for a stock."""
    code: str
    name: str
    trade_date: str
    
    # Price
    close: Optional[float]
    change_percent: Optional[float]
    
    # Moving Averages
    ma5: Optional[float]
    ma10: Optional[float]
    ma20: Optional[float]
    ma60: Optional[float]
    
    # MACD
    macd_dif: Optional[float]
    macd_dea: Optional[float]
    macd_hist: Optional[float]
    
    # RSI
    rsi14: Optional[float]
    
    # KDJ
    k: Optional[float]
    d: Optional[float]
    j: Optional[float]
    
    # BOLL
    boll_upper: Optional[float]
    boll_middle: Optional[float]
    boll_lower: Optional[float]
    
    # Volume
    volume: Optional[float]
    vol_ma5: Optional[float]
    volume_ratio: Optional[float]
    
    # Signals (precomputed)
    golden_cross: bool  # MA5 > MA10 and prev_MA5 <= prev_MA10
    death_cross: bool
    macd_bullish: bool  # MACD_HIST > 0
    oversold: bool  # RSI < 30 or J < 0
    overbought: bool  # RSI > 70 or J > 100
    volume_spike: bool  # volume_ratio > 1.8
    
    updated_at: str


def init_indicators_table() -> None:
    """Initialize the precomputed indicators table."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode = WAL")
    
    conn.execute("""
        CREATE TABLE IF NOT EXISTS stock_indicators (
            code TEXT PRIMARY KEY,
            name TEXT,
            trade_date TEXT,
            
            close REAL,
            change_percent REAL,
            
            ma5 REAL, ma10 REAL, ma20 REAL, ma60 REAL,
            macd_dif REAL, macd_dea REAL, macd_hist REAL,
            rsi14 REAL,
            k REAL, d REAL, j REAL,
            boll_upper REAL, boll_middle REAL, boll_lower REAL,
            volume REAL, vol_ma5 REAL, volume_ratio REAL,
            
            golden_cross INTEGER DEFAULT 0,
            death_cross INTEGER DEFAULT 0,
            macd_bullish INTEGER DEFAULT 0,
            oversold INTEGER DEFAULT 0,
            overbought INTEGER DEFAULT 0,
            volume_spike INTEGER DEFAULT 0,
            
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    
    # Create indexes for fast screening
    conn.execute("CREATE INDEX IF NOT EXISTS idx_oversold ON stock_indicators(oversold)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_overbought ON stock_indicators(overbought)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_golden ON stock_indicators(golden_cross)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_death ON stock_indicators(death_cross)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_macd ON stock_indicators(macd_bullish)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_volume ON stock_indicators(volume_spike)")
    
    conn.commit()
    conn.close()


def calculate_indicators_for_stock(code: str, history_df: pd.DataFrame) -> Optional[StockIndicators]:
    """Calculate all indicators for a single stock."""
    if history_df.empty or len(history_df) < 30:
        return None
    
    from indicators import calculate_indicators
    from data_fetcher import get_stock_quote
    
    # Calculate indicators
    df = calculate_indicators(history_df)
    if df.empty:
        return None
    
    # Get latest values
    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else latest
    
    # Get stock name
    quote = get_stock_quote(code, max_age_seconds=300)
    name = quote.name if quote else code
    
    # Get trade date
    trade_date = str(latest.get('date', datetime.now().date()))[:10]
    
    # Calculate signals
    golden_cross = (latest.get('MA5', 0) > latest.get('MA10', 0) and 
                    prev.get('MA5', 0) <= prev.get('MA10', 0))
    death_cross = (latest.get('MA5', 0) < latest.get('MA10', 0) and 
                   prev.get('MA5', 0) >= prev.get('MA10', 0))
    macd_bullish = latest.get('MACD_HIST', 0) > 0
    
    rsi = latest.get('RSI14')
    j = latest.get('J')
    oversold = (rsi is not None and rsi < 30) or (j is not None and j < 0)
    overbought = (rsi is not None and rsi > 70) or (j is not None and j > 100)
    
    vol_ratio = latest.get('VOLUME_RATIO')
    volume_spike = vol_ratio is not None and vol_ratio > 1.8
    
    return StockIndicators(
        code=code,
        name=name,
        trade_date=trade_date,
        close=latest.get('close'),
        change_percent=latest.get('PRICE_CHANGE_PCT'),
        ma5=latest.get('MA5'),
        ma10=latest.get('MA10'),
        ma20=latest.get('MA20'),
        ma60=latest.get('MA60'),
        macd_dif=latest.get('MACD_DIF'),
        macd_dea=latest.get('MACD_DEA'),
        macd_hist=latest.get('MACD_HIST'),
        rsi14=rsi,
        k=latest.get('K'),
        d=latest.get('D'),
        j=j,
        boll_upper=latest.get('BOLL_UPPER'),
        boll_middle=latest.get('BOLL_MIDDLE'),
        boll_lower=latest.get('BOLL_LOWER'),
        volume=latest.get('volume'),
        vol_ma5=latest.get('VOL_MA5'),
        volume_ratio=vol_ratio,
        golden_cross=golden_cross,
        death_cross=death_cross,
        macd_bullish=macd_bullish,
        oversold=oversold,
        overbought=overbought,
        volume_spike=volume_spike,
        updated_at=datetime.now().isoformat()
    )


def save_indicators(indicators: StockIndicators) -> None:
    """Save indicators to database."""
    conn = sqlite3.connect(DB_PATH)
    
    data = asdict(indicators)
    # Convert bool to int for SQLite
    for key in ['golden_cross', 'death_cross', 'macd_bullish', 
                'oversold', 'overbought', 'volume_spike']:
        data[key] = 1 if data[key] else 0
    
    columns = ', '.join(data.keys())
    placeholders = ', '.join(['?' for _ in data])
    
    conn.execute(f"""
        INSERT OR REPLACE INTO stock_indicators ({columns})
        VALUES ({placeholders})
    """, list(data.values()))
    
    conn.commit()
    conn.close()


def batch_update_all_indicators(max_stocks: int = 1000) -> int:
    """Batch update indicators for all stocks with history data."""
    import sqlite3
    
    init_indicators_table()
    
    # Get stocks with history data
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT DISTINCT code FROM stock_history 
        GROUP BY code 
        HAVING COUNT(*) >= 30
        LIMIT ?
    """, (max_stocks,))
    codes = [row[0] for row in cursor.fetchall()]
    conn.close()
    
    print(f"Updating indicators for {len(codes)} stocks...")
    
    updated = 0
    for code in codes:
        try:
            # Use data_fetcher to get history
            from data_fetcher import get_stock_history
            history = get_stock_history(code, days=90, max_age_seconds=3600)
            
            indicators = calculate_indicators_for_stock(code, history)
            if indicators:
                save_indicators(indicators)
                updated += 1
                
            if updated % 100 == 0:
                print(f"  Progress: {updated}/{len(codes)}")
        except Exception as e:
            print(f"  Failed {code}: {e}")
    
    return updated


def get_indicators_for_screening(
    oversold: bool = False,
    overbought: bool = False,
    golden_cross: bool = False,
    death_cross: bool = False,
    volume_spike: bool = False,
    limit: int = 50
) -> list[StockIndicators]:
    """Fast screening using precomputed indicators."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    
    # Build WHERE clause
    conditions = []
    if oversold:
        conditions.append("oversold = 1")
    if overbought:
        conditions.append("overbought = 1")
    if golden_cross:
        conditions.append("golden_cross = 1")
    if death_cross:
        conditions.append("death_cross = 1")
    if volume_spike:
        conditions.append("volume_spike = 1")
    
    where_clause = " AND ".join(conditions) if conditions else "1=1"
    
    cursor = conn.execute(f"""
        SELECT * FROM stock_indicators
        WHERE {where_clause}
        ORDER BY change_percent DESC
        LIMIT ?
    """, (limit,))
    
    rows = cursor.fetchall()
    conn.close()
    
    results = []
    for row in rows:
        row_dict = dict(row)
        # Convert int back to bool
        for key in ['golden_cross', 'death_cross', 'macd_bullish', 
                    'oversold', 'overbought', 'volume_spike']:
            row_dict[key] = bool(row_dict[key])
        results.append(StockIndicators(**row_dict))
    
    return results


def get_latest_update_time() -> Optional[str]:
    """Get the latest update time of indicators."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.execute("SELECT MAX(updated_at) FROM stock_indicators")
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else None
    except Exception:
        return None


if __name__ == "__main__":
    # Test: update indicators for stocks with history
    count = batch_update_all_indicators(max_stocks=100)
    print(f"Updated {count} stocks")
    
    # Test screening
    results = get_indicators_for_screening(oversold=True, limit=10)
    print(f"Found {len(results)} oversold stocks")
    for r in results[:5]:
        print(f"  {r.code} {r.name}: RSI={r.rsi14:.1f}, J={r.j:.1f}")
