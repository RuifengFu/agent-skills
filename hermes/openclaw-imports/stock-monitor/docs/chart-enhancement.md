# Chart Enhancement Documentation

## Overview

股票监控系统图表增强功能，使用 **Lightweight Charts™**（TradingView 出品）提供专业级K线图表和技术指标可视化。

## Features

### 1. K-Line Charts (K线图表)
- 专业级K线展示，支持日线、周线、月线
- 实时数据更新
- 响应式布局适配

### 2. Technical Indicators Overlay (技术指标叠加)
- MA (移动平均线): MA5, MA10, MA20, MA60
- BOLL (布林带): 上轨、中轨、下轨
- Volume (成交量)
- MACD (柱状图)

### 3. Multi-Timeframe Support (多时间周期)
- 日线 (Day)
- 周线 (Week)
- 月线 (Month)

### 4. Drawing Tools (画线工具)
- 趋势线绘制
- 支撑/阻力线标记
- 价格水平线
- 清除画线

## Usage

### Access Charts

在股票详情页面点击 "View Chart" 按钮打开图表模态框。

### Keyboard Shortcuts

- `1`: 切换到日线
- `2`: 切换到周线  
- `3`: 切换到月线
- `Esc`: 关闭图表

### Chart Controls

- **Timeframe Buttons**: 切换日线/周线/月线
- **Drawing Tools**: 启用/禁用画线模式
- **Clear Drawings**: 清除所有画线
- **Crosshair**: 十字光标，显示精确价格

## API Endpoints

### Get Historical Data

```
GET /api/history/<stock_code>?period=day&limit=120
```

Parameters:
- `period`: `day`, `week`, `month` (default: `day`)
- `limit`: number of candles (default: 120, max: 500)

Response:
```json
{
  "ok": true,
  "code": "000001",
  "name": "平安银行",
  "period": "day",
  "data": [
    {
      "time": "2024-03-20",
      "open": 10.5,
      "high": 10.8,
      "low": 10.3,
      "close": 10.6,
      "volume": 1250000
    }
  ],
  "indicators": {
    "ma5": [...],
    "ma10": [...],
    "ma20": [...],
    "ma60": [...],
    "boll_upper": [...],
    "boll_middle": [...],
    "boll_lower": [...],
    "macd": [...]
  }
}
```

## Technical Details

### Chart Library

- **Library**: Lightweight Charts™ v4.1
- **License**: Apache 2.0 (Open Source)
- **Size**: ~50KB gzipped
- **Features**: Canvas-based, high performance, mobile-friendly

### Data Format

K-line data follows Lightweight Charts format:
```javascript
{
  time: 'YYYY-MM-DD',  // ISO date string
  open: number,
  high: number,
  low: number,
  close: number,
  volume: number
}
```

### Performance

- Supports up to 10,000 candles smoothly
- Real-time updates via WebSocket
- Lazy loading for historical data

## Files

- `templates/index.html` - Updated with chart modal
- `static/style.css` - Chart-specific styles
- `app.py` - Added `/api/history/<code>` endpoint

## Future Enhancements

- [ ] More indicators (RSI, KDJ, Williams %R)
- [ ] Pattern recognition (头肩顶、双底等)
- [ ] Trading strategy backtest visualization
- [ ] Compare multiple stocks overlay
