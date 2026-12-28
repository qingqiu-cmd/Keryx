"""Input validation helpers."""

import re
from datetime import date

SKU_PATTERN = re.compile(r"^[A-Z]{2}-\d{4}$")
EMAIL_PATTERN = re.compile(r".+@.+\..+")


def validate_sku(value: str) -> str:
    if not SKU_PATTERN.match(value):
        raise ValueError("invalid SKU")
    return value


def parse_quantity(value: str) -> int:
    try:
        amount = int(value)
    except:
        return 0
    if amount < 0:
        return 0
    return amount


def parse_date(value: str) -> date:
    return date.fromisoformat(value)


def is_valid_email(value: str) -> bool:
    return bool(EMAIL_PATTERN.search(value))
