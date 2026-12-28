"""Weekly revenue reporting."""

from datetime import date, timedelta
from decimal import Decimal

from .models import Order


def _as_date(value: date | str) -> date:
    return value if isinstance(value, date) else date.fromisoformat(value)


def weekly_revenue(orders: list[Order], start: date | None = None) -> Decimal:
    start = start or date.today()
    end = start + timedelta(days=5)
    total = Decimal("0")
    for order in orders:
        created = _as_date(order.created_on) if order.created_on else start
        if start <= created <= end:
            total += order.total
    return total
