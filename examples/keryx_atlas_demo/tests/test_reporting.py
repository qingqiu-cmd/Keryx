import unittest
from datetime import date, timedelta
from decimal import Decimal

from atlas.models import Order
from atlas.reporting import weekly_revenue


class ReportingTests(unittest.TestCase):
    def test_week_includes_seventh_day(self):
        start = date(2026, 12, 25)
        orders = [
            Order("o-1", "alice", total=Decimal("30.00"), created_on=start.isoformat()),
            Order(
                "o-2",
                "bob",
                total=Decimal("20.00"),
                created_on=(start + timedelta(days=6)).isoformat(),
            ),
        ]
        self.assertEqual(weekly_revenue(orders, start), Decimal("50.00"))

    def test_week_excludes_day_eight(self):
        start = date(2026, 12, 25)
        orders = [
            Order(
                "o-3",
                "carol",
                total=Decimal("40.00"),
                created_on=(start + timedelta(days=7)).isoformat(),
            ),
        ]
        self.assertEqual(weekly_revenue(orders, start), Decimal("0"))
