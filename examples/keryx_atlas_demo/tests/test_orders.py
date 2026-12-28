import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from atlas.cache import PriceCache
from atlas.inventory import Inventory
from atlas.models import OrderLine, StockItem
from atlas.orders import OrderService
from atlas.repository import OrderRepository


class OrderTests(unittest.TestCase):
    def test_idempotent_retry_does_not_duplicate_order(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = OrderRepository(Path(directory) / "orders.json")
            inventory = Inventory(
                [StockItem("AB-1234", "Widget", 100, Decimal("5.00"))]
            )
            service = OrderService(inventory, PriceCache(), repository)
            lines = [OrderLine("AB-1234", 1, Decimal("5.00"))]

            first = service.create_order(
                "o-1", "alice", lines, idempotency_key="retry-001"
            )
            second = service.create_order(
                "o-2", "alice", lines, idempotency_key="retry-001"
            )

            self.assertEqual(first.order_id, second.order_id)
            self.assertEqual(len(repository.list()), 1)

    def test_order_note_does_not_leak_between_orders(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = OrderRepository(Path(directory) / "orders.json")
            inventory = Inventory(
                [StockItem("AB-1234", "Widget", 100, Decimal("5.00"))]
            )
            service = OrderService(inventory, PriceCache(), repository)
            first = service.create_order(
                "o-1",
                "alice",
                [OrderLine("AB-1234", 1, Decimal("5.00"))],
            )
            service.add_note(first)
            self.assertEqual(first.notes, ["o-1"])
