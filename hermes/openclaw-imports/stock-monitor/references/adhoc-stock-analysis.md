# Ad-Hoc Stock/ETF Analysis (Quick Lookup)

When the user asks for a quick stock or ETF analysis (not building the full monitoring app), use this lighter-weight approach.

## Data Source Priority

1. **vibe-trading MCP** (if tools are callable) — provides structured analysis via `mcp_vibe_trading_get_market_data`, `mcp_vibe_trading_pattern_recognition`, `mcp_vibe_trading_factor_analysis`, etc.
2. **AKShare via Python** — `import akshare as ak` then `ak.fund_etf_hist_em(symbol, period, start_date, end_date)` for ETFs, `ak.stock_zh_a_hist()` for stocks.
3. **Browser scrape from eastmoney.com** — fallback when terminal is slow/unavailable.

## Browser Fallback: eastmoney.com

URL patterns:
- ETF: `https://quote.eastmoney.com/{sh|sz}{code}.html`
  - Shanghai (sh): codes starting with 5 (e.g., 512480)
  - Shenzhen (sz): codes starting with 1 (e.g., 159995)
- Stock: `https://quote.eastmoney.com/{sh|sz}{code}.html`

Data available from the page snapshot (no JS execution needed):
- Real-time price, change %, open/high/low/prev-close
- Volume, turnover rate (换手率), amplitude (振幅)
- Volume ratio (量比) — indicates buying/selling pressure
- Intraday bid/ask data

Data NOT directly available from snapshot (need K-line page or API):
- Moving averages (MA5/10/20/60)
- MACD, RSI, KDJ, BOLL indicators
- Historical price series for backtesting

## Common A-Share ETFs

| Name | Code | Exchange |
|------|------|----------|
| 芯片ETF华夏 | 159995 | SZ |
| 半导体ETF国联安 | 512480 | SH |
| 科创50ETF | 588000 | SH |
| 创业板ETF | 159915 | SZ |
| 沪深300ETF | 510300 | SH |
| 中证500ETF | 510500 | SH |

## Analysis Template

When presenting analysis to the user, structure it as:
1. Real-time quote summary (price, change, volume stats)
2. Technical position (support/resistance from recent price action)
3. Short-term outlook (1-3 day)
4. Medium-term outlook (1-2 week)
5. Risk disclaimer

## Pitfalls

- Terminal commands with `akshare` often timeout (30s+) due to network/data source issues — don't retry more than once, fall back to browser.
- eastmoney.com pages are JS-heavy; the snapshot captures the initial table data but not interactive charts. For chart-based analysis, need to extract from the K-line data API directly.
- Shanghai ETFs use `sh` prefix, Shenzhen use `sz` — check the first digit of the code.
- ETF names on eastmoney include the fund company name (e.g., "芯片ETF华夏", "半导体ETF国联安").
