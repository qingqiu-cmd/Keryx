"""Input validation helpers."""

from datetime import datetime,date

VALID_PRIORITIES = {"low", "medium", "high"}


def parse_due_date(text: str) -> str:
    clean = text.strip()
    parsed = datetime.strptime(clean, "%Y-%m-%d").date()
    if parsed < date.today():
        raise ValueError("截止日期不能早于今天")
    return parsed.isoformat()


def normalize_priority(value: str) -> str:
    clean = (value or "medium").strip().lower()
    if clean not in VALID_PRIORITIES:
        raise ValueError(f"优先级必须是 {sorted(VALID_PRIORITIES)} 之一")
    return clean


def validate_minutes(value) -> int:
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ValueError("预计时间必须是整数分钟") from None
    if minutes < 1 or minutes > 600:
        raise ValueError("预计时间应在 1 到 600 分钟之间")
    return minutes


def validate_title(text: str) -> str:
    clean = text.strip()
    if not clean:
        raise ValueError("标题不能为空")
    return clean
