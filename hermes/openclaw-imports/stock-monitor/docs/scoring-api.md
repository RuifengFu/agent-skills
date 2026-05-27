# Scoring API Documentation

## 概述

多因子评分系统对A股股票进行机构级综合评分，融合主力资金流向和技术指标。

**核心公式**：
```
总评分 = 主力信号得分 × 权重1 + 趋势强度得分 × 权重2 + 量价配合得分 × 权重3 + 情绪得分 × 权重4
```

每个因子得分范围为 0-100，总评分范围为 0-100。

---

## 评分策略 Presets

系统内置 4 种评分策略预设，可通过 `strategy` 参数切换：

### 1. institutional（机构跟随）

**默认策略**，专注检测机构主力建仓信号。

| 因子 | 权重 | 说明 |
|------|------|------|
| 主力信号 | 40% | 主力净流入、连续积累天数、主力占比 |
| 趋势强度 | 25% | 均线多头、BOLL位置、KDJ趋势 |
| 量价配合 | 20% | 量比健康区间、RSI强弱区、MACD动量 |
| 情绪 | 15% | 换手率健康度、涨跌幅动量 |

**适用场景**：选机构持续流入、均线多头排列的股票，机构建仓票、趋势白马股。

### 2. momentum（动量策略）

偏重短期趋势和量价配合，捕捉动量爆发。

| 因子 | 权重 | 说明 |
|------|------|------|
| 主力信号 | 15% | 次要参考 |
| 趋势强度 | 40% | 核心因子 |
| 量价配合 | 35% | 核心因子 |
| 情绪 | 10% | 辅助参考 |

**适用场景**：追强势股、突破形态、短线动量交易。

### 3. value（价值潜伏）

专注低价积累型标的，适合左侧布局。

| 因子 | 权重 | 说明 |
|------|------|------|
| 主力信号 | 45% | 核心因子 |
| 趋势强度 | 20% | 辅助因子 |
| 量价配合 | 10% | 辅助因子 |
| 情绪 | 25% | 重要因子 |

**适用场景**：潜伏还未启动的价值股、机构悄悄吸筹的股票。

### 4. technical（纯技术）

不依赖资金流数据，纯技术指标评分。

| 因子 | 权重 | 说明 |
|------|------|------|
| 主力信号 | 0% | 不计入 |
| 趋势强度 | 45% | 核心因子 |
| 量价配合 | 35% | 核心因子 |
| 情绪 | 20% | 辅助因子 |

**适用场景**：资金流数据缺失或不稳定的市场环境。

---

## API Endpoints

### `GET /api/score/strategies`

列出所有可用的评分策略预设。

**响应示例**：

```json
{
  "ok": true,
  "count": 4,
  "strategies": [
    {
      "id": "institutional",
      "name": "机构跟随 (Institutional)",
      "description": "默认策略，专注机构主力信号...",
      "weights": {
        "main_flow": 0.40,
        "trend": 0.25,
        "volume_price": 0.20,
        "sentiment": 0.15
      },
      "suitable_for": "机构建仓票、趋势白马股",
      "tags": ["institutional", "主力", "机构"]
    }
  ]
}
```

---

### `POST /api/score/stock`

对单只股票进行评分（POST 版本，支持自定义权重和策略选择）。

**请求体**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `code` | string | ✅ | 股票代码（如 `000001`） |
| `name` | string | ❌ | 股票名称（可省略，自动获取） |
| `strategy` | string | ❌ | 策略预设 ID（`institutional`/`momentum`/`value`/`technical`） |
| `weights` | object | ❌ | 自定义权重（覆盖 `strategy`） |
| `days` | int | ❌ | 指标计算用历史天数（默认 90） |

**权重对象格式**：

```json
{
  "main_flow": 0.40,
  "trend": 0.25,
  "volume_price": 0.20,
  "sentiment": 0.15
}
```

