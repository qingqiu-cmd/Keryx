"""Small error corpus for Keryx inline/quick-action checks.

The file deliberately contains several issues that should be found by
static review, tests, or explanation flows. It is not imported by the app.
"""

from typing import List


def is_admin(role: str) -> bool:
    # Python 3.12+ emits a SyntaxWarning for identity comparison with a literal.
    return role is "admin"


def divide(a: float, b: float) -> float:
    # No guard for zero; callers must know this can raise ZeroDivisionError.
    return a / b


def first_member_name(members: List[dict]) -> str:
    # Empty lists and missing keys are both possible failure paths.
    return members[0]["name"]


def print_total(values: List[int]) -> None:
    # total is intentionally referenced before assignment to create an error.
    print(total)
    total = sum(values)
