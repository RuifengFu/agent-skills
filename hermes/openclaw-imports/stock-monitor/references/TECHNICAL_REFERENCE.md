# 股票监控系统技术参考

## 数据源 API

### AKShare 常用接口

```python
import akshare as ak

# 获取A股实时行情
df = ak.stock_zh_a_spot_em()

# 获取个股历史数据
df = ak.stock_zh_a_hist(symbol="000001", period="daily", adjust="qfq")

# 获取股票列表
df = ak.stock_info_a_code_name()
```

### 东方财富 API 端点

```
实时行情: http://82.push2.eastmoney.com/api/qt/clist/get
历史数据: http://push2his.eastmoney.com/api/qt/stock/kline/get
```

## 技术指标公式

### MA 移动平均线
```
MA(N) = SUM(CLOSE, N) / N
```

### MACD
```
DIF = EMA(12) - EMA(26)
DEA = EMA(DIF, 9)
MACD = (DIF - DEA) * 2
```

### RSI
```
RSI(N) = 100 - 100 / (1 + RS)
RS = 平均上涨幅度 / 平均下跌幅度
```

### KDJ
```
RSV(N) = (CLOSE - LOW_N) / (HIGH_N - LOW_N) * 100
K = SMA(RSV, 3, 1)
D = SMA(K, 3, 1)
J = 3K - 2D
```

### BOLL 布林带
```
MID = MA(N)
UPPER = MID + 2 * STD(N)
LOWER = MID - 2 * STD(N)
```

## 买卖信号规则

### 金叉/死叉
- MACD 金叉: DIF 上穿 DEA
- MACD 死叉: DIF 下穿 DEA
- KDJ 金叉: K 上穿 D
- KDJ 死叉: K 下穿 D

### 超买/超卖
- RSI > 80: 超买
- RSI < 20: 超卖
- KDJ J > 100: 超买
- KDJ J < 0: 超卖

### 均线关系
- 多头排列: MA5 > MA10 > MA20 > MA60
- 空头排列: MA5 < MA10 < MA20 < MA60

## 性能优化

1. 使用本地缓存减少 API 调用
2. 分批获取数据避免超时
3. 使用异步请求提高并发
4. 缓存历史数据，只更新最新数据
