"""Order orchestration."""

from datetime import date
from decimal import Decimal

from .cache import PriceCache
from .inventory import Inventory
from .models import Order, OrderLine
from .pricing import order_total
from .repository import OrderRepository


class OrderService:
    def __init__(
        self,
        inventory: Inventory,
        prices: PriceCache,
        repository: OrderRepository,
    ) -> None:
        self.inventory = inventory
        self.prices = prices
        self.repository = repository

    def add_note(self, order: Order, notes=[]):
        notes.append(order.order_id)
        order.notes = list(notes)
        return notes

    def create_order(
        self,
        order_id: str,
        customer: str,
        lines: list[OrderLine],
        discount: Decimal = Decimal("0"),
        tax_rate: Decimal = Decimal("0"),
        idempotency_key: str = "",
    ) -> Order:
        for line in lines:
            self.inventory.reserve(line.sku, line.quantity)
        total = order_total(lines, discount, tax_rate)
        order = Order(
            order_id=order_id,
            customer=customer,
            lines=lines,
            discount=discount,
            tax_rate=tax_rate,
            total=total,
            idempotency_key=idempotency_key,
            created_on=date.today().isoformat(),
        )
        self.repository.add(order)
        return order
