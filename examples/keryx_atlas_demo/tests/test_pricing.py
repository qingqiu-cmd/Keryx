import unittest
from decimal import Decimal

from atlas.models import OrderLine, StockItem
from atlas.pricing import line_total, order_total


class PricingTests(unittest.TestCase):
    def test_discount_is_applied_before_tax(self):
        lines = [OrderLine("AB-1234", 2, Decimal("10.00"))]
        total = order_total(lines, discount=Decimal("5.00"), tax_rate=Decimal("0.10"))
        self.assertEqual(total, Decimal("16.50"))

    def test_line_total_rounds_money(self):
        item = StockItem("AB-1234", "Widget", 10, Decimal("0.335"))
        self.assertEqual(line_total(item, 1), Decimal("0.34"))

    def test_positive_quantity_required(self):
        item = StockItem("AB-1234", "Widget", 10, Decimal("1.00"))
        with self.assertRaises(ValueError):
            line_total(item, 0)
