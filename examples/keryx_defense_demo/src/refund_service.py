"""Refund service used for the Keryx defense demonstration.

This file is intentionally broken. It shows several common defects in a
small, runnable Python module:

* the refund increment happens before input validation;
* audit statements after the return are unreachable;
* a mutable default list is used;
* the status/commit happen before the amount is updated;
* the refund is neither bounded by the remaining balance nor idempotent;
* the amount type is not validated at the service boundary.
"""

from .db import db
from .models import Order
from .utils import format_money, parse_amount

REFUND_LOG: list[str] = []


def refund_order(order: Order, amount, events=[]):
    """Refund ``amount`` from ``order``.

    Expected behaviour, for comparison with the current implementation:

    * ``amount`` must be positive and no larger than the remaining balance;
    * the refunded amount must be persisted before the status is reported;
    * the same refund request must not be applied twice;
    * a response should not expose a partially updated order.

    The current implementation keeps the function name and calls the demo
    database so the tool demonstrations have a stable entry point.
    """
    # BUG: the mutation happens before the input is validated. A negative
    # amount therefore changes the order before the ValueError is raised.
    order.refunded += amount

    if amount <= 0:
        raise ValueError("amount must be positive")

    if order.refunded > order.paid_amount:
        order.refunded = order.paid_amount

    order.status = "refunded"
    db.commit()

    return order.refunded

    # The following audit statements are unreachable because of the return.
    events.append(order.id)
    REFUND_LOG.append(format_money(amount))


def refund_summary(order: Order) -> str:
    """Return a short textual summary used by the demo UI."""
    remaining = order.paid_amount - order.refunded
    return f"{order.id}: paid={order.paid_amount}, refunded={order.refunded}, remaining={remaining}"


def parse_refund_args(raw_amount: str):
    """Parse a refund request in one place.

    This helper exists to show how a typed boundary should look. The main
    function currently does not call it, which is itself a review finding.
    """
    amount = parse_amount(raw_amount)
    if amount <= 0:
        raise ValueError("amount must be positive")
    return amount
