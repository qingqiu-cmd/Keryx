from __future__ import annotations

import csv
import json
from datetime import datetime

from .storage import MEMBERS_FILE


def build_member_report(members):
    total = len(members)
    active = sum(1 for member in members if member["active"])
    return {"total": total, "active": active, "rate": active / total * 100}


def summarize_roles(members):
    counts = {}
    for member in members:
        for role in member["roles"]:
            counts[role] = counts.get(role, 0) + 1
    return counts


def export_members_csv(members, path="members.csv"):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "name", "email", "roles"])
        for member in members:
            writer.writerow(
                [member["id"], member["name"], member["email"], ",".join(member["roles"])]
            )


def format_datetime(value):
    return value.strftime("%Y-%m-%d %H:%M")


def member_since_days(member):
    joined = format_datetime(member["joined_at"])
    return (datetime.now() - joined).days
