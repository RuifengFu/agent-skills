# WebSocket 实时数据文档

股票监控系统现已支持 WebSocket 实时数据推送，大幅降低行情数据延迟。

## 功能特性

- **实时行情推送**: 订阅股票后自动接收价格变动
- **大盘快照**: 每 5 秒广播全市场统计信息
- **自动重连**: 客户端断线后自动重新连接
- **交易时段控制**: 可选择只在交易时段推送数据

## 快速开始

### 1. 安装依赖

```bash
cd skills/stock-monitor/scripts
pip install -r requirements.txt
```

### 2. 启动支持 WebSocket 的服务

**开发模式**（自动支持 WebSocket）:
```bash
cd scripts
python wsgi.py
```

**生产模式**（使用 eventlet）:
```bash
cd scripts
export USE_EVENTLET=1
gunicorn -c gunicorn.conf.py wsgi:app
```

### 3. 访问前端

打开浏览器访问 `http://localhost:5000`

## WebSocket API

### 客户端事件

| 事件 | 数据 | 说明 |
|------|------|------|
| `connect` | - | 连接服务器 |
| `subscribe` | `{"codes": ["000001", "000002"]}` | 订阅股票实时数据 |
| `unsubscribe` | `{"codes": ["000001"]}` | 取消订阅 |
| `get_quote` | `{"codes": ["000001"]}` | 一次性获取行情 |

### 服务器事件

| 事件 | 数据 | 说明 |
|------|------|------|
| `connected` | `{"status": "ok", "client_id": "xxx"}` | 连接成功 |
| `subscribed` | `{"codes": [...]}` | 订阅确认 |
| `market_snapshot` | 大盘统计 | 每 5 秒广播 |
| `quotes_update` | 股票行情数组 | 订阅股票更新 |
| `error` | `{"message": "..."}` | 错误信息 |

### market_snapshot 数据格式

```json
{
  "timestamp": "2026-03-24T17:30:00",
  "total_stocks": 5490,
  "up_count": 3200,
  "down_count": 2100,
  "flat_count": 190,
  "limit_up": 85,
  "limit_down": 12,
  "top_gainers": [
    {"code": "000001", "name": "平安银行", "change_percent": 10.02},
    ...
  ],
  "top_losers": [
    {"code": "000002", "name": "万科A", "change_percent": -9.98},
    ...
  ]
}
```

### quotes_update 数据格式

```json
{
  "quotes": [
    {
      "code": "000001",
      "name": "平安银行",
      "price": 12.58,
      "change": 0.15,
      "change_percent": 1.21,
      "volume": 125800,
      "amount": 1582000,
      "high": 12.65,
      "low": 12.40,
      "open": 12.45,
      "prev_close": 12.43,
      "turnover_rate": 1.25,
      "market_value": 2500000000,
      "timestamp": "2026-03-24T17:30:00"
    }
  ]
}
```

## 前端使用示例

```javascript
// 连接 WebSocket
const socket = io(window.location.origin);

// 监听连接事件
socket.on('connect', () => {
  console.log('Connected:', socket.id);
});

// 订阅股票
socket.emit('subscribe', { codes: ['000001', '000002'] });

// 接收实时行情
socket.on('quotes_update', (data) => {
  data.quotes.forEach(quote => {
    console.log(`${quote.code}: ${quote.price} (${quote.change_percent}%)`);
  });
});

// 接收大盘快照
socket.on('market_snapshot', (data) => {
  console.log(`涨跌分布: ${data.up_count} / ${data.down_count}`);
});
```

## 配置选项

### 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `USE_EVENTLET` | - | 启用 eventlet worker（WebSocket 必需） |
| `WEBSOCKET_ENABLED` | - | 同上 |
| `STOCK_MONITOR_BIND` | `0.0.0.0:5001` | 服务器绑定地址 |
| `STOCK_MONITOR_WORKERS` | auto | Gunicorn worker 数量 |

### DataPublisher 配置

在 `data_publisher.py` 中修改：

```python
publisher = DataPublisher(
    poll_interval=5.0,        # 数据轮询间隔（秒）
    market_hours_only=True,   # 是否只在交易时段推送
)
```

## 架构设计

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Client    │◄───►│  Socket.IO  │◄───►│ DataPublisher│
│  (Browser)  │     │   Server    │     │  (Background)│
└─────────────┘     └─────────────┘     └──────┬──────┘
                                                │
                                         ┌──────┴──────┐
                                         │  Data Source │
                                         │  (AKShare)   │
                                         └──────────────┘
```

1. **DataPublisher**: 后台线程定时轮询数据源
2. **Socket.IO Server**: 接收客户端连接，广播数据
3. **Client**: 订阅感兴趣的股票，接收推送

## 性能优化

- 数据缓存：使用 `data_fetcher.py` 的缓存机制
- 变化检测：只推送变化的数据
- 批量广播：一次推送多个股票数据
- 连接管理：自动清理断开连接的订阅

## 故障排除

### WebSocket 连接失败

1. 检查是否安装了 eventlet: `pip install eventlet`
2. 确认启动了 eventlet worker: `export USE_EVENTLET=1`
3. 检查防火墙是否放行端口

### 数据不更新

1. 确认在交易时段（9:30-11:30, 13:00-15:00）
2. 检查浏览器控制台是否有错误
3. 查看服务器日志确认数据发布器运行正常

### 内存占用过高

- 减少 `poll_interval` 间隔
- 限制客户端订阅数量
- 定期重启服务