> 权重会被自动归一化（总和为 1），支持传入任意比例值。

**响应示例**（成功）：

```json
{
  "ok": true,
  "code": "000001",
  "name": "平安银行",
  "total_score": 78.5,
  "main_score": 82.3,
  "trend_score": 75.1,
  "volume_price_score": 80.2,
  "sentiment_score": 71.4,
  "factors": {
    "main_flow_score": 25.8,
    "main_flow_5d_score": 18.2,
    "accumulation_days_score": 14.5,
    "main_pct_score": 16.8,
    "volume_main_ratio_score": 7.0,
    "ma_alignment_score": 26.0,
    "boll_position_score": 22.5,
    "kdj_trend_score": 26.5,
    "price_volume_health_score": 30.0,
    "rsi_strength_score": 35.0,
    "macd_momentum_score": 15.2,
    "turnover_health_score": 35.0,
    "change_momentum_score": 36.4
  },
  "main_signals": {
    "main_net_flow": 500000000.0,
    "main_net_flow_pct": 15.0,
    "main_net_flow_5d": 2000000000.0,
    "main_accumulation_days": 7,
    "is_main_accumulating": true
  },
  "indicators": {
    "close": 10.5,
    "rsi14": 55.0,
    "k": 65.0,
    "d": 60.0,
    "macd_hist": 0.05,
    "ma5": 10.2,
    "ma10": 10.0,
    "ma20": 9.8,
    "ma60": 9.5
  },
  "rank": null,
  "scored_at": "2026-04-07 13:30:00",
  "strategy": "institutional",
  "weights_source": "preset"
}
```

**错误响应**：

- `400 Bad Request`：缺少必要参数或权重格式错误
- `404 Not Found`：股票代码无历史数据

---

### `POST /api/score/custom`

使用完全自定义权重对多只股票评分。

**请求体**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `codes` | array[string] | ✅ | 股票代码列表（最多 50 个） |
| `weights` | object | ✅ | 自定义权重（4 个因子必须全部提供） |
| `strategy` | string | ❌ | 基础策略（提供此值时 weights 可省略，缺失 key 用策略默认值填充） |
| `days` | int | ❌ | 历史天数（默认 90） |

**示例请求**：

```bash
curl -X POST http://localhost:5001/api/score/custom \
  -H "Content-Type: application/json" \
  -d '{
    "codes": ["000001", "000002", "600519"],
    "weights": {
      "main_flow": 0.50,
      "trend": 0.25,
      "volume_price": 0.15,
      "sentiment": 0.10
    }
  }'
```

**响应**：

```json
{
  "ok": true,
  "count": 3,
  "weights_applied": {
    "main_flow": 0.50,
    "trend": 0.25,
    "volume_price": 0.15,
    "sentiment": 0.10
  },
  "results": [
    {
      "code": "600519",
      "name": "贵州茅台",
      "total_score": 82.3,
      "main_score": 45.2,
      "trend_score": 88.1,
      "volume_price_score": 75.5,
      "sentiment_score": 70.2,
      "rank": 1,
      "scored_at": "2026-04-07 13:30:00"
    }
  ]
}
```

---

### `GET /api/score/<code>`

获取单只股票的评分（GET 快捷接口，等价于 `POST /api/score/stock` with `code` in URL）。

**参数**：无请求体，股票代码在 URL 路径中。

---

### `POST /api/score/batch`

批量评分接口（最多 50 只股票）。

**请求体**：

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `codes` | array[string] | ✅ | 股票代码列表 |
| `weights` | object | ❌ | 自定义权重 |

**响应**：返回按 `total_score` 降序排列的结果数组。

---

### `GET /api/score/top`

获取市场评分最高的 N 只股票。

**参数**（Query String）：

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `top` | int | 20 | 返回前 N 名（最大 50） |
| `scan_limit` | int | 100 | 扫描股票池大小（最大 500） |

**响应**：

