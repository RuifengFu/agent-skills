"""Queue monitor for Ralph Loop.

The monitor reads ``tasks.json`` and displays real-time task state and
summary statistics.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

if __package__:
    from .queue import Task, TaskQueue
else:
    from queue import Task, TaskQueue


@dataclass(slots=True)
class MonitorConfig:
    """Configuration for monitor rendering."""

    queue_file: str = "skills/ralph-loop/templates/tasks.json"
    refresh_interval: float = 1.0
    max_tasks_per_section: int = 5


@dataclass(slots=True)
class QueueStats:
    """Aggregated queue statistics."""

    total: int
    pending: int
    running: int
    completed: int
    failed: int
    completion_rate: float
    failure_rate: float
    avg_duration_seconds: float


class TaskMonitor:
    """Render queue status snapshots and live views."""

    def __init__(self, config: Optional[MonitorConfig] = None) -> None:
        self.config = config or MonitorConfig()

    def status(self) -> None:
        """Print a one-shot status view."""
        queue = self._queue()
        self._render(queue)

    def watch(self) -> None:
        """Continuously print status updates until interrupted."""
        try:
            while True:
                print("\033[2J\033[H", end="")
                queue = self._queue()
                self._render(queue)
                time.sleep(self.config.refresh_interval)
        except KeyboardInterrupt:
            print("\nmonitor stopped")

    def stats(self) -> None:
        """Print only aggregated statistics as json."""
        queue = self._queue()
        stats = self._build_stats(queue)
        print(json.dumps(stats.__dict__, ensure_ascii=False, indent=2))

    def _queue(self) -> TaskQueue:
        """Load queue state from disk."""
        return TaskQueue(self.config.queue_file)

    def _render(self, queue: TaskQueue) -> None:
        """Render queue state and selected tasks."""
        stats = self._build_stats(queue)
        pending = queue.get_pending_tasks()
        running = queue.get_running_tasks()
        completed = queue.get_completed_tasks()
        failed = queue.get_failed_tasks()

        print("Ralph Loop Monitor")
        print(f"Updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("-" * 72)
        print(
            "Total={total} Pending={pending} Running={running} Completed={completed} Failed={failed}".format(
                total=stats.total,
                pending=stats.pending,
                running=stats.running,
                completed=stats.completed,
                failed=stats.failed,
            )
        )
        print(
            "Completion={completion:.1%} Failure={failure:.1%} AvgDuration={avg:.1f}s".format(
                completion=stats.completion_rate,
                failure=stats.failure_rate,
                avg=stats.avg_duration_seconds,
            )
        )

        self._print_section("RUNNING", running)
        self._print_section("PENDING", pending)
        self._print_section("FAILED", failed)
        self._print_section("RECENT COMPLETED", list(reversed(completed)))

    def _print_section(self, title: str, tasks: list[Task]) -> None:
        """Print one task section."""
        print("\n" + title)
        print("-" * 72)
        if not tasks:
            print("(none)")
            return

        for task in tasks[: self.config.max_tasks_per_section]:
            print(self._task_line(task))

        remaining = len(tasks) - self.config.max_tasks_per_section
        if remaining > 0:
            print(f"... {remaining} more")

    def _task_line(self, task: Task) -> str:
        """Build a compact text row for one task."""
        worker = task.worker_id or "-"
        description = task.name.replace("\n", " ").strip()
        if len(description) > 52:
            description = description[:49] + "..."
        return f"{task.id:<8} {task.status.value:<9} {worker:<12} {description}"

    def _build_stats(self, queue: TaskQueue) -> QueueStats:
        """Compute aggregated statistics from queue state."""
        raw = queue.get_statistics()
        completed = queue.get_completed_tasks()
        durations: list[float] = []
        for task in completed:
            if isinstance(task.result, dict):
                value = task.result.get("duration_seconds")
                if isinstance(value, (int, float)):
                    durations.append(float(value))

        avg_duration = sum(durations) / len(durations) if durations else 0.0

        return QueueStats(
            total=raw["total"],
            pending=raw["pending"],
            running=raw["running"],
            completed=raw["completed"],
            failed=raw["failed"],
            completion_rate=raw["completion_rate"],
            failure_rate=raw["failure_rate"],
            avg_duration_seconds=avg_duration,
        )


def build_parser() -> argparse.ArgumentParser:
    """Build monitor CLI parser."""
    parser = argparse.ArgumentParser(description="Ralph Loop monitor")
    parser.add_argument(
        "--queue-file",
        default="skills/ralph-loop/templates/tasks.json",
        help="path to tasks.json",
    )
    parser.add_argument(
        "--refresh-interval",
        type=float,
        default=1.0,
        help="watch refresh interval in seconds",
    )
    parser.add_argument(
        "--max-tasks",
        type=int,
        default=5,
        help="tasks displayed per section",
    )

    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("status", help="print one status snapshot")
    subparsers.add_parser("watch", help="watch queue in real time")
    subparsers.add_parser("stats", help="print stats as json")

    return parser


def main() -> None:
    """CLI entrypoint for monitor."""
    parser = build_parser()
    args = parser.parse_args()

    config = MonitorConfig(
        queue_file=args.queue_file,
        refresh_interval=max(args.refresh_interval, 0.1),
        max_tasks_per_section=max(args.max_tasks, 1),
    )
    monitor = TaskMonitor(config)

    command = args.command or "status"
    if command == "watch":
        monitor.watch()
    elif command == "stats":
        monitor.stats()
    else:
        monitor.status()


if __name__ == "__main__":
    main()
