---
name: ralph-loop
description: |
  Ralph Loop 任务调度系统。让 AI Agent 从任务列表中循环取活干，直到列表为空。
  
  触发场景：
  (1) 用户说 "启动 Ralph Loop" 或 "开始任务循环"
  (2) 用户想批量执行多个任务
  (3) 用户需要并行运行多个 Agent 实例
  
metadata:
  openclaw:
    emoji: "🔄"
    category: automation
    requires:
      bins: ["git", "openclaw"]
---

# Ralph Loop 任务调度系统

## 概述

Ralph Loop 是一个任务调度系统，让 AI Agent 自动从任务队列中取活干，直到队列为空。

核心思想：
> "只要列表里有活，Agent 就一直干下去。"

## 快速开始

### 1. 添加任务

```bash
cd skills/ralph-loop/scripts

# 添加任务
python3 queue.py add --name "登录功能" --command "实现用户登录功能" --priority high
python3 queue.py add --name "单元测试" --command "编写单元测试" --priority medium

# 查看任务列表
python3 queue.py list

# 查看统计
python3 queue.py stats
```

### 2. 启动调度

```bash
# 单 worker 模式
python3 dispatcher.py --max-workers 1

# 并行模式（4个 worker）
python3 dispatcher.py --max-workers 4

# 自定义配置
python3 dispatcher.py \
  --max-workers 4 \
  --task-timeout 600 \
  --poll-interval 2
```

### 3. 监控进度

```bash
# 查看状态
python3 monitor.py status

# 实时监控
python3 monitor.py watch
```

## 命令参考

### queue.py - 任务队列管理

```bash
python3 queue.py add --name <名称> --command <命令> [--priority high|medium|low]
python3 queue.py list [--status pending|running|completed|failed|all]
python3 queue.py delete <task-id>
python3 queue.py stats
python3 queue.py clear
```

### dispatcher.py - 调度器

```bash
python3 dispatcher.py [选项]

选项:
  --queue-file      任务队列文件路径
  --max-workers     最大并行 worker 数 (默认: 4)
  --poll-interval   调度轮询间隔秒数 (默认: 1.0)
  --task-timeout    单任务超时秒数 (默认: 3600)
  --repo-root       Git 仓库根目录
  --worktree-root   Worktree 存储目录
  --openclaw-bin    OpenClaw 可执行文件路径
  --json-summary    输出 JSON 格式摘要
```

### monitor.py - 监控

```bash
python3 monitor.py status    # 当前状态
python3 monitor.py watch     # 实时监控
python3 monitor.py log [N]   # 最近 N 条日志
python3 monitor.py stats     # 统计信息
```

## 任务状态流转

```
pending → running → completed
                ↘ failed
```

## 配置选项

| 选项 | 默认值 | 说明 |
|------|--------|------|
| `max-workers` | 4 | 最大并行 worker 数 |
| `task-timeout` | 3600 | 单任务超时（秒） |
| `poll-interval` | 1.0 | 调度轮询间隔（秒） |

## 文件结构

```
ralph-loop/
├── SKILL.md              # 本文件
├── scripts/
│   ├── queue.py          # 任务队列管理 (458 行)
│   ├── dispatcher.py     # 调度器 (409 行)
│   ├── worker.py         # Worker 管理 (593 行)
│   └── monitor.py        # 监控 (443 行)
├── references/
│   └── ARCHITECTURE.md   # 架构设计
└── templates/
    └── tasks.json        # 任务队列文件
```

## 高级用法

### Git Worktree 并行隔离

每个 worker 在独立的 git worktree 中运行，避免冲突：

```bash
# 手动创建 worktree
git worktree add .worktrees/worker-1 -b worker-1

# 在 worktree 中执行任务
cd .worktrees/worker-1
openclaw -p "任务描述" --dangerously-skip-permissions
```

### Python API

```python
from queue import TaskQueue, TaskPriority

# 创建队列
queue = TaskQueue()

# 添加任务
task_id = queue.add_task("任务名", "任务命令", TaskPriority.HIGH)

# 获取待执行任务
pending = queue.get_pending_tasks()

# 更新任务状态
queue.update_task(task_id, status="running", worker_id="worker-001")
queue.complete_task(task_id, result={"stdout": "完成"})
```

## 最佳实践

1. **任务粒度**：每个任务应该是可独立完成的单元
2. **优先级设置**：紧急任务设为 high，日常任务设为 medium
3. **并行度**：建议 max-workers ≤ CPU 核心数
4. **超时设置**：根据任务复杂度调整 task-timeout
5. **定期备份**：每小时备份数据库/重要文件

## 注意事项

- 使用 `--dangerously-skip-permissions` 有风险，建议在隔离环境中运行
- 定期检查任务执行结果
- 重要操作前做备份
- 监控磁盘空间（worktree 会占用空间）

---

*参考来源：胡渊鸣 "从 Cursor Agent 到 Claude Code"*
*开发模型：gmn/gpt-5.3-codex*
