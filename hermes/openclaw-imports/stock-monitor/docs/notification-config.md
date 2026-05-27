# Stock Monitor 通知配置

## 环境变量设置

复制以下内容到你的 shell 配置文件（如 `~/.zshrc` 或 `~/.bashrc`）：

```bash
# Email 通知配置 (Gmail 示例)
export EMAIL_SMTP_SERVER="smtp.gmail.com"
export EMAIL_SMTP_PORT="587"
export EMAIL_USER="your-email@gmail.com"
export EMAIL_PASSWORD="your-app-password"
export EMAIL_TO="recipient1@example.com,recipient2@example.com"

# 钉钉通知配置
export DINGTALK_WEBHOOK="https://oapi.dingtalk.com/robot/send?access_token=xxxxxxxx"
export DINGTALK_SECRET="SECxxxxxxxx"  # 可选：加签密钥
```

## Gmail 配置说明

1. 开启两步验证
2. 生成应用专用密码：https://myaccount.google.com/apppasswords
3. 使用应用专用密码作为 EMAIL_PASSWORD

## 钉钉机器人配置

1. 打开钉钉群 → 群设置 → 智能群助手 → 添加机器人
2. 选择「自定义」机器人
3. 复制 Webhook URL
4. 如需加签，复制密钥到 DINGTALK_SECRET

## 测试通知

```bash
cd skills/stock-monitor/scripts
source .venv/bin/activate

# 测试通知渠道
python monitor.py --test-notify
```

## 使用方法

### 手动运行（单次扫描）

```bash
# 扫描超卖股票并发送通知
python monitor.py --oversold --notify --once

# 扫描金叉信号
python monitor.py --golden-cross --notify --once

# 扫描多种信号
python monitor.py --oversold --golden-cross --volume-spike 2.0 --notify --once
```

### 持续监控

```bash
# 每 5 分钟扫描一次（仅交易时段）
python monitor.py --oversold --notify --market-hours-only --interval 300

# 仅使用邮件通知
python monitor.py --oversold --notify --notify-email --once

# 仅使用钉钉通知
python monitor.py --oversold --notify --notify-dingtalk --once
```

### Cron 定时任务

```bash
# 编辑 crontab
crontab -e

# 交易日上午 9:35 扫描超卖股票
35 9 * * 1-5 cd /Users/mini/.openclaw/workspace/skills/stock-monitor/scripts && \
  source .venv/bin/activate && \
  python monitor.py --oversold --notify --once >> /tmp/stock-monitor.log 2>&1

# 每小时扫描一次（仅交易时段）
0 10,11,13,14 * * 1-5 cd /Users/mini/.openclaw/workspace/skills/stock-monitor/scripts && \
  source .venv/bin/activate && \
  python monitor.py --golden-cross --oversold --notify --once >> /tmp/stock-monitor.log 2>&1
```

## 命令行参数

| 参数 | 说明 |
|------|------|
| `--oversold` | 超卖筛选（RSI < 30） |
| `--overbought` | 超买筛选（RSI > 70） |
| `--golden-cross` | 金叉筛选 |
| `--death-cross` | 死叉筛选 |
| `--breakout` | 突破筛选 |
| `--breakdown` | 跌破筛选 |
| `--volume-spike RATIO` | 放量筛选（量比阈值） |
| `--scan-limit N` | 扫描股票数量上限 |
| `--min-score N` | 最小分析评分 |
| `--notify` | 发送通知 |
| `--notify-email` | 仅邮件通知 |
| `--notify-dingtalk` | 仅钉钉通知 |
| `--once` | 运行一次后退出 |
| `--interval N` | 持续模式间隔（秒） |
| `--market-hours-only` | 仅在交易时段运行 |
| `--dry-run` | 测试运行（不发送通知） |
| `--test-notify` | 测试通知渠道 |
| `--verbose` | 详细输出 |
| `--json` | JSON 格式输出 |
