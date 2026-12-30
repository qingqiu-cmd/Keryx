"""Behaviour tests for the refund demo: some are expected to fail."""

import unittest

from src.models import Order
from src.refund_service import refund_order


class RefundServiceTests(unittest.TestCase):
    def test_refund_amount_is_applied(self):
        order = Order("A-1001", paid_amount=100)
        refund_order(order, 30)
        self.assertEqual(order.refunded, 30)

    def test_refund_cannot_exceed_remaining_balance(self):
        order = Order("A-1002", paid_amount=100)
        with self.assertRaises(ValueError):
            refund_order(order, 150)

    def test_text_amount_is_rejected_as_value_error(self):
        order = Order("A-1003", paid_amount=100)
        with self.assertRaises(ValueError):
            refund_order(order, "30")

    def test_negative_amount(self):
        order = Order("A-1004", paid_amount=100)
        with self.assertRaises(ValueError):
            refund_order(order, -100)
        self.assertEqual(order.refunded, 0)

    def test_refund_is_idempotent(self):
        order = Order("A-1005", paid_amount=100)
        refund_order(order, 30)
        refund_order(order, 30)
        self.assertEqual(order.refunded, 30)
