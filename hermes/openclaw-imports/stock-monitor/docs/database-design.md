: 数据库模块设计

## 目标
将股票监控系统的内存缓存替换为 SQLite 持久化存储，支持历史数据积累、回测数据分析和系统重启后数据不丢失。

## 数据模型

### 1. 股票基础信息表 (stocks)
- code: 股票代码 (PRIMARY KEY)
- name: 股票名称
- market: 市场 (SSE/SZSE/BSE)
- created_at: 首次记录时间
- updated_at: 最后更新时间

### 2. 实时行情表 (quotes)
- id: 自增ID (PRIMARY KEY)
- code: 股票代码 (FOREIGN KEY)
- last_price: 最新价
- open_price: 开盘价
- high_price: 最高价
- low_price: 最低价
- prev_close: 昨收
- change: 涨跌额
- change_percent: 涨跌幅
- volume: 成交量
- amount: 成交额
- turnover_rate: 换手率
- total_market_value: 总市值
- circulating_market_value: 流通市值
- timestamp: 时间戳
- created_at: 记录创建时间

### 3. 历史K线数据表 (history)
- id: 自增ID (PRIMARY KEY)
- code: 股票代码 (FOREIGN KEY)
- date: 日期
- open: 开盘价
- high: 最高价
- low: 最低价
- close: 收盘价
- volume: 成交量
- amount: 成交额
- turnover_rate: 换手率
- change_percent: 涨跌幅
- UNIQUE(code, date)

### 4. 分析信号表 (signals)
- id: 自增ID (PRIMARY KEY)
- code: 股票代码 (FOREIGN KEY)
- signal_type: 信号类型 (golden_cross/death_cross/oversold/overbought/etc)
- strength: 信号强度 (strong/medium/weak)
- description: 信号描述
- timestamp: 信号时间
- created_at: 记录创建时间

## API 设计

### StockDatabase 类
- __init__(db_path): 初始化数据库连接
- init_schema(): 创建表结构
- upsert_stock(stock): 插入或更新股票基础信息
- get_stock(code): 获取股票基础信息
- get_all_stocks(): 获取所有股票列表
- save_quote(quote): 保存实时行情
- get_latest_quote(code): 获取最新行情
- get_quote_history(code, days): 获取历史行情
- save_history(code, df): 保存K线历史数据
- get_history(code, days): 获取K线历史数据
- save_signal(code, signal): 保存分析信号
- get_signals(code, limit): 获取信号历史

## 索引设计
- quotes: (code, timestamp), (timestamp)
- history: (code, date), (date)
- signals: (code, signal_type, timestamp)

## 数据清理策略
- quotes: 保留 7 天，自动清理过期数据
- signals: 保留 90 天
- history: 永久保留（用于回测）
