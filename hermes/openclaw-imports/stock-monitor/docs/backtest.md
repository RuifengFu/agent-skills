# 回测功能文档

本文档介绍股票监控系统的回测功能，用于验证筛选策略的有效性。

## 功能概述

回测模块 (`backtest.py`) 提供以下功能：

- **单股票回测**: 在单只股票的历史数据上测试策略
- **批量回测**: 在多只股票上并行测试策略
- **绩效指标**: 计算收益率、胜率、最大回撤等指标
- **交易记录**: 详细记录每笔交易的进出点和盈亏

## 核心概念

### 回测引擎 (BacktestEngine)

回测引擎负责执行策略回测，主要参数：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `filters` | ScreenFilters | 必填 | 筛选条件配置 |
| `holding_periods` | int | 5 | 最大持仓周期（天） |
| `stop_loss_pct` | float | 5.0 | 止损百分比 |
| `take_profit_pct` | float | 10.0 | 止盈百分比 |

### 回测结果 (BacktestResult)

回测完成后返回的结果对象，包含以下指标：

#### 基础指标
- `total_trades`: 总交易次数
- `winning_trades`: 盈利交易次数
- `losing_trades`: 亏损交易次数
- `win_rate`: 胜率 (%)

#### 盈亏指标
- `total_pnl`: 总盈亏（金额）
- `total_pnl_pct`: 总盈亏（百分比）
- `avg_pnl_pct`: 平均盈亏百分比
- `avg_win_pct`: 平均盈利百分比
- `avg_loss_pct`: 平均亏损百分比
- `max_win_pct`: 最大单笔盈利
- `max_loss_pct`: 最大单笔亏损

#### 风险指标
- `max_drawdown`: 最大回撤 (%)

## 使用方法

### 1. 基础回测

```python
from backtest import run_screen_backtest
from analyzer import ScreenFilters

# 定义筛选条件
filters = ScreenFilters(
    oversold=True,      # 超卖条件
    golden_cross=True,  # 金叉条件
)

# 运行回测
result = run_screen_backtest(
    stock_code="000001",
    history_df=historical_data,  # DataFrame with OHLCV data
    filters=filters,
    holding_periods=5,
    stop_loss_pct=5.0,
    take_profit_pct=10.0,
)

# 查看结果
print(f"总交易次数: {result.total_trades}")
print(f"胜率: {result.win_rate:.2f}%")
print(f"总收益: {result.total_pnl_pct:.2f}%")
```

### 2. 批量回测

```python
from backtest import batch_backtest, summarize_batch_results

# 准备多只股票的历史数据
stock_histories = {
    "000001": df1,
    "000002": df2,
    "000600": df3,
}

# 批量回测
results = batch_backtest(
    stock_histories,
    filters,
    holding_periods=5,
    stop_loss_pct=5.0,
    take_profit_pct=10.0,
    min_trades=3,  # 最少交易次数才纳入统计
)

# 汇总结果
summary = summarize_batch_results(results)
print(f"测试股票数: {summary['total_stocks_tested']}")
print(f"盈利股票数: {summary['profitable_stocks']}")
print(f"平均胜率: {summary['avg_win_rate']:.2f}%")
```

### 3. 使用回测引擎

```python
from backtest import BacktestEngine

# 创建引擎
engine = BacktestEngine(
    filters=ScreenFilters(oversold=True),
    holding_periods=10,
    stop_loss_pct=3.0,
    take_profit_pct=8.0,
)

# 运行回测
result = engine.run_backtest("000001", history_df, strategy_name="oversold_v1")

# 导出结果为 JSON
json_result = result.to_json(indent=2)
```

## 支持的筛选条件

回测引擎支持 `ScreenFilters` 中定义的所有筛选条件：

| 条件 | 说明 | 回测信号 |
|------|------|----------|
| `oversold` | RSI < 30 | 买入信号 |
| `overbought` | RSI > 70 | 卖出/回避 |
| `golden_cross` | MA5 上穿 MA10 | 买入信号 |
| `death_cross` | MA5 下穿 MA10 | 卖出信号 |
| `volume_spike` | 成交量放量 | 买入信号 |
| `breakout` | 突破20日高点 | 买入信号 |
| `breakdown` | 跌破20日低点 | 卖出信号 |

## 回测规则

### 入场规则

当筛选条件满足时，在当天收盘价建立多头仓位。

### 出场规则

按以下优先级检查出场条件：

1. **止损**: 亏损达到 `stop_loss_pct` 时强制平仓
2. **止盈**: 盈利达到 `take_profit_pct` 时平仓
3. **最大持仓周期**: 达到 `holding_periods` 时平仓
4. **信号消失**: 筛选条件不再满足时平仓

### 特殊处理

- 数据不足（<30天）时跳过该股票
- 回测结束时若有持仓，按最后价格强制平仓
- 计算指标需要至少20根K线

## 示例：验证超卖策略

```python
import pandas as pd
from data_fetcher import get_stock_history
from backtest import run_screen_backtest
from analyzer import ScreenFilters

# 获取历史数据
history = get_stock_history("000001", days=120)

# 定义超卖策略
filters = ScreenFilters(oversold=True)

# 回测
result = run_screen_backtest("000001", history, filters)

# 输出报告
print(f"策略: 超卖反弹")
print(f"回测期间: {result.start_date.date()} ~ {result.end_date.date()}")
print(f"交易次数: {result.total_trades}")
print(f"胜率: {result.win_rate:.1f}%")
print(f"平均收益: {result.avg_pnl_pct:.2f}%")
print(f"最大盈利: {result.max_win_pct:.2f}%")
print(f"最大亏损: {result.max_loss_pct:.2f}%")
print(f"最大回撤: {result.max_drawdown:.2f}%")

# 查看每笔交易详情
for trade in result.trades:
    print(f"{trade.entry_date.date()}: 买入 @ {trade.entry_price:.2f}")
    if trade.exit_date:
        print(f"{trade.exit_date.date()}: 卖出 @ {trade.exit_price:.2f}, 收益: {trade.pnl_pct:.2f}%")
```

## 注意事项

1. **历史数据质量**: 回测结果依赖于历史数据的完整性和准确性
2. **滑点和佣金**: 当前版本未考虑交易成本，实际收益可能略低
3. **幸存者偏差**: 回测使用的是当前仍在交易的股票，可能忽略退市股票
4. **过拟合风险**: 过度优化参数可能导致策略在未来失效

## 未来优化方向

- [ ] 添加交易成本模拟（佣金、印花税、滑点）
- [ ] 支持多因子组合策略
- [ ] 添加 walk-forward 优化
- [ ] 支持多空双向回测
- [ ] 蒙特卡洛模拟验证
