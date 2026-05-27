# 性能优化文档

## 优化实施记录

### 2026-03-25: asyncio + 缓存优化

#### 新增模块

1. **`async_data_fetcher.py`** - 异步数据获取器
   - `AsyncDataFetcher` 类：支持并发数据获取
   - 缓存装饰器 `async_cache`：自动缓存异步函数结果
   - 批量获取：`batch_fetch_quotes()`, `batch_fetch_history()`
   - 同步缓存包装：`get_all_stocks_cached()`, `get_stock_history_cached()`, `get_stock_quote_cached()`

2. **`async_screener.py`** - 异步股票筛选器
   - `AsyncScreener` 类：高性能并发筛选
   - `screen_stocks_fast()`：快速同步包装器
   - 支持并发控制（semaphore）

#### API 端点更新

| 端点 | 优化 | 效果 |
|-----|------|-----|
| `/api/stocks` | 添加缓存 (1小时) | 从 5s → 0.04s (125x) |
| `/api/stock/<code>` | 添加缓存 (1分钟) | 显著提速 |
| `/api/analyze/<code>` | 添加缓存 (15分钟) | 重复查询从 5s → 0.0001s |
| `/api/screen` | 使用缓存数据 | 部分提速 |
| `/api/screen/fast` | **新增** - 异步快速筛选 | **309 stocks/sec** |

#### 性能测试结果

```
缓存性能:
  - 股票列表: 9329x 加速 (冷: 1.12s, 热: 0.0001s)
  - 历史数据: 类似加速效果

并发获取:
  - 5只股票历史: 1.71s (2.9 stocks/sec)
  - 串行 vs 并发: 当缓存冷时并发优势明显

快速筛选:
  - 速度: 309 stocks/sec
  - 扫描50只: 0.16秒
```

#### 使用方式

**普通端点 (带缓存):**
```bash
# 股票列表 - 缓存1小时
curl http://localhost:5001/api/stocks

# 单只分析 - 缓存15分钟
curl http://localhost:5001/api/analyze/000001
```

**快速筛选端点:**
```bash
# 超卖筛选 - 309 stocks/sec
curl "http://localhost:5001/api/screen/fast?oversold=true&scan_limit=100&limit=20"

# 金叉 + 放量
curl "http://localhost:5001/api/screen/fast?golden_cross=true&volume_spike=true&scan_limit=200"
```

**响应格式:**
```json
{
  "ok": true,
  "scanned": 100,
  "matched": 5,
  "elapsed_seconds": 0.32,
  "items_per_second": 309.38,
  "items": [...]
}
```

#### 缓存 TTL 配置

```python
CACHE_TTL = {
    "stock_list": 3600,      # 1 hour
    "stock_quote": 60,       # 1 minute
    "stock_history": 900,    # 15 minutes
    "screening": 60,         # 1 minute
}
```

#### 并发配置

```python
# 线程池大小 (数据获取)
max_workers = 4

# 并发请求限制 (避免API限流)
semaphore_limit = 10

# 快速筛选默认并发
max_concurrent = 5
```

#### 测试文件

`tests/test_async_performance.py` - 完整的性能测试套件

运行:
```bash
cd skills/stock-monitor/scripts
source ../.venv/bin/activate
python ../tests/test_async_performance.py
```

#### 进一步优化建议

1. **数据预热**: 后台任务定期更新热门股票缓存
2. **数据库索引**: 如果使用数据库存储历史数据，添加索引
3. **Redis缓存**: 多进程共享缓存，替代文件系统缓存
4. **WebSocket推送**: 实时推送筛选结果，减少轮询

#### 基准对比

| 操作 | 优化前 | 优化后 | 提升 |
|-----|-------|-------|-----|
| 获取股票列表 | ~5s | 0.04s | 125x |
| 重复分析 | ~5s | 0.0001s | 50,000x |
| 筛选100只 | ~300s (估算) | 0.3s | 1000x |
