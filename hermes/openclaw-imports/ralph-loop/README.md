# Ralph Loop - AI Agent Task Scheduling System

Ralph Loop is a task scheduling system that allows AI agents to continuously pick up and execute tasks from a queue. The system provides isolation between tasks using git worktrees and supports parallel execution through a worker pool.

## Features

- **Task Queue Management**: Add, update, delete, and track tasks with priority support
- **Persistent Storage**: Tasks are stored in JSON format for durability
- **Worker Pool**: Parallel task execution with git worktree isolation
- **Real-time Monitoring**: Live dashboard showing task status and statistics
- **CLI Tools**: Full command-line interface for all operations

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Ralph Loop                              │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐  │
│  │    queue.py  │───▶│ dispatcher.py│───▶│   worker.py  │  │
│  │              │    │              │    │              │  │
│  │ - Task CRUD  │    │ - Scheduling │    │ - Worktree   │  │
│  │ - Priority   │    │ - Assignment │    │ - Process    │  │
│  │ - Persistence│    │ - Monitoring │    │ - Execution  │  │
│  └──────────────┘    └──────────────┘    └──────────────┘  │
│         │                   │                   │            │
│         └───────────────────┼───────────────────┘            │
│                             │                                │
│                    ┌────────▼────────┐                       │
│                    │   monitor.py    │                       │
│                    │                 │                       │
│                    │ - Real-time UI  │                       │
│                    │ - Statistics    │                       │
│                    │ - Logging       │                       │
│                    └─────────────────┘                       │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

## Installation

```bash
# Ensure Python 3.10+ is installed
python3 --version

# The system requires git for worktree management
git --version
```

## Quick Start

### 1. Add Tasks to the Queue

```bash
cd skills/ralph-loop/scripts

# Add a high priority task
python3 queue.py add --name "Build project" --command "make build" --priority high

# Add a medium priority task
python3 queue.py add --name "Run tests" --command "make test" --priority medium

# Add a low priority task
python3 queue.py add --name "Deploy app" --command "make deploy" --priority low
```

### 2. List Tasks

```bash
# List all tasks
python3 queue.py list

# List pending tasks only
python3 queue.py list --status pending

# Show statistics
python3 queue.py stats
```

### 3. Start the Dispatcher

```bash
# Start dispatcher with 4 workers (default)
python3 dispatcher.py

# Start with custom number of workers
python3 dispatcher.py --max-workers 8

# Run once (non-blocking)
python3 dispatcher.py --once
```

### 4. Monitor Tasks

```bash
# Start real-time monitor
python3 monitor.py

# Watch a specific task
python3 monitor.py --watch <task-id>

# Run monitor for specific duration
python3 monitor.py --duration 60
```

## Module Reference

### queue.py - Task Queue Management

```python
from queue import TaskQueue, Task, TaskStatus, TaskPriority

# Create a queue
queue = TaskQueue("path/to/tasks.json")

# Add a task
task_id = queue.add_task(
    name="Task name",
    command="command to execute",
    priority=TaskPriority.HIGH
)

# Get pending tasks (sorted by priority)
pending = queue.get_pending_tasks()

# Update task status
queue.assign_task(task_id, worker_id="0001")
queue.complete_task(task_id, result={"output": "..."})
queue.fail_task(task_id, error="Something went wrong")

# Get statistics
stats = queue.get_statistics()
print(f"Completion rate: {stats['completion_rate']:.1%}")
```

### worker.py - Worker Management

```python
from worker import Worker, WorkerPool, WorkerConfig

# Create worker configuration
config = WorkerConfig(
    base_path="skills/ralph-loop/worktrees",
    timeout_seconds=3600,
    openclaw_path="openclaw"
)

# Create a worker pool
pool = WorkerPool(config, max_workers=4)

# Create a worker
worker = pool.create_worker()

# Execute a task
result = worker.execute_task(
    task_id="abc123",
    command="openclaw --dangerously-skip-permissions --output-format stream-json your-command"
)

print(f"Success: {result.success}")
print(f"Duration: {result.duration_seconds}s")
print(f"Output: {result.stdout}")

# Cleanup
worker.cleanup()
```

### dispatcher.py - Task Dispatcher

```python
from dispatcher import TaskDispatcher, DispatcherConfig

# Create dispatcher
config = DispatcherConfig(
    max_workers=4,
    poll_interval=1.0,
    queue_file="skills/ralph-loop/templates/tasks.json"
)

dispatcher = TaskDispatcher(config)

# Start the dispatcher
dispatcher.start()

# Or use context manager
with TaskDispatcher(config) as dispatcher:
    # Add tasks
    dispatcher.add_task("Build", "make build", TaskPriority.HIGH)
    dispatcher.add_task("Test", "make test", TaskPriority.MEDIUM)
    
    # Get status
    status = dispatcher.get_status()
    print(f"Running: {status['running']}")
    print(f"Workers: {status['workers']}")

# Dispatcher automatically stops
```

### monitor.py - Task Monitor

```python
from monitor import TaskMonitor, MonitorConfig

# Create monitor
config = MonitorConfig(
    queue_file="skills/ralph-loop/templates/tasks.json",
    log_file="skills/ralph-loop/logs/monitor.log",
    refresh_interval=1.0
)

monitor = TaskMonitor(config)

# Run continuous monitor
monitor.run()

# Or watch a specific task
success = monitor.watch_file("abc123")
```

## Task Status Flow

```
PENDING ──▶ RUNNING ──▶ COMPLETED
              │
              └──────▶ FAILED
```

## Task Priority

Tasks are processed in priority order:
- **HIGH** (0): Processed first
- **MEDIUM** (1): Processed second  
- **LOW** (2): Processed last

## Git Worktree Isolation

Each worker operates in its own git worktree to ensure:
- Clean, isolated execution environment
- No interference between tasks
- Ability to branch and experiment safely

Worktrees are stored in: `skills/ralph-loop/worktrees/worker-{worker-id}`

## Output Format

The system expects OpenClaw output in JSON format:

```bash
openclaw --dangerously-skip-permissions --output-format stream-json "your command"
```

JSON output is parsed and stored with task results for later inspection.

## Configuration

All components can be configured via:

1. **Python API**: Pass `*Config` dataclass objects
2. **Command-line arguments**: See `--help` for each script
3. **Environment variables** (future): For containerized deployments

## License

MIT License