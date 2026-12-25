"""Business logic for StudyPlanner."""

from . import storage
from .models import Task
from .validation import (
    normalize_priority,
    parse_due_date,
    validate_minutes,
    validate_title,
)


class TaskService:
    def __init__(self) -> None:
        self.tasks = storage.load_tasks()

    def list_tasks(self) -> list[Task]:
        return list(self.tasks)

    def _next_id(self) -> str:
        if not self.tasks:
            return "1"
        return str(max(int(task.id) for task in self.tasks) + 1)

    def add_task(
        self,
        title: str,
        due_date: str,
        priority: str = "medium",
        estimated_minutes=30,
        tags: list[str] | None = None,
    ) -> Task:
        task = Task(
            id=self._next_id(),
            title=validate_title(title),
            due_date=parse_due_date(due_date),
            priority=normalize_priority(priority),
            estimated_minutes=validate_minutes(estimated_minutes),
            tags=list(tags or []),
        )
        self.tasks.append(task)
        storage.save_tasks(self.tasks)
        return task

    def get_task(self, task_id: str) -> Task | None:
        for task in self.tasks:
            if task.id == task_id:
                return task
        return None

    def complete_task(self, task_id: str) -> Task:
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"task not found: {task_id}")
        task.completed = True
        storage.save_tasks(self.tasks)
        return task

    def delete_task(self, task_id: str) -> None:
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(f"task not found: {task_id}")
        self.tasks.remove(task)
        storage.save_tasks(self.tasks)

    def search(self, keyword: str) -> list[Task]:
        return [task for task in self.tasks if keyword in task.title]
