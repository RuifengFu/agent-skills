# Ralph Loop 架构设计

## 核心概念

**Ralph Loop**：让 AI Agent 从任务列表中循环取活干，直到列表为空。

来源：胡渊鸣的文章《从 Cursor Agent 到 Claude Code》

## 系统架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Ralph Loop Manager                            │
├─────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐          │
│  │  Task Queue  │───▶│  Dispatcher  │───▶│   Monitor    │          │
│  │  (tasks.json)│    │              │    │              │          │
│  └──────────────┘    └──────────────┘    └──────────────┘          │
│         │                   │                   │                   │
│         │                   ▼                   │                   │
│         │          ┌──────────────┐            │                   │
│         │          │   Scheduler  │            │                   │
│         │          │              │            │                   │
│         │          └──────────────┘            │                   │
│         │                   │                   │                   │
│         ▼                   ▼                   ▼                   │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │                    Worker Pool                                │   │
│  │  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐        │   │
│  │  │Worker 1 │  │Worker 2 │  │Worker 3 │  │Worker N │        │   │
│  │  │(wt-001) │  │(wt-002) │  │(wt-003) │  │(wt-00N) │        │   │
│  │  └─────────┘  └─────────┘  └─────────┘  └─────────┘        │   │
│  └─────────────────────────────────────────────────────────────┘   │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘
```

## 组件说明

### 1. Task Queue (任务队列)

**职责**：存储和管理任务列表

**数据结构**：
```python
@dataclass
class Task:
    id: str                    # 唯一标识
    description: str           # 任务描述
    priority: Priority         # 优先级
    status: Status             # 状态
    created_at: datetime       # 创建时间
    started_at: datetime       # 开始时间
    completed_at: datetime     # 完成时间
    assigned_to: str           # 分配给的 worker
    result: str                # 执行结果
    error: str                 # 错误信息
    retry_count: int           # 重试次数
```

**状态机**：
```
pending → running → completed
                ↘ failed → pending (重试)
```

### 2. Dispatcher (调度器)

**职责**：任务分发和调度

**核心逻辑**：
```python
def dispatch_loop():
    while not queue.empty():
        task = queue.pop_highest_priority()
        worker = worker_pool.get_idle_worker()
        if worker:
            worker.assign(task)
        else:
            wait_for_worker()
```

**调度策略**：
- 优先级调度：high > medium > low
- FIFO：同优先级按创建时间
- 负载均衡：选择最空闲的 worker

### 3. Worker Pool (工作池)

**职责**：管理并行的 Agent 实例

**隔离机制**：
- 使用 git worktree 创建隔离工作目录
- 每个 worker 独立的进程
- 独立的日志和输出

**Worker 生命周期**：
```
创建 worktree → 启动 agent → 执行任务 → 收集结果 → 清理 worktree
```

### 4. Monitor (监控器)

**职责**：监控执行状态，记录日志

**功能**：
- 实时状态显示
- 统计完成率/失败率
- 异常告警
- 日志聚合

## 数据流

```
用户输入 → Task Queue → Dispatcher → Worker Pool → Agent 执行
                                    ↓
                            Monitor ← 结果收集
                                    ↓
                              日志/统计
```

## 配置管理

### tasks.json 格式

```json
{
  "version": "1.0",
  "config": {
    "max_workers": 4,
    "worktree_prefix": ".worktrees/",
    "task_timeout": 300,
    "retry_on_fail": 1
  },
  "tasks": [
    {
      "id": "task-001",
      "description": "实现用户登录功能",
      "priority": "high",
      "status": "pending",
      "created_at": "2026-02-27T12:00:00Z"
    }
  ]
}
```

## 并行隔离设计

### Git Worktree 使用

```bash
# 创建 worktree
git worktree add .worktrees/worker-1 -b worker-1

# 在 worktree 中工作
cd .worktrees/worker-1
openclaw -p "任务描述" --dangerously-skip-permissions

# 清理 worktree
git worktree remove .worktrees/worker-1
```

### 并行执行示例

```python
# 4 个 worker 并行
workers = [
    Worker(worktree=".worktrees/wt-1"),
    Worker(worktree=".worktrees/wt-2"),
    Worker(worktree=".worktrees/wt-3"),
    Worker(worktree=".worktrees/wt-4"),
]

# 每个 worker 执行不同任务
for worker, task in zip(workers, tasks[:4]):
    worker.assign(task)
```

## 错误处理

1. **任务失败**：记录错误，根据 retry_on_fail 决定是否重试
2. **Worker 崩溃**：检测超时，重新分配任务
3. **队列损坏**：自动备份，支持恢复

## 性能指标

| 指标 | 目标值 |
|------|--------|
| 单任务延迟 | < 1s |
| 调度吞吐 | > 100 tasks/min |
| 并行效率 | > 80% |
| 故障恢复时间 | < 10s |

---

*架构设计版本：1.0*
