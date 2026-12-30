"""Simple tests for the reporting helpers."""

import unittest

from src.refund_report import export_refund_csv
from src.utils import format_money


class RefundReportTests(unittest.TestCase):
    def test_format_money(self):
        self.assertEqual(format_money(30), "30.00 CNY")

    def test_export_refund_csv(self):
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            path = f"{directory}/refunds.csv"
            export_refund_csv([("A-1001", 30)], path)
            with open(path, encoding="utf-8") as handle:
                content = handle.read()
        self.assertIn("A-1001", content)
