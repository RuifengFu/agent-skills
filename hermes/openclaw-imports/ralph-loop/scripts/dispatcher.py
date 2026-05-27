"""Dispatcher for Ralph Loop.

The dispatcher continuously pulls pending tasks from ``tasks.json`` and
executes them with a bounded number of worker threads.
"""

from __future__ import annotations

import argparse
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

if __package__:
    from .queue import Task, TaskQueue
    from .worker import Worker, WorkerConfig, WorkerResult
else:
    from queue import Task, TaskQueue
    from worker import Worker, WorkerConfig, WorkerResult

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class DispatcherConfig:
    """Configuration for task dispatching."""

    queue_file: str = "skills/ralph-loop/templates/tasks.json"
    max_workers: int = 1
    poll_interval: float = 1.0
    task_timeout: int = 1800
    repo_root: Path = field(default_factory=lambda: Path(__file__).resolve().parents[3])
    worktree_root: Path = field(
        default_factory=lambda: Path(__file__).resolve().parents[1] / "worktrees"
    )
    openclaw_bin: str = "openclaw"

    def __post_init__(self) -> None:
        """Normalize path-like fields."""
        self.repo_root = Path(self.repo_root).expanduser().resolve()
        self.worktree_root = Path(self.worktree_root).expanduser().resolve()


@dataclass(slots=True)
class RunningTask:
    """Metadata for one in-flight task."""

    task_id: str
    worker_id: str
    thread: threading.Thread
    started_at: float
    result: Optional[WorkerResult] = None
    thread_error: Optional[str] = None


@dataclass(slots=True)
class DispatchSummary:
    """End-of-run summary for dispatcher execution."""

    dispatched: int = 0
    completed: int = 0
    failed: int = 0
    started_at: float = field(default_factory=time.time)
    finished_at: float = 0.0

    @property
    def duration_seconds(self) -> float:
        """Wall-clock runtime for this dispatch run."""
        end = self.finished_at or time.time()
        return end - self.started_at

    def as_dict(self) -> dict[str, float | int]:
        """Return JSON-serializable summary fields."""
        return {
            "dispatched": self.dispatched,
            "completed": self.completed,
            "failed": self.failed,
            "duration_seconds": self.duration_seconds,
        }


