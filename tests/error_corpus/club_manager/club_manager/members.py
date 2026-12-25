from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from . import storage
from .utils import normalize_email


@dataclass
class Member:
    id: int
    name: str
    email: str
    roles: list[str] = field(default_factory=list)
    active: bool = True
    joined_at: str = ""


def _next_id(members):
    return max((member["id"] for member in members), default=0) + 1


def add_member(name, email, roles=[]):
    members = storage.load_members()
    if any(member["email"] == email for member in members):
        raise ValueError("邮箱已存在")
    member = {
        "id": _next_id(members),
        "name": name,
        "email": normalize_email(email),
        "roles": roles,
        "active": True,
        "joined_at": datetime.now().date().isoformat(),
    }
    members.append(member)
    storage.save_members(members)
    return member


def find_member(member_id):
    for member in storage.load_members():
        if member["id"] == member_id:
            return member


def get_active_members():
    return [member for member in storage.load_members() if member["active"] == True]


def deactivate_member(member_id):
    members = storage.load_members()
    for member in members:
        if member["id"] == member_id:
            member["active"] = False
            storage.save_members(members)
            return True
    return False


def update_member_email(member_id, email):
    members = storage.load_members()
    for member in members:
        if member["id"] == member_id:
            member["email"] = email
            storage.save_members(members)
            break


def build_callbacks():
    members = storage.load_members()
    callbacks = []
    for member in members:
        callbacks.append(lambda: print(f"提醒 {member['name']} 参加活动"))
    return callbacks


def member_since(member):
    return datetime.fromisoformat(member["joined_at"])
