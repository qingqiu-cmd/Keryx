import unittest
from decimal import Decimal

from atlas.cache import PriceCache
from atlas.models import StockItem


class PriceCacheTests(unittest.TestCase):
    def test_cache_separates_quantity_and_discount(self):
        item = StockItem("AB-1234", "Widget", 10, Decimal("10.00"))
        cache = PriceCache()
        self.assertEqual(cache.total(item, 1), Decimal("10.00"))
        self.assertEqual(cache.total(item, 3), Decimal("30.00"))
        self.assertEqual(cache.total(item, 3, Decimal("0.10")), Decimal("27.00"))