class TaskDispatcher:
    """Dispatch pending queue tasks onto worker threads."""

    def __init__(self, config: Optional[DispatcherConfig] = None) -> None:
        self.config = config or DispatcherConfig()
        self._queue_lock = threading.Lock()
        self._running: dict[str, RunningTask] = {}
        self._worker_counter = 0
        self._summary = DispatchSummary()

    def run(self) -> DispatchSummary:
        """Run until there are no pending or running tasks."""
        LOGGER.info("dispatcher start max_workers=%s", self.config.max_workers)

        while True:
            self._collect_finished_threads()
            self._start_available_tasks()

            pending = self._pending_count()
            if pending == 0 and not self._running:
                break

            time.sleep(self.config.poll_interval)

        self._summary.finished_at = time.time()
        LOGGER.info(
            "dispatcher done dispatched=%s completed=%s failed=%s duration=%.2fs",
            self._summary.dispatched,
            self._summary.completed,
            self._summary.failed,
            self._summary.duration_seconds,
        )
        return self._summary

    def _start_available_tasks(self) -> None:
        """Start worker threads while capacity exists."""
        while len(self._running) < self.config.max_workers:
            claim = self._claim_next_task()
            if claim is None:
                return

            task, worker_id = claim
            running = self._spawn_worker_thread(task, worker_id)
            self._running[task.id] = running
            self._summary.dispatched += 1
            LOGGER.info("task=%s assigned worker=%s", task.id, worker_id)

    def _spawn_worker_thread(self, task: Task, worker_id: str) -> RunningTask:
        """Create and start a worker thread for one claimed task."""
        task_id = task.id
        prompt = task.command.strip() if task.command else task.name.strip()

        running = RunningTask(
            task_id=task_id,
            worker_id=worker_id,
            thread=threading.Thread(target=lambda: None),
            started_at=time.time(),
        )

        def _target() -> None:
            try:
                worker = Worker(
                    worker_id=worker_id,
                    config=WorkerConfig(
                        repo_root=self.config.repo_root,
                        worktree_root=self.config.worktree_root,
                        openclaw_bin=self.config.openclaw_bin,
                        timeout_seconds=self.config.task_timeout,
                        cleanup_worktree=True,
                    ),
                )
                running.result = worker.run_task(task_id=task_id, prompt=prompt)
            except Exception as exc:  # pragma: no cover - defensive path
                running.thread_error = str(exc)

        thread = threading.Thread(target=_target, name=f"ralph-{worker_id}", daemon=True)
        running.thread = thread
        thread.start()
        return running

    def _claim_next_task(self) -> Optional[tuple[Task, str]]:
        """Atomically pick and assign the highest-priority pending task."""
        with self._queue_lock:
            queue = TaskQueue(self.config.queue_file)
            pending = queue.get_pending_tasks()
            if not pending:
                return None

            task = pending[0]
            worker_id = self._next_worker_id()
            if not queue.assign_task(task.id, worker_id):
                return None

            return task, worker_id

    def _collect_finished_threads(self) -> None:
        """Handle worker threads that already completed."""
        finished = [item for item in self._running.values() if not item.thread.is_alive()]

        for item in finished:
            item.thread.join(timeout=0)
            self._running.pop(item.task_id, None)

            if item.thread_error:
                self._mark_failed(item.task_id, f"worker crash: {item.thread_error}")
                self._summary.failed += 1
                LOGGER.error("task=%s worker=%s crashed", item.task_id, item.worker_id)
                continue

            result = item.result
            if result is None:
                self._mark_failed(item.task_id, "worker ended without a result")
                self._summary.failed += 1
                LOGGER.error("task=%s worker=%s missing result", item.task_id, item.worker_id)
                continue

            if result.success:
                self._mark_completed(item.task_id, result)
                self._summary.completed += 1
                LOGGER.info("task=%s completed worker=%s", item.task_id, item.worker_id)
            else:
                self._mark_failed(item.task_id, _failure_message(result))
                self._summary.failed += 1
                LOGGER.warning(
                    "task=%s failed worker=%s exit=%s timeout=%s",
                    item.task_id,
                    item.worker_id,
                    result.exit_code,
                    result.timed_out,
                )

    def _mark_completed(self, task_id: str, result: WorkerResult) -> None:
        """Persist a completed task result to queue file."""
        with self._queue_lock:
            queue = TaskQueue(self.config.queue_file)
            queue.complete_task(task_id, result.as_task_result())

    def _mark_failed(self, task_id: str, error: str) -> None:
        """Persist a failed task status to queue file."""
        with self._queue_lock:
            queue = TaskQueue(self.config.queue_file)
            queue.fail_task(task_id, error)

    def _pending_count(self) -> int:
        """Read current pending task count from queue."""
        with self._queue_lock:
            queue = TaskQueue(self.config.queue_file)
            return len(queue.get_pending_tasks())

    def _next_worker_id(self) -> str:
        """Return the next worker identifier in sequence."""
        self._worker_counter += 1
        return f"worker-{self._worker_counter:03d}"



def _failure_message(result: WorkerResult) -> str:
    """Build a concise failure message from a worker result."""
    if result.error:
        return result.error
    stderr = result.stderr.strip()
    if stderr:
        return stderr[:400]
    if result.timed_out:
        return "task timed out"
    return f"openclaw exited with code {result.exit_code}"


def build_parser() -> argparse.ArgumentParser:
    """Build dispatcher CLI parser."""
    parser = argparse.ArgumentParser(description="Ralph Loop dispatcher")
    parser.add_argument(
        "--queue-file",
        default="skills/ralph-loop/templates/tasks.json",
        help="path to tasks.json",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=1,
        help="maximum number of concurrent workers",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=1.0,
        help="seconds between dispatch cycles",
    )
    parser.add_argument(
        "--task-timeout",
        type=int,
        default=1800,
        help="per task timeout in seconds",
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[3]),
        help="git repository root",
    )
    parser.add_argument(
        "--worktree-root",
        default=str(Path(__file__).resolve().parents[1] / "worktrees"),
        help="directory storing worker worktrees",
    )
    parser.add_argument("--openclaw-bin", default="openclaw", help="openclaw binary")
    parser.add_argument(
        "--json-summary",
        action="store_true",
        help="print final summary in json",
    )
    return parser


def main() -> None:
    """CLI entrypoint for dispatcher."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = build_parser().parse_args()

    config = DispatcherConfig(
        queue_file=args.queue_file,
        max_workers=max(args.max_workers, 1),
        poll_interval=max(args.poll_interval, 0.1),
        task_timeout=max(args.task_timeout, 1),
        repo_root=Path(args.repo_root),
        worktree_root=Path(args.worktree_root),
        openclaw_bin=args.openclaw_bin,
    )

    summary = TaskDispatcher(config).run()
    if args.json_summary:
        print(json.dumps(summary.as_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            "dispatched={d} completed={c} failed={f} duration={t:.1f}s".format(
                d=summary.dispatched,
                c=summary.completed,
                f=summary.failed,
                t=summary.duration_seconds,
            )
        )


if __name__ == "__main__":
    main()
