# Database Persistence

SQLite-based persistent storage for stock data, enabling historical analysis and backtesting data accumulation.

## Features

- **Persistent Storage**: Stock history, quotes, analysis results, and trading signals
- **Automatic Fallback**: Transparently falls back to database when data is available
- **Efficient Syncing**: Incremental sync and batch operations
- **Data Management**: Automatic cleanup of old data

## Database Schema

### Tables

| Table | Description |
|-------|-------------|
| `stocks` | Stock basic information (code, name, market) |
| `stock_history` | Historical K-line data (OHLCV) |
| `quotes` | Real-time quote snapshots |
| `analysis_results` | Technical analysis results |
| `trading_signals` | Trading signals with timestamps |

## Usage

### Automatic Persistence (Default)

Database persistence is enabled by default. The `db_adapter` module wraps data fetcher functions:

```python
from db_adapter import get_stock_history, get_stock_quote, get_all_stocks

# Automatically saves to and reads from database
history = get_stock_history('000001', days=60)
quote = get_stock_quote('000001')
stocks = get_all_stocks()
```

### Data Synchronization

```bash
cd scripts

# Sync stock list snapshot
python sync_data.py snapshot

# Sync historical data for all stocks (full sync)
python sync_data.py history

# Sync top 100 stocks by market cap
python sync_data.py history --top 100

# Incremental sync (recently active stocks only)
python sync_data.py incremental

# Full sync (snapshot + history)
python sync_data.py full --top 50

# Show database statistics
python sync_data.py stats

# Cleanup old data
python sync_data.py cleanup
```

### Database Statistics API

```bash
# Get database stats via API
curl http://localhost:5000/api/db/stats

# Cleanup old data via API
curl -X POST http://localhost:5000/api/db/cleanup
```

### Manual Database Operations

```python
from database import (
    init_database,
    save_stock_history,
    get_stock_history_from_db,
    get_db_stats,
    cleanup_old_data,
)

# Initialize database
init_database()

# Save historical data
save_stock_history('000001', df)

# Query from database
df = get_stock_history_from_db('000001', days=30)

# Get statistics
stats = get_db_stats()

# Cleanup old data
deleted = cleanup_old_data(quotes_days=7, signals_days=90)
```

## Configuration

Database file location: `skills/stock-monitor/.db/stock_monitor.db`

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `DISABLE_DB_PERSISTENCE` | Set to `1` to disable database persistence | disabled |

## Backwards Compatibility

The system maintains full backwards compatibility:
- Existing code using `data_fetcher` continues to work
- `db_adapter` provides seamless integration
- API endpoints unchanged
- Cache layer still functional

## Performance Considerations

- Database queries are optimized with indexes on `(code, date)` and `(code, timestamp)`
- Automatic data cleanup prevents unlimited growth
- Vacuum operation reclaims space after cleanup
- ~0.5-1MB per 1000 stocks for 1 year of daily data
