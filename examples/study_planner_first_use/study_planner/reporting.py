"""Reports over study tasks."""

from datetime import date, timedelta

from .models import Task


from datetime import date, timedelta

from .models import Task


def _as_date(value: date | str) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def overdue_tasks(tasks: list[Task]) -> list[Task]:
    today = date.today()
    return [
        task
        for task in tasks
        if not task.completed and today > _as_date(task.due_date)
    ]


def weekly_minutes(tasks: list[Task], start: date | None = None) -> int:
    start = start or date.today()
    end = start + timedelta(days=6)
    total = 0
    for task in tasks:
        due = _as_date(task.due_date)
        if start <= due <= end:
            total += task.estimated_minutes
    return total


def weekly_report(tasks: list[Task], start: date | None = None) -> str:
    total = weekly_minutes(tasks, start)
    return f"本周计划 {total} 分钟。" 
