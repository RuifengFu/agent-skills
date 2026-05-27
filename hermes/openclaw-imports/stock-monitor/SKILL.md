---
name: stock-monitor
description: Build and run a China A-share stock monitoring and screening web app using AKShare, technical indicators (MA/MACD/RSI/KDJ/BOLL), and Flask APIs. Use when creating or extending stock data fetch, signal analysis, screening logic, backtesting, and an interactive dashboard.
---

# Stock Monitor

Implement and maintain a stock monitoring system focused on China A-share markets (SSE, SZSE, BSE, ChiNext).

## Use Scripts

- `scripts/data_fetcher.py`: Fetch and cache stock universe, quotes, and historical K-line data.
- `scripts/indicators.py`: Calculate technical indicators.
- `scripts/analyzer.py`: Generate buy/sell/watch signals and apply screening filters.
- `scripts/backtest.py`: Backtesting engine for validating screening strategies.
- `scripts/backtest_cli.py`: Command-line interface for backtesting.
- `scripts/monitor.py`: Automatic screening with notifications.
- `scripts/notifier.py`: Email and DingTalk notification support.
- `scripts/app.py`: Serve Flask APIs and web UI with WebSocket support.
- `scripts/data_publisher.py`: Real-time data publisher for WebSocket.
- `scripts/wsgi.py`: WSGI entry point with WebSocket support.

## Documentation

- [Backtesting Guide](docs/backtesting.md) - Validate strategies with historical data
- [Notification Configuration](docs/notification-config.md) - Setup email/DingTalk alerts
- [Data Source Configuration](docs/data-source-config.md) - Multi-source data fetching
- [WebSocket Real-time Data](docs/websocket.md) - Real-time stock data via WebSocket

## Development Run

From `skills/stock-monitor/scripts`:

```bash
python app.py
```

Default server: `http://127.0.0.1:5000`

## Backtesting

Validate screening strategies before deploying to production:

```bash
cd scripts
source .venv/bin/activate

# Backtest oversold strategy
python backtest_cli.py --code 000001 --oversold --days 120

# Batch backtest top 100 stocks
python backtest_cli.py --top 100 --golden-cross --output results.json

# Compare multiple strategies
python backtest_cli.py --compare-strategies --top 50
```

See [Backtesting Guide](docs/backtesting.md) for detailed usage.

## Production Deployment

### Quick Start

```bash
cd skills/stock-monitor/deploy
./deploy.sh install  # Install dependencies
./deploy.sh start    # Start service (default port: 5001)
```

**Note:** On macOS, port 5000 is used by AirPlay service. The default port is set to 5001 to avoid conflicts.

### WebSocket Support (Production)

To enable real-time WebSocket data in production:

```bash
cd skills/stock-monitor/scripts
export USE_EVENTLET=1
gunicorn -k eventlet -c gunicorn.conf.py wsgi:app
```

Or use the updated deploy script:
```bash
export WEBSOCKET_ENABLED=1
./deploy.sh restart
```

See [WebSocket Documentation](docs/websocket.md) for API details and client usage.

### Deployment Files

| File | Description |
|------|-------------|
| `deploy/deploy.sh` | Main deployment script (install/start/stop/restart/status) |
| `deploy/stock-monitor.service` | systemd service configuration (Linux) |
| `deploy/nginx.conf` | Nginx reverse proxy configuration |
| `deploy/health-check.sh` | Health check script |
| `scripts/gunicorn.conf.py` | Gunicorn production server configuration |
| `scripts/wsgi.py` | WSGI entry point |

### Manual Deployment

1. **Install dependencies:**
   ```bash
   cd scripts
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Start with Gunicorn:**
   ```bash
   gunicorn -c gunicorn.conf.py wsgi:app
   ```

3. **Configure Nginx (optional):**
   ```bash
   sudo cp deploy/nginx.conf /etc/nginx/sites-available/stock-monitor
   sudo ln -s /etc/nginx/sites-available/stock-monitor /etc/nginx/sites-enabled/
   sudo nginx -s reload
   ```

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `STOCK_MONITOR_BIND` | `0.0.0.0:5000` | Server bind address |
| `STOCK_MONITOR_WORKERS` | auto | Number of Gunicorn workers |
| `STOCK_MONITOR_LOG_LEVEL` | `info` | Log level |
| `STOCK_MONITOR_PIDFILE` | `/tmp/stock-monitor.pid` | PID file path |

## Ad-Hoc Stock/ETF Analysis

For quick one-off analysis requests (not building the app), see [Ad-Hoc Analysis Guide](references/adhoc-stock-analysis.md). Covers: AKShare data fetching, eastmoney.com browser fallback, common ETF codes, analysis template.

## Notes

- Keep caching enabled to avoid frequent upstream requests.
- Handle empty or delayed market data gracefully.
- Prefer conservative defaults for scan limits and pagination to maintain responsiveness.
- Production deployment uses Gunicorn with multiple workers for better performance.
- Use Nginx as reverse proxy for SSL termination and static file serving.
- Run backtests before deploying new screening strategies to production.