```json
{
  "ok": true,
  "scanned": 100,
  "top_n": 20,
  "results": [...]
}
```

---

## 评分因子详解

### 主力信号（权重可配置，默认 40%）

| 子因子 | 权重（占主力信号） | 计算逻辑 |
|--------|-------------------|----------|
| 主力净流入绝对额 | 30% | log10(净流入额+1) × 9，流出按 50% 惩罚 |
| 5日累计净流入 | 20% | 5日累计/10亿 × 50，流出按 70% 惩罚 |
| 连续积累天数 | 15% | 最多10天，每多一天+10分 |
| 主力净流入占比 | 20% | 0-20% 线性递增，>20% 开始扣分 |
| 成交量主力占比 | 15% | 0-30% 线性，>30% 开始扣分 |

### 趋势强度（权重可配置，默认 25%）

| 子因子 | 权重（占趋势） | 计算逻辑 |
|--------|--------------|----------|
| 均线多头排列 | 35% | 价格站上均线的数量 + 金叉形态加分 |
| BOLL 位置 | 30% | 价格在 BOLL 中上轨（40-80 位）得高分 |
| KDJ 趋势 | 35% | K>D 加50分，K>50 加30分，J 值区间加分 |

### 量价配合（权重可配置，默认 20%）

| 子因子 | 权重（占量价） | 计算逻辑 |
|--------|--------------|----------|
| 量比健康 | 30% | 1.0-3.0x 得满分，过低/过高扣分 |
| RSI强弱 | 35% | 40-65 健康积累区得满分 |
| MACD动量 | 35% | 红柱（正值）得高分，绿柱按比例扣分 |

### 情绪（权重可配置，默认 15%）

| 子因子 | 权重（占情绪） | 计算逻辑 |
|--------|--------------|----------|
| 换手率健康 | 50% | 3-8% 得满分，过低/过高扣分 |
| 涨跌幅动量 | 50% | 2%-7% 得满分，负向+1% 扣20%分 |

---

## CLI 使用

### 批量评分

```bash
# 评分前 20 只股票（默认 institutional 策略）
python scripts/score_cli.py --top 20

# 使用 momentum 策略
python scripts/score_cli.py --top 50 --strategy momentum

# 使用自定义权重
python scripts/score_cli.py --top 30 \
  --weights '{"main_flow":0.5,"trend":0.3,"volume_price":0.15,"sentiment":0.05}'

# 导出到 JSON 文件
python scripts/score_cli.py --top 50 --output top50_momentum.json --verbose

# 对特定股票列表评分
python scripts/score_cli.py --codes 000001 000002 600519 --strategy value

# 从文件读取股票代码
python scripts/score_cli.py --codes-file my_watchlist.txt --strategy technical

# 列出所有策略
python scripts/score_cli.py --list-strategies
```

### CLI 参数说明

| 参数 | 说明 |
|------|------|
| `--top N` | 对市场前 N 只股票评分 |
| `--codes CODE [CODE...]` | 指定股票代码列表 |
| `--codes-file FILE` | 从文件读取股票代码（每行一个，# 开头为注释） |
| `--strategy NAME` | 评分策略（默认 institutional） |
| `--weights JSON` | 自定义权重 JSON |
| `--output FILE` | 输出文件路径（JSON 格式） |
| `--days N` | 历史数据天数（默认 90） |
| `--scan-limit N` | Top-N 模式下扫描上限（默认 100） |
| `--max-workers N` | 并行工作线程数（默认 20） |
| `--verbose, -v` | 打印详细进度 |

---

## HTTP 状态码

| 状态码 | 含义 |
|--------|------|
| 200 | 成功 |
| 400 | 请求参数错误（缺少字段、权重无效、超过限制） |
| 404 | 股票代码无数据 |
| 500 | 服务器内部错误（数据获取失败等） |
| 504 | 超时（分析超时 10 秒） |
