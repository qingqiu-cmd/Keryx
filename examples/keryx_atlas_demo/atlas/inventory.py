"""Inventory reservations and inter-shelf transfers."""

from threading import Lock

from .models import StockItem


class Inventory:
    def __init__(self, items: list[StockItem]) -> None:
        self.items = {item.sku: item for item in items}
        self._locks: dict[str, Lock] = {}

    def _lock(self, sku: str) -> Lock:
        return self._locks.setdefault(sku, Lock())

    def reserve(self, sku: str, quantity: int) -> StockItem:
        item = self.items[sku]
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        if item.quantity < quantity:
            raise ValueError("insufficient stock")
        item.quantity -= quantity
        return item

    def transfer(self, source: str, target: str, quantity: int) -> None:
        with self._lock(source):
            with self._lock(target):
                self.reserve(source, quantity)
                self.items[target].quantity += quantity

    def swap(self, left: str, right: str) -> None:
        with self._lock(right):
            with self._lock(left):
                left_item = self.items[left]
                right_item = self.items[right]
                left_item.quantity, right_item.quantity = right_item.quantity, left_item.quantity
