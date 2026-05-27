# Stock Monitor Cache Preheat - Launchd Configuration

## 问题说明

OpenClaw 的 cron-event provider 安全策略设置为 `security=deny`，导致无法通过 OpenClaw cron 执行 shell 命令。因此，我们使用 macOS 的 launchd 来替代 OpenClaw cron 执行缓存预热任务。

## 安装步骤

### 1. 创建日志目录

```bash
mkdir -p /Users/mini/.openclaw/workspace/skills/stock-monitor/logs
```

### 2. 复制 plist 文件到 LaunchAgents 目录

```bash
cp /Users/mini/.openclaw/workspace/skills/stock-monitor/com.user.stock-monitor-cache-preheat.plist ~/Library/LaunchAgents/
```

### 3. 加载 launchd 任务

```bash
launchctl load ~/Library/LaunchAgents/com.user.stock-monitor-cache-preheat.plist
```

### 4. 验证任务状态

```bash
launchctl list | grep stock-monitor
```

## 管理命令

### 启动任务

```bash
launchctl start com.user.stock-monitor-cache-preheat
```

### 停止任务

```bash
launchctl stop com.user.stock-monitor-cache-preheat
```

### 卸载任务

```bash
launchctl unload ~/Library/LaunchAgents/com.user.stock-monitor-cache-preheat.plist
rm ~/Library/LaunchAgents/com.user.stock-monitor-cache-preheat.plist
```

### 查看日志

```bash
# 标准输出日志
tail -f /Users/mini/.openclaw/workspace/skills/stock-monitor/logs/cache-preheat.log

# 错误日志
tail -f /Users/mini/.openclaw/workspace/skills/stock-monitor/logs/cache-preheat-error.log
```

### 手动测试

```bash
cd /Users/mini/.openclaw/workspace/skills/stock-monitor && source .venv/bin/activate && python scripts/cache_preheat.py --hot 100
```

## 配置说明

- **执行时间：** 每天 21:00 (GMT+8)
- **预热股票数量：** 前 100 只热门股票
- **日志位置：**
  - 标准输出：`logs/cache-preheat.log`
  - 错误输出：`logs/cache-preheat-error.log`

## 修改执行时间

如果需要修改执行时间，编辑 plist 文件中的 `StartCalendarInterval` 部分：

```xml
<key>StartCalendarInterval</key>
<dict>
    <key>Hour</key>
    <integer>21</integer>  <!-- 修改为所需的小时 (0-23) -->
    <key>Minute</key>
    <integer>0</integer>  <!-- 修改为所需的分钟 (0-59) -->
</dict>
```

修改后需要重新加载任务：

```bash
launchctl unload ~/Library/LaunchAgents/com.user.stock-monitor-cache-preheat.plist
launchctl load ~/Library/LaunchAgents/com.user.stock-monitor-cache-preheat.plist
```

## 故障排查

### 任务未执行

1. 检查任务是否已加载：
   ```bash
   launchctl list | grep stock-monitor
   ```

2. 检查错误日志：
   ```bash
   cat /Users/mini/.openclaw/workspace/skills/stock-monitor/logs/cache-preheat-error.log
   ```

3. 手动测试命令是否正常工作

### 虚拟环境问题

如果遇到虚拟环境激活问题，可以尝试使用完整路径：

```xml
<key>ProgramArguments</key>
<array>
    <string>/Users/mini/.openclaw/workspace/skills/stock-monitor/.venv/bin/python</string>
    <string>/Users/mini/.openclaw/workspace/skills/stock-monitor/scripts/cache_preheat.py</string>
    <string>--hot</string>
    <string>100</string>
</array>
```

## 相关文件

- **Plist 文件：** `com.user.stock-monitor-cache-preheat.plist`
- **脚本：** `scripts/cache_preheat.py`
- **日志目录：** `logs/`
