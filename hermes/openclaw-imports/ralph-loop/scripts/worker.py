"""Worker runtime for Ralph Loop task execution.

This module manages per-worker git worktrees and runs OpenClaw in
non-interactive mode for each assigned task.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class WorkerConfig:
    """Configuration for worker execution."""

    repo_root: Path = field(default_factory=lambda: Path(__file__).resolve().parents[3])
    worktree_root: Path = field(
        default_factory=lambda: Path(__file__).resolve().parents[1] / "worktrees"
    )
    openclaw_bin: str = "openclaw"
    timeout_seconds: int = 1800
    cleanup_worktree: bool = True

    def __post_init__(self) -> None:
        """Normalize and validate paths after dataclass construction."""
        self.repo_root = Path(self.repo_root).expanduser().resolve()
        self.worktree_root = Path(self.worktree_root).expanduser().resolve()
        self.worktree_root.mkdir(parents=True, exist_ok=True)


@dataclass(slots=True)
class WorktreeHandle:
    """Metadata for a provisioned worktree."""

    worker_id: str
    path: Path


@dataclass(slots=True)
class WorkerResult:
    """Execution result of one task on one worker."""

    worker_id: str
    task_id: str
    prompt: str
    success: bool
    exit_code: int
    timed_out: bool
    duration_seconds: float
    stdout: str
    stderr: str
    events: list[dict[str, Any]] = field(default_factory=list)
    error: Optional[str] = None

    def as_task_result(self) -> dict[str, Any]:
        """Convert this result into a queue-compatible result payload."""
        return {
            "worker_id": self.worker_id,
            "prompt": self.prompt,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "duration_seconds": self.duration_seconds,
            "event_count": len(self.events),
            "events": self.events,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "error": self.error,
        }


class GitWorktreeManager:
    """Create and remove git worktrees for task isolation."""

    def __init__(self, config: WorkerConfig) -> None:
        self._config = config

    def create_worktree(self, worker_id: str) -> WorktreeHandle:
        """Create a detached git worktree for a worker.

        Args:
            worker_id: Worker identifier.

        Returns:
            A handle that includes the absolute worktree path.

        Raises:
            RuntimeError: If git worktree creation fails.
        """
        worktree_path = self._config.worktree_root / worker_id
        if worktree_path.exists():
            self.remove_worktree(worker_id)

        worktree_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["git", "worktree", "add", "--detach", str(worktree_path), "HEAD"]
        result = subprocess.run(
            cmd,
            cwd=self._config.repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(
                "failed to create worktree "
                f"{worktree_path}: {result.stderr.strip() or result.stdout.strip()}"
            )

        return WorktreeHandle(worker_id=worker_id, path=worktree_path)

    def remove_worktree(self, worker_id: str) -> bool:
        """Remove a worker's worktree.

        Args:
            worker_id: Worker identifier.

        Returns:
            True if the worktree no longer exists.
        """
        worktree_path = self._config.worktree_root / worker_id
        if not worktree_path.exists():
            return True

        cmd = ["git", "worktree", "remove", "--force", str(worktree_path)]
        result = subprocess.run(
            cmd,
            cwd=self._config.repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            LOGGER.warning(
                "git worktree remove failed for %s: %s",
                worktree_path,
                result.stderr.strip() or result.stdout.strip(),
            )

        if worktree_path.exists():
            shutil.rmtree(worktree_path, ignore_errors=True)

        return not worktree_path.exists()


class Worker:
    """Worker process wrapper for one OpenClaw execution at a time."""

    def __init__(self, worker_id: str, config: Optional[WorkerConfig] = None) -> None:
        self.worker_id = worker_id
        self.config = config or WorkerConfig()
        self._worktree_manager = GitWorktreeManager(self.config)

    def run_task(self, task_id: str, prompt: str) -> WorkerResult:
        """Run one task in an isolated worktree.

        Args:
            task_id: Queue task identifier.
            prompt: Prompt passed to OpenClaw via ``-p``.

        Returns:
            A ``WorkerResult`` that includes parsed stream-json events.
        """
        started = time.monotonic()
        stdout = ""
        stderr = ""
        exit_code = -1
        timed_out = False
        error: Optional[str] = None
        events: list[dict[str, Any]] = []
        worktree: Optional[WorktreeHandle] = None

        try:
            worktree = self._worktree_manager.create_worktree(self.worker_id)
            cmd = self._build_openclaw_command(prompt)
            LOGGER.info("worker=%s task=%s running", self.worker_id, task_id)
            completed = subprocess.run(
                cmd,
                cwd=worktree.path,
                capture_output=True,
                text=True,
                check=False,
                timeout=self.config.timeout_seconds,
            )
            stdout = completed.stdout or ""
            stderr = completed.stderr or ""
            exit_code = completed.returncode
            events = parse_stream_json(stdout)
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
            stderr = (stderr + "\n" if stderr else "") + (
                f"Task timed out after {self.config.timeout_seconds} seconds"
            )
            error = f"timeout after {self.config.timeout_seconds} seconds"
            events = parse_stream_json(stdout)
        except Exception as exc:  # pragma: no cover - defensive path
            error = str(exc)
        finally:
            if self.config.cleanup_worktree and worktree is not None:
                self._worktree_manager.remove_worktree(self.worker_id)

        duration = time.monotonic() - started
        success = (
            error is None
            and not timed_out
            and exit_code == 0
            and not stream_has_error(events)
        )

        return WorkerResult(
            worker_id=self.worker_id,
            task_id=task_id,
            prompt=prompt,
            success=success,
            exit_code=exit_code,
            timed_out=timed_out,
            duration_seconds=duration,
            stdout=stdout,
            stderr=stderr,
            events=events,
            error=error,
        )

    def _build_openclaw_command(self, prompt: str) -> list[str]:
        """Build the OpenClaw non-interactive command line."""
        return [
            self.config.openclaw_bin,
            "-p",
            prompt,
            "--dangerously-skip-permissions",
            "--output-format",
            "stream-json",
        ]


def parse_stream_json(raw_output: str) -> list[dict[str, Any]]:
    """Parse newline-delimited JSON events from stream-json output."""
    events: list[dict[str, Any]] = []
    for line in raw_output.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            events.append(parsed)
    return events


def stream_has_error(events: list[dict[str, Any]]) -> bool:
    """Return True if any stream-json event indicates an error."""
    for event in events:
        event_type = str(event.get("type", "")).lower()
        if event_type in {"error", "fatal"}:
            return True
        data = event.get("data")
        if isinstance(data, dict) and data.get("error"):
            return True
    return False


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for worker CLI."""
    parser = argparse.ArgumentParser(description="Ralph Loop worker helper")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="create a worktree")
    create_parser.add_argument("worker_id", help="worker id")

    remove_parser = subparsers.add_parser("destroy", help="destroy a worktree")
    remove_parser.add_argument("worker_id", help="worker id")

    run_parser = subparsers.add_parser("run", help="run one prompt on a worker")
    run_parser.add_argument("worker_id", help="worker id")
    run_parser.add_argument("task_id", help="task id")
    run_parser.add_argument("prompt", help="prompt passed to openclaw")
    run_parser.add_argument("--timeout", type=int, default=1800, help="timeout seconds")
    run_parser.add_argument("--keep-worktree", action="store_true", help="do not cleanup")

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

    return parser


def main() -> None:
    """CLI entrypoint for worker operations."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = build_parser()
    args = parser.parse_args()

    config = WorkerConfig(
        repo_root=Path(args.repo_root),
        worktree_root=Path(args.worktree_root),
        openclaw_bin=args.openclaw_bin,
        timeout_seconds=getattr(args, "timeout", 1800),
        cleanup_worktree=not getattr(args, "keep_worktree", False),
    )
    manager = GitWorktreeManager(config)

    if args.command == "create":
        handle = manager.create_worktree(args.worker_id)
        print(handle.path)
        return

    if args.command == "destroy":
        ok = manager.remove_worktree(args.worker_id)
        raise SystemExit(0 if ok else 1)

    worker = Worker(args.worker_id, config)
    result = worker.run_task(task_id=args.task_id, prompt=args.prompt)
    print(json.dumps(result.as_task_result(), ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.success else 1)


if __name__ == "__main__":
    main()
