"""
Ralph Loop Task Queue Management

This module provides task queue management for the Ralph Loop调度系统.
It supports adding, deleting, and updating tasks with persistent storage in JSON format.
"""

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """Task status enumeration"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TaskPriority(Enum):
    """Task priority enumeration"""
    HIGH = 0
    MEDIUM = 1
    LOW = 2


@dataclass
class Task:
    """
    Represents a single task in the Ralph Loop queue.
    
    Attributes:
        id: Unique task identifier
        name: Task name/description
        command: Command to execute
        status: Current task status
        priority: Task priority (high, medium, low)
        created_at: Task creation timestamp
        started_at: Task start timestamp (None if not started)
        completed_at: Task completion timestamp (None if not completed)
        result: Task execution result (stdout, stderr, exit code)
        error: Error message if task failed
        worker_id: ID of the worker executing this task
    """
    id: str
    name: str
    command: str
    status: TaskStatus = TaskStatus.PENDING
    priority: TaskPriority = TaskPriority.MEDIUM
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    result: Optional[dict] = None
    error: Optional[str] = None
    worker_id: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert task to dictionary"""
        data = asdict(self)
        data['status'] = self.status.value
        data['priority'] = self.priority.value
        return data

    @classmethod
    def from_dict(cls, data: dict) -> 'Task':
        """Create task from dictionary"""
        data = data.copy()
        data['status'] = TaskStatus(data['status'])
        data['priority'] = TaskPriority(data['priority'])
        return cls(**data)


