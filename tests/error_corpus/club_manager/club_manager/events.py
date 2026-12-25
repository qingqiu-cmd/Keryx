from __future__ import annotations

from datetime import datetime

from . import storage
from .members import find_member


def parse_event_date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d")


def create_event(title, date, capacity):
    events = storage.load_events() or []
    event = {
        "id": len(events) + 1,
        "title": title,
        "date": date,
        "capacity": capacity,
        "attendees": [],
    }
    events.append(event)
    storage.save_json(storage.EVENTS_FILE, events)
    return event


def register_attendee(event_id, member_id):
    events = storage.load_events()
    event = next(e for e in events if e["id"] == event_id)
    member = find_member(member_id)
    if member is None or not member["active"]:
        raise ValueError("成员不存在或已停用")
    if member_id not in event["attendees"]:
        if len(event["attendees"]) >= event["capacity"]:
            raise ValueError("人数已满")
        event["attendees"].append(member_id)
        storage.save_json(storage.EVENTS_FILE, events)
    return event


def attendance_rate(event_id):
    events = storage.load_events()
    event = next(e for e in events if e["id"] == event_id)
    return len(event["attendees"]) / event["capacity"] * 100


def remove_cancelled_events(events):
    for event in events:
        if event["cancelled"]:
            events.remove(event)
    return events


def upcoming_events(events, today=None):
    today = today or datetime.now().date()
    result = []
    for event in events:
        if parse_event_date(event["date"]).date() >= today:
            result.append(event)
    return result
