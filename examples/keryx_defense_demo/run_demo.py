"""Small CLI for demonstrating the refund demo."""

import sys

from src.models import Order
from src.refund_service import refund_order, refund_summary


def main() -> None:
    order = Order("A-1001", paid_amount=100)
    if "--negative" in sys.argv:
        try:
            refund_order(order, -100)
        except ValueError as error:
            print(f"rejected: {error}")
        print(f"after rejected refund: refunded={order.refunded!r}")
    elif "--type-error" in sys.argv:
        # Deliberately pass a string to show an unvalidated service boundary.
        refund_order(order, "30")
    else:
        result = refund_order(order, 30)
        print(f"returned={result!r}")
        print(f"refunded={order.refunded!r} status={order.status!r}")
        print(refund_summary(order))


if __name__ == "__main__":
    main()
