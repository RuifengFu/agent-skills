# Backtesting Guide

## Overview

The backtesting module allows you to validate screening strategies using historical data before deploying them in production. This helps you understand the potential performance and risks of different strategies.

## Quick Start

```bash
cd skills/stock-monitor/scripts
source .venv/bin/activate

# Backtest oversold strategy on a single stock
python backtest_cli.py --code 000001 --oversold --days 120

# Backtest golden cross on multiple stocks
python backtest_cli.py --code 000001,000002,600519 --golden-cross --holding-periods 10

# Batch backtest top 100 stocks with volume spike filter
python backtest_cli.py --top 100 --volume-spike 2.0 --output results.json

# Compare multiple strategies
python backtest_cli.py --compare-strategies --top 50
```

## Command-Line Options

### Stock Selection

| Option | Description |
|--------|-------------|
| `--code` | Comma-separated stock codes (e.g., `000001,000002`) |
| `--top N` | Backtest top N stocks by market cap |
| `--random N` | Randomly select N stocks |

### Filter Options

| Option | Description |
|--------|-------------|
| `--oversold` | RSI < 30 |
| `--overbought` | RSI > 70 |
| `--golden-cross` | MA5 crosses above MA10 |
| `--death-cross` | MA5 crosses below MA10 |
| `--breakout` | Price breaks above 20-day high |
| `--breakdown` | Price falls below 20-day low |
| `--volume-spike RATIO` | Volume ratio threshold (default: 1.5) |

### Backtest Parameters

| Option | Default | Description |
|--------|---------|-------------|
| `--days` | 120 | Historical data days to use |
| `--holding-periods` | 5 | Maximum holding periods (days) |
| `--stop-loss` | 5.0 | Stop loss percentage |
| `--take-profit` | 10.0 | Take profit percentage |
| `--min-trades` | 3 | Minimum trades to include results |

### Output Options

| Option | Description |
|--------|-------------|
| `--output FILE` | Save results to JSON file |
| `--format {table,json}` | Output format |
| `--verbose` | Verbose output |

## Python API

### Single Stock Backtest

```python
from backtest import run_screen_backtest
from analyzer import ScreenFilters
from data_fetcher import get_stock_history

# Get historical data
history_df = get_stock_history("000001", days=120)

# Define filters
filters = ScreenFilters(oversold=True)

# Run backtest
result = run_screen_backtest(
    stock_code="000001",
    history_df=history_df,
    filters=filters,
    holding_periods=5,
    stop_loss_pct=5.0,
    take_profit_pct=10.0,
    strategy_name="oversold_test"
)

# Print results
print(f"Total trades: {result.total_trades}")
print(f"Win rate: {result.win_rate:.1f}%")
print(f"Total P&L: {result.total_pnl_pct:+.2f}%")

# Convert to JSON
json_output = result.to_json()
```

### Batch Backtest

```python
from backtest import batch_backtest, summarize_batch_results
from analyzer import ScreenFilters
from data_fetcher import get_all_stocks, get_stock_history

# Get stock list
all_stocks = get_all_stocks()
top_stocks = all_stocks[:100]

# Fetch historical data
stock_histories = {}
for stock in top_stocks:
    df = get_stock_history(stock.code, days=120)
    if not df.empty:
        stock_histories[stock.code] = df

# Define filters
filters = ScreenFilters(golden_cross=True)

# Run batch backtest
results = batch_backtest(
    stock_histories,
    filters,
    holding_periods=5,
    stop_loss_pct=5.0,
    take_profit_pct=10.0,
    min_trades=3
)

# Summarize results
summary = summarize_batch_results(results)
print(f"Profitable stocks: {summary['profitable_stocks_pct']}%")
print(f"Average win rate: {summary['avg_win_rate']:.1f}%")
```

### Custom Backtest Engine

```python
from backtest import BacktestEngine
from analyzer import ScreenFilters

# Create custom engine
engine = BacktestEngine(
    filters=ScreenFilters(oversold=True, golden_cross=True),
    holding_periods=10,
    stop_loss_pct=3.0,
    take_profit_pct=15.0,
)

# Run backtest
result = engine.run_backtest(
    stock_code="000001",
    history_df=history_df,
    strategy_name="combined_strategy"
)
```

## Backtest Metrics

### Trade Metrics

| Metric | Description |
|--------|-------------|
| `total_trades` | Total number of trades executed |
| `winning_trades` | Number of profitable trades |
| `losing_trades` | Number of losing trades |
| `win_rate` | Percentage of winning trades |

### P&L Metrics

| Metric | Description |
|--------|-------------|
| `total_pnl_pct` | Total P&L percentage across all trades |
| `avg_pnl_pct` | Average P&L per trade |
| `avg_win_pct` | Average profit on winning trades |
| `avg_loss_pct` | Average loss on losing trades |
| `max_win_pct` | Maximum single trade profit |
| `max_loss_pct` | Maximum single trade loss |

### Risk Metrics

| Metric | Description |
|--------|-------------|
| `max_drawdown` | Maximum drawdown from peak |
| `sharpe_ratio` | Risk-adjusted return (placeholder) |

## Trading Logic

### Entry Signals

A position is opened when the screening filters match on a given day.

### Exit Conditions

A position is closed when any of the following conditions are met:

1. **Stop Loss**: Price falls below entry price by `stop_loss_pct`
2. **Take Profit**: Price rises above entry price by `take_profit_pct`
3. **Max Holding Period**: Holding for `holding_periods` days
4. **Exit Signal**: Screening filters no longer match
5. **End of Data**: Historical data ends

## Strategy Comparison

Use `--compare-strategies` to test multiple predefined strategies:

```bash
python backtest_cli.py --compare-strategies --top 50 --days 180
```

This will test:
- Oversold (RSI < 30)
- Overbought (RSI > 70)
- Golden Cross
- Death Cross
- Breakout
- Volume Spike

## Best Practices

1. **Use Sufficient Data**: At least 60-120 days of historical data
2. **Multiple Stocks**: Backtest on multiple stocks to avoid overfitting
3. **Realistic Parameters**: Use stop-loss and take-profit levels you would actually use
4. **Min Trades Filter**: Set `--min-trades` to filter out statistically insignificant results
5. **Compare Strategies**: Test multiple strategies to find the best approach

## Limitations

1. **Historical Data Only**: Past performance doesn't guarantee future results
2. **Slippage Not Modeled**: Assumes execution at closing prices
3. **No Market Impact**: Doesn't account for large orders affecting prices
4. **Limited Fill Simulation**: Assumes immediate fills at signal prices

## Testing

Run the backtest test suite:

```bash
cd skills/stock-monitor
python -m pytest tests/test_backtest.py -v
```
