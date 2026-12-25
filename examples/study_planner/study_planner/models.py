"""Data models for StudyPlanner."""

from dataclasses import dataclass, field


@dataclass
class Task:
    id: str
    title: str
    due_date: str
    priority: str = "medium"
    estimated_minutes: int = 30
    completed: bool = False
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "due_date": self.due_date,
            "priority": self.priority,
            "estimated_minutes": self.estimated_minutes,
            "tags": list(self.tags),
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
