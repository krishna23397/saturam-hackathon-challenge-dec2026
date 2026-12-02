import unittest

from desk.safe_calculator import (
    evaluate_expression,
    CalculationError,
)


class TestSafeCalculator(unittest.TestCase):

    def test_basic_arithmetic(self):
        self.assertEqual(
            evaluate_expression("2 + 3 * 4"), "14"
        )

    def test_parentheses(self):
        self.assertEqual(
            evaluate_expression("(2 + 3) * 4"), "20"
        )

    def test_discount(self):
        self.assertEqual(
            evaluate_expression("340 * 1875 * 0.88"),
            "561000"
        )

    def test_discount_amount(self):
        self.assertEqual(
            evaluate_expression("340 * 1875 * 0.12"),
            "76500"
        )

    def test_order_total(self):
        self.assertEqual(
            evaluate_expression("19 * 1267 + 1865"),
            "25938"
        )

    def test_decimal_precision(self):
        self.assertEqual(
            evaluate_expression("0.1 + 0.2"), "0.3"
        )

    def test_negative_number(self):
        self.assertEqual(
            evaluate_expression("-5 + 2"), "-3"
        )

    def test_division(self):
        self.assertEqual(
            evaluate_expression("100 / 4"), "25"
        )

    def test_zero(self):
        self.assertEqual(
            evaluate_expression("1 - 1"), "0"
        )

    def test_invalid_expressions(self):
        expressions = [
            "1 / 0",
            "2 ** 100",
            "abs(-5)",
            "open('data/orders.db')",
            "__import__('os')",
            "True + 1",
            "x + 2",
            "[1, 2]",
            "(1).__class__",
            "1e100",
            "",
            "2 +",
            "9" * 201,
            "1000000000 * 10000000000",
            "+".join(["1"] * 30),
        ]

        for expression in expressions:
            with self.subTest(expression=expression):
                with self.assertRaises(CalculationError):
                    evaluate_expression(expression)


if __name__ == "__main__":
    unittest.main()
