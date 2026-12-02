import unittest
import hashlib
from pathlib import Path

from desk.business_tools import (
    get_order,
    check_stock,
    search_catalog,
    calculate,
    connect_readonly,
    BusinessToolError,
)


class TestBusinessTools(unittest.TestCase):

    def test_order_status(self):
        result = get_order("MS-10422")
        self.assertEqual(
            result["order"]["status"], "cancelled"
        )

    def test_order_total(self):
        result = get_order("MS-10422")
        self.assertEqual(
            result["order"]["total"], 25938
        )
        self.assertEqual(len(result["items"]), 2)

    def test_unknown_order(self):
        with self.assertRaises(BusinessToolError) as ctx:
            get_order("MS-99999")
        self.assertEqual(
            ctx.exception.code, "ORDER_NOT_FOUND"
        )

    def test_sql_injection(self):
        with self.assertRaises(BusinessToolError):
            get_order("' OR 1=1 --")

    def test_stock(self):
        result = check_stock("MS-PMP-0001")
        self.assertEqual(result["recorded_stock"], 12)
        self.assertEqual(result["unit_price"], 556)
        self.assertTrue(result["in_stock"])

    def test_unknown_sku(self):
        with self.assertRaises(BusinessToolError):
            check_stock("MS-UNKNOWN-9999")

    def test_exact_catalog_search(self):
        result = search_catalog("MS-VLV-0200")
        self.assertEqual(result["matched_count"], 1)
        self.assertEqual(
            result["products"][0]["unit_price"], 1267
        )

    def test_category_search(self):
        result = search_catalog(
            "", {"category": "Pump"}
        )
        self.assertGreater(result["matched_count"], 0)
        self.assertTrue(all(
            row["category"] == "Pump"
            for row in result["products"]
        ))

    def test_price_filter(self):
        result = search_catalog(
            "", {"max_price": 1000}
        )
        self.assertGreater(result["matched_count"], 0)
        self.assertTrue(all(
            row["unit_price"] <= 1000
            for row in result["products"]
        ))

    def test_stock_filter(self):
        result = search_catalog(
            "", {"in_stock": True}
        )
        self.assertGreater(result["matched_count"], 0)
        self.assertTrue(all(
            row["recorded_stock"] > 0
            for row in result["products"]
        ))

    def test_result_limit(self):
        result = search_catalog("", {"limit": 5})
        self.assertEqual(result["matched_count"], 200)
        self.assertEqual(result["returned_count"], 5)
        self.assertTrue(result["truncated"])

    def test_no_catalog_match(self):
        result = search_catalog("nonexistent-xyz")
        self.assertEqual(result["matched_count"], 0)

    def test_invalid_filter(self):
        with self.assertRaises(BusinessToolError):
            search_catalog("", {"unsupported": True})

    def test_invalid_price_range(self):
        with self.assertRaises(BusinessToolError):
            search_catalog("", {
                "min_price": 2000,
                "max_price": 1000
            })

    def test_calculation_wrapper(self):
        result = calculate("340 * 1875 * 0.88")
        self.assertEqual(result["result"], "561000")

    def test_readonly_connection(self):
        import sqlite3
        conn = connect_readonly()
        try:
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("""
                    UPDATE products SET stock = stock
                    WHERE 1 = 0
                """)
        finally:
            conn.close()

    def test_database_integrity(self):
        path = Path("data/orders.db")
        before = hashlib.sha256(path.read_bytes()).hexdigest()

        get_order("MS-10422")
        check_stock("MS-PMP-0001")
        search_catalog("Pump")

        after = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
