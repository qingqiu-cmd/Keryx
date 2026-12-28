import unittest

from atlas.validation import is_valid_email, parse_quantity, parse_date, validate_sku


class ValidationTests(unittest.TestCase):
    def test_invalid_quantity_raises(self):
        with self.assertRaises(ValueError):
            parse_quantity("three")

    def test_negative_quantity_raises(self):
        with self.assertRaises(ValueError):
            parse_quantity("-2")

    def test_valid_quantity(self):
        self.assertEqual(parse_quantity("12"), 12)

    def test_sku_and_date(self):
        self.assertEqual(validate_sku("AB-1234"), "AB-1234")
        self.assertEqual(parse_date("2026-12-31").isoformat(), "2026-12-31")

    def test_email(self):
        self.assertTrue(is_valid_email("ops@example.com"))
        self.assertFalse(is_valid_email("not-an-email"))
