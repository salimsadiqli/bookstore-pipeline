import unittest
from datetime import datetime
from decimal import Decimal

from pipeline import ORDER_FORMATS, SIGNUP_FORMATS, parse_date, parse_price, validate_order


class CleaningTests(unittest.TestCase):
    def test_signup_date_formats(self):
        for text in ("2025-02-01", "01.02.2025", "01/02/2025"):
            with self.subTest(text=text):
                self.assertEqual(parse_date(text, SIGNUP_FORMATS), datetime(2025, 2, 1))

    def test_order_timestamp_formats(self):
        for text in ("2026-11-01T17:03:00", "2026-11-01 17:03:00", "01.11.2026 17:03"):
            with self.subTest(text=text):
                self.assertEqual(parse_date(text, ORDER_FORMATS), datetime(2026, 11, 1, 17, 3))
        with self.assertRaises(ValueError):
            parse_date("2026-11-01T17:03:00Z", ORDER_FORMATS)

    def test_price_formats_and_invalid_values(self):
        for text in ("22", "22,00", "22.00", "22 AZN"):
            with self.subTest(text=text):
                self.assertEqual(parse_price(text), Decimal("22.00"))
        for invalid in ("", "-1", "NaN", "22.999"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_price(invalid)

    def test_order_validation_normalizes_status_and_reports_all_errors(self):
        row = dict(order_id="O1", order_ts="01.11.2026 17:03", customer_id="C1",
                   product_id="P1", quantity="1", unit_price="22", status="COMPLETED")
        order, reasons = validate_order(row, {"C1"}, {"P1"})
        self.assertEqual(reasons, [])
        self.assertEqual(order[-1], "completed")
        bad = {**row, "customer_id": "", "product_id": "P999", "quantity": "-1"}
        order, reasons = validate_order(bad, {"C1"}, {"P1"})
        self.assertIsNone(order)
        self.assertEqual(set(reasons), {"missing_customer", "unknown_product", "quantity_out_of_range"})


if __name__ == "__main__":
    unittest.main()
