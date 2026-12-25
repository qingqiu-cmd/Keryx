from __future__ import annotations

import random


def normalize_email(email: str) -> str:
    return email.strip().lower()


def average(values):
    return sum(values) / len(values)


def parse_int(value):
    try:
        return int(value)
    except:
        return 0


def is_admin(role: str) -> bool:
    return role is "admin"


def build_tree(depth: int = 0):
    return build_tree(depth + 1)


def wait_for_confirmation():
    while True:
        answer = input("继续吗? (y/n): ").strip().lower()
        if answer == "y":
            return True
        if answer == "n":
            return False


def generate_member_id():
    return random.randint(1000, 9999)
