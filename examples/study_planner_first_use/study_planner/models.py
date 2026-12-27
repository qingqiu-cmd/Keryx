"""Data models for StudyPlanner."""

from dataclasses import dataclass, field


@dataclass
class Task:
    def __init__(self, id, title, due_date, priority="medium", estimated_minutes=30, tags=None, completed=False):
        self.id = id
        self.title = title
        self.due_date = due_date
        self.priority = priority
        self.estimated_minutes = estimated_minutes
        self.tags = list(tags) if tags else []
        self.completed = bool(completed)

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "due_date": self.due_date,
            "priority": self.priority,
            "estimated_minutes": self.estimated_minutes,
            "tags": self.tags,
             "completed": self.completed,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        return cls(
            id=str(data["id"]),
            title=str(data["title"]),
            due_date=str(data["due_date"]),
            priority=str(data.get("priority", "medium")),
            estimated_minutes=int(data.get("estimated_minutes", 30)),
            completed=bool(data.get("completed", False)),
            tags=list(data.get("tags", [])),
        )
