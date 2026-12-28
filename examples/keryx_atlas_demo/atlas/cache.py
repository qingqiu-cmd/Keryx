"""A small quote cache used by the order flow."""

from decimal import Decimal

from .models import StockItem
from .pricing import line_total


class PriceCache:
    def __init__(self) -> None:
        self._values: dict[str, Decimal] = {}

    def total(
        self,
        item: StockItem,
        quantity: int,
        discount: Decimal = Decimal("0"),
    ) -> Decimal:
        if item.sku not in self._values:
            self._values[item.sku] = line_total(item, quantity, discount)
        return self._values[item.sku]
