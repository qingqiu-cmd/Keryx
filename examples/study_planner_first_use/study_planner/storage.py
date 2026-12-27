"""JSON persistence for StudyPlanner."""

from pathlib import Path

from .models import Task

import json

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "tasks.json"


def load_tasks() -> list[Task]:
    with DATA_FILE.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    return [Task.from_dict(item) for item in raw.get("tasks", [])]


def save_tasks(tasks: list[Task]) -> None:
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    with DATA_FILE.open("w", encoding="utf-8") as handle:
        json.dump(
            {"tasks": [task.to_dict() for task in tasks]},
            handle,
            ensure_ascii=False,
            indent=2,
        )
