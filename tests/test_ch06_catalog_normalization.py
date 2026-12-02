import unittest

from desk.business_tools import search_catalog


class CatalogNormalizationTests(unittest.TestCase):

    def test_plural_equivalence(self):
        for singular, plural in [
            ("pump", "pumps"),
            ("valve", "valves"),
            ("bearing", "bearings"),
            ("pipe", "pipes"),
        ]:
            with self.subTest(query=plural):
                expected = search_catalog(singular)
                actual = search_catalog(plural)

                self.assertGreater(
                    expected["matched_count"], 0
                )
                self.assertEqual(expected, actual)

    def test_filtered_pump_search(self):
        filters = {
            "max_price": 1499,
            "in_stock": True,
            "limit": 3
        }

        result = search_catalog("pumps", filters)

        self.assertEqual(result["returned_count"], 3)

        for product in result["products"]:
            self.assertLess(product["unit_price"], 1500)
            self.assertGreater(product["recorded_stock"], 0)

    def test_filtered_valve_search(self):
        filters = {"max_price": 1999, "limit": 20}

        expected = search_catalog("valve", filters)
        actual = search_catalog("valves", filters)

        self.assertGreater(actual["matched_count"], 0)
        self.assertEqual(expected, actual)

    def test_case_insensitive_plural(self):
        self.assertEqual(
            search_catalog("PUMPS"),
            search_catalog("pump")
        )

    def test_exact_sku_preserved(self):
        result = search_catalog("MS-PMP-0001")

        self.assertEqual(result["returned_count"], 1)
        self.assertEqual(
            result["products"][0]["sku"],
            "MS-PMP-0001"
        )

    def test_unknown_keyword(self):
        result = search_catalog("nonexistentproducts")
        self.assertEqual(result["matched_count"], 0)


if __name__ == "__main__":
    unittest.main()
