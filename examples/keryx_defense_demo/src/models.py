"""Small refund data model for the teaching demo."""

from dataclasses import dataclass, field


@dataclass
class Order:
    """An order with an already paid amount and a refunded amount."""

    id: str
    paid_amount: float
    refunded: float = 0.0
    status: str = "paid"
    notes: list[str] = field(default_factory=list)
