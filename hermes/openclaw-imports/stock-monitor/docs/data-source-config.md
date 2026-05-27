# 数据源配置指南

本指南介绍股票监控系统的多数据源配置和使用方法。

## 数据源架构

系统支持三个数据源，按优先级自动回退：

| 优先级 | 数据源 | 数据源代码 | 字段完整度 | 特点 |
|--------|--------|------------|------------|------|
| 1 | 东方财富 | `em` | ⭐⭐⭐⭐⭐ | 字段最完整，推荐使用 |
| 2 | 新浪财经 | `sina` | ⭐⭐⭐ | 稳定性好，字段较少 |
| 3 | 腾讯财经 | `tx` | ⭐⭐ | 备用数据源 |

## 代理配置

### 环境变量方式（推荐）

```bash
# 设置代理
export HTTP_PROXY=http://proxy.example.com:8080
export HTTPS_PROXY=http://proxy.example.com:8080

# 运行应用
cd skills/stock-monitor/scripts
python app.py
```

### 配置文件方式

编辑 `scripts/config.py`：

```python
class DataSourceConfig:
    HTTP_PROXY = "http://proxy.example.com:8080"
    HTTPS_PROXY = "http://proxy.example.com:8080"
```

## 缓存配置

系统内置多级缓存机制：

| 数据类型 | 缓存时间 | 配置项 |
|----------|----------|--------|
| 实时行情 | 10秒 | `CACHE_TTL_SPOT` |
| 股票列表 | 5分钟 | `CACHE_TTL_STOCK_LIST` |
| 个股报价 | 8秒 | `CACHE_TTL_QUOTE` |
| 历史数据 | 30分钟 | `CACHE_TTL_HISTORY` |

缓存文件存储在 `.cache/` 目录下。

## 数据源优先级配置

编辑 `scripts/config.py` 调整优先级：

```python
# 实时行情数据源优先级
SPOT_SOURCES = [
    "em",      # 东方财富
    "sina",    # 新浪财经
    "tx",      # 腾讯财经
]

# 历史数据源优先级
HISTORY_SOURCES = [
    "em",      # 东方财富
    "tx",      # 腾讯财经
]
```

## 字段映射说明

### 标准字段

| 字段名 | 说明 | 东方财富 | 新浪财经 | 腾讯财经 |
|--------|------|----------|----------|----------|
| `code` | 股票代码 | ✅ | ✅ | ✅ |
| `name` | 股票名称 | ✅ | ✅ | ✅ |
| `last_price` | 最新价 | ✅ | ✅ | ✅ |
| `change_percent` | 涨跌幅 | ✅ | ✅ | ✅ |
| `turnover_rate` | 换手率 | ✅ | ❌ | ❌ |
| `total_market_value` | 总市值 | ✅ | ❌ | ❌ |
| `circulating_market_value` | 流通市值 | ✅ | ❌ | ❌ |

### 字段回退机制

当优先数据源缺少某些字段时，系统会：
1. 尝试从下一个数据源获取
2. 使用历史数据估算
3. 返回 `None` 表示数据不可用

## 故障排查

### 数据源获取失败

```bash
# 检查网络连接
curl -I http://quote.eastmoney.com

# 测试代理
curl -x http://proxy:port http://quote.eastmoney.com

# 查看日志
tail -f logs/stock-monitor.log
```

### 缓存清理

```bash
# 清理所有缓存
cd skills/stock-monitor
rm -rf .cache/

# 或者通过API刷新
curl http://localhost:5000/api/stocks?page=1&page_size=1
# 自动使用新数据刷新缓存
```

### 数据源切换

当主数据源不可用时，系统会自动切换到备用数据源。可以通过日志查看当前使用的数据源：

```python
# 日志示例
# [INFO] Using data source: em for spot data
# [WARNING] Data source em failed, falling back to sina
```

## 生产环境配置

### Docker 部署

```dockerfile
ENV HTTP_PROXY=http://company-proxy:8080
ENV HTTPS_PROXY=http://company-proxy:8080
```

### Systemd 服务

```ini
[Service]
Environment=HTTP_PROXY=http://proxy:8080
Environment=HTTPS_PROXY=http://proxy:8080
```

## API 使用示例

### 获取股票列表

```bash
curl http://localhost:5000/api/stocks?page=1&page_size=10
```

### 获取个股详情

```bash
curl http://localhost:5000/api/stock/000001
```

### 技术筛选

```bash
# 超卖股票筛选
curl http://localhost:5000/api/screen?oversold=true&scan_limit=100

# 金叉信号筛选  
curl http://localhost:5000/api/screen?golden_cross=true
```

## 监控指标

建议监控以下指标确保系统稳定运行：

| 指标 | 告警阈值 | 说明 |
|------|----------|------|
| 数据源响应时间 | > 5s | 可能网络问题 |
| 缓存命中率 | < 80% | 需要调整缓存策略 |
| 数据源失败率 | > 10% | 检查数据源可用性 |
| 内存使用 | > 1GB | 检查缓存大小 |

## 更新日志

- **2026-03-20**: 初始版本，支持三数据源自动回退
