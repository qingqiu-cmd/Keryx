"""Core inventory and order data models."""

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class StockItem:
    sku: str
    name: str
    quantity: int
    unit_cost: Decimal


@dataclass
class OrderLine:
    sku: str
    quantity: int
    unit_price: Decimal


@dataclass
class Order:
    order_id: str
    customer: str
    lines: list[OrderLine] = field(default_factory=list)
    discount: Decimal = Decimal("0")
    tax_rate: Decimal = Decimal("0")
    total: Decimal = Decimal("0")
    status: str = "new"
    idempotency_key: str = ""
    notes: list[str] = field(default_factory=list)
    created_on: str = ""