class TaskQueue:
    """
    Task queue manager with JSON persistence.
    
    Provides methods to add, remove, update, and query tasks.
    Tasks are persisted to a JSON file for durability.
    
    Attributes:
        queue_file: Path to the JSON file for persistence
        tasks: Dictionary of task_id -> Task
    """
    
    def __init__(self, queue_file: str = "skills/ralph-loop/templates/tasks.json"):
        """
        Initialize the task queue.
        
        Args:
            queue_file: Path to the JSON file for task persistence
        """
        self.queue_file = Path(queue_file)
        self.tasks: dict[str, Task] = {}
        self._load()
        logger.info(f"TaskQueue initialized with {len(self.tasks)} tasks from {self.queue_file}")

    def _load(self) -> None:
        """Load tasks from JSON file"""
        if self.queue_file.exists():
            try:
                with open(self.queue_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.tasks = {
                        task_id: Task.from_dict(task_data) 
                        for task_id, task_data in data.items()
                    }
                logger.info(f"Loaded {len(self.tasks)} tasks from {self.queue_file}")
            except (json.JSONDecodeError, KeyError, TypeError) as e:
                logger.error(f"Failed to load tasks from {self.queue_file}: {e}")
                self.tasks = {}
        else:
            logger.info(f"No existing task file at {self.queue_file}, starting fresh")
            # Create parent directory if it doesn't exist
            self.queue_file.parent.mkdir(parents=True, exist_ok=True)
            self._save()

    def _save(self) -> None:
        """Save tasks to JSON file"""
        try:
            data = {
                task_id: task.to_dict() 
                for task_id, task in self.tasks.items()
            }
            with open(self.queue_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            logger.debug(f"Saved {len(self.tasks)} tasks to {self.queue_file}")
        except IOError as e:
            logger.error(f"Failed to save tasks to {self.queue_file}: {e}")
            raise

    def add_task(self, name: str, command: str, priority: TaskPriority = TaskPriority.MEDIUM) -> str:
        """
        Add a new task to the queue.
        
        Args:
            name: Task name/description
            command: Command to execute
            priority: Task priority (default: MEDIUM)
            
        Returns:
            Task ID of the newly created task
        """
        import uuid
        task_id = str(uuid.uuid4())[:8]
        task = Task(
            id=task_id,
            name=name,
            command=command,
            priority=priority
        )
        self.tasks[task_id] = task
        self._save()
        logger.info(f"Added task {task_id}: {name} (priority: {priority.name})")
        return task_id

    def get_task(self, task_id: str) -> Optional[Task]:
        """
        Get a task by ID.
        
        Args:
            task_id: Task ID to retrieve
            
        Returns:
            Task if found, None otherwise
        """
        return self.tasks.get(task_id)

    def update_task(self, task_id: str, **kwargs) -> bool:
        """
        Update task fields.
        
        Args:
            task_id: Task ID to update
            **kwargs: Fields to update (status, priority, result, error, worker_id, etc.)
            
        Returns:
            True if task was updated, False if task not found
        """
        task = self.tasks.get(task_id)
        if not task:
            logger.warning(f"Task {task_id} not found for update")
            return False
        
        for key, value in kwargs.items():
            if hasattr(task, key):
                # Handle status enum
                if key == 'status' and isinstance(value, str):
                    value = TaskStatus(value)
                # Handle priority enum
                elif key == 'priority' and isinstance(value, int):
                    value = TaskPriority(value)
                setattr(task, key, value)
        
        # Auto-update timestamps
        if kwargs.get('status') == TaskStatus.RUNNING and not task.started_at:
            task.started_at = datetime.now().isoformat()
        elif kwargs.get('status') in (TaskStatus.COMPLETED, TaskStatus.FAILED):
            if not task.completed_at:
                task.completed_at = datetime.now().isoformat()
        
        self._save()
        logger.info(f"Updated task {task_id}: {kwargs}")
        return True

    def delete_task(self, task_id: str) -> bool:
        """
        Delete a task from the queue.
        
        Args:
            task_id: Task ID to delete
            
        Returns:
            True if task was deleted, False if task not found
        """
        if task_id in self.tasks:
            del self.tasks[task_id]
            self._save()
            logger.info(f"Deleted task {task_id}")
            return True
        return False

    def get_pending_tasks(self) -> list[Task]:
        """
        Get all pending tasks sorted by priority.
        
        Returns:
            List of pending tasks sorted by priority (high -> medium -> low)
        """
        pending = [
            task for task in self.tasks.values() 
            if task.status == TaskStatus.PENDING
        ]
        return sorted(pending, key=lambda t: t.priority.value)

    def get_running_tasks(self) -> list[Task]:
        """
        Get all running tasks.
        
        Returns:
            List of running tasks
        """
        return [
            task for task in self.tasks.values() 
            if task.status == TaskStatus.RUNNING
        ]

    def get_completed_tasks(self) -> list[Task]:
        """
        Get all completed tasks.
        
        Returns:
            List of completed tasks
        """
        return [
            task for task in self.tasks.values() 
            if task.status == TaskStatus.COMPLETED
        ]

    def get_failed_tasks(self) -> list[Task]:
        """
        Get all failed tasks.
        
        Returns:
            List of failed tasks
        """
        return [
            task for task in self.tasks.values() 
            if task.status == TaskStatus.FAILED
        ]

    def get_statistics(self) -> dict:
        """
        Get queue statistics.
        
        Returns:
            Dictionary with task statistics
        """
        total = len(self.tasks)
        pending = len([t for t in self.tasks.values() if t.status == TaskStatus.PENDING])
        running = len([t for t in self.tasks.values() if t.status == TaskStatus.RUNNING])
        completed = len([t for t in self.tasks.values() if t.status == TaskStatus.COMPLETED])
        failed = len([t for t in self.tasks.values() if t.status == TaskStatus.FAILED])
        
        return {
            'total': total,
            'pending': pending,
            'running': running,
            'completed': completed,
            'failed': failed,
            'completion_rate': completed / total if total > 0 else 0,
            'failure_rate': failed / total if total > 0 else 0
        }

    def clear_completed(self) -> int:
        """
        Clear all completed and failed tasks.
        
        Returns:
            Number of tasks cleared
        """
        to_remove = [
            task_id for task_id, task in self.tasks.items()
            if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED)
        ]
        for task_id in to_remove:
            del self.tasks[task_id]
        
        if to_remove:
            self._save()
            logger.info(f"Cleared {len(to_remove)} completed/failed tasks")
        
        return len(to_remove)

    def assign_task(self, task_id: str, worker_id: str) -> bool:
        """
        Assign a task to a worker.
        
        Args:
            task_id: Task ID to assign
            worker_id: Worker ID to assign the task to
            
        Returns:
            True if task was assigned, False otherwise
        """
        return self.update_task(
            task_id,
            status=TaskStatus.RUNNING,
            worker_id=worker_id
        )

    def complete_task(self, task_id: str, result: Optional[dict] = None) -> bool:
        """
        Mark a task as completed.
        
        Args:
            task_id: Task ID to mark as completed
            result: Execution result
            
        Returns:
            True if task was completed, False otherwise
        """
        return self.update_task(
            task_id,
            status=TaskStatus.COMPLETED,
            result=result
        )

    def fail_task(self, task_id: str, error: str) -> bool:
        """
        Mark a task as failed.
        
        Args:
            task_id: Task ID to mark as failed
            error: Error message
            
        Returns:
            True if task was marked failed, False otherwise
        """
        return self.update_task(
            task_id,
            status=TaskStatus.FAILED,
            error=error
        )


def main():
    """Command-line interface for task queue management"""
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    parser = argparse.ArgumentParser(description='Ralph Loop Task Queue Manager')
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Add task
    add_parser = subparsers.add_parser('add', help='Add a new task')
    add_parser.add_argument('--name', required=True, help='Task name')
    add_parser.add_argument('--command', required=True, help='Command to execute')
    add_parser.add_argument('--priority', choices=['high', 'medium', 'low'], default='medium')
    
    # List tasks
    list_parser = subparsers.add_parser('list', help='List tasks')
    list_parser.add_argument('--status', choices=['pending', 'running', 'completed', 'failed', 'all'], 
                             default='all')
    
    # Delete task
    delete_parser = subparsers.add_parser('delete', help='Delete a task')
    delete_parser.add_argument('task_id', help='Task ID to delete')
    
    # Show statistics
    subparsers.add_parser('stats', help='Show queue statistics')
    
    # Clear completed
    subparsers.add_parser('clear', help='Clear completed and failed tasks')
    
    args = parser.parse_args()
    queue = TaskQueue()
    
    if args.command == 'add':
        priority_map = {'high': TaskPriority.HIGH, 'medium': TaskPriority.MEDIUM, 'low': TaskPriority.LOW}
        task_id = queue.add_task(args.name, args.command, priority_map[args.priority])
        print(f"Task added with ID: {task_id}")
    
    elif args.command == 'list':
        if args.status == 'all' or args.status == 'pending':
            print("\n=== Pending Tasks ===")
            for task in queue.get_pending_tasks():
                print(f"  {task.id}: {task.name} (priority: {task.priority.name})")
        
        if args.status == 'all' or args.status == 'running':
            print("\n=== Running Tasks ===")
            for task in queue.get_running_tasks():
                print(f"  {task.id}: {task.name} (worker: {task.worker_id})")
        
        if args.status == 'all' or args.status == 'completed':
            print("\n=== Completed Tasks ===")
            for task in queue.get_completed_tasks():
                print(f"  {task.id}: {task.name}")
        
        if args.status == 'all' or args.status == 'failed':
            print("\n=== Failed Tasks ===")
            for task in queue.get_failed_tasks():
                print(f"  {task.id}: {task.name} (error: {task.error})")
    
    elif args.command == 'delete':
        if queue.delete_task(args.task_id):
            print(f"Task {args.task_id} deleted")
        else:
            print(f"Task {args.task_id} not found")
    
    elif args.command == 'stats':
        stats = queue.get_statistics()
        print(f"\n=== Queue Statistics ===")
        print(f"  Total: {stats['total']}")
        print(f"  Pending: {stats['pending']}")
        print(f"  Running: {stats['running']}")
        print(f"  Completed: {stats['completed']}")
        print(f"  Failed: {stats['failed']}")
        print(f"  Completion Rate: {stats['completion_rate']:.1%}")
        print(f"  Failure Rate: {stats['failure_rate']:.1%}")
    
    elif args.command == 'clear':
        count = queue.clear_completed()
        print(f"Cleared {count} tasks")


if __name__ == '__main__':
    main()