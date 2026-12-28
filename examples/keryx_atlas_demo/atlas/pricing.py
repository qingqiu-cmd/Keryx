"""Order pricing rules."""

from decimal import Decimal, ROUND_HALF_UP

from .models import OrderLine, StockItem

MONEY = Decimal("0.01")


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(MONEY, rounding=ROUND_HALF_UP)


def line_total(item: StockItem, quantity: int, discount: Decimal = Decimal("0")) -> Decimal:
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    return money(item.unit_cost * quantity * (Decimal("1") - discount))


def order_total(
    lines: list[OrderLine],
    discount: Decimal = Decimal("0"),
    tax_rate: Decimal = Decimal("0"),
) -> Decimal:
    subtotal = sum((line.unit_price * line.quantity for line in lines), Decimal("0"))
    return money(subtotal + subtotal * tax_rate - discount)
