import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desk.tool_gateway import execute_tool
from desk.tool_registry import get_tool_definitions
from desk.safe_calculator import (
    evaluate_expression, CalculationError
)
from desk.business_tools import (
    search_catalog, BusinessToolError
)


class TestToolGateway(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.audit = Path(self.temp.name) / "audit.jsonl"

        patcher = patch(
            "desk.tool_gateway.AUDIT_FILE", self.audit
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, name, arguments):
        return execute_tool(
            name, json.dumps(arguments)
        )

    def test_five_tool_definitions(self):
        self.assertEqual(len(get_tool_definitions()), 5)

    def test_valid_order(self):
        result = self.call("get_order", {
            "order_id": "MS-10422"
        })
        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"]["order"]["status"], "cancelled"
        )

    def test_valid_stock(self):
        result = self.call("check_stock", {
            "sku": "MS-PMP-0001"
        })
        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"]["recorded_stock"], 12
        )

    def test_valid_catalog(self):
        result = self.call("search_catalog", {
            "query": "Pump",
            "filters": {"limit": 3}
        })
        self.assertTrue(result["success"])
        self.assertEqual(
            result["data"]["returned_count"], 3
        )

    def test_valid_calculation(self):
        result = self.call("calculate", {
            "expression": "340 * 1875 * 0.88"
        })
        self.assertTrue(result["success"])
        self.assertEqual(result["data"]["result"], "561000")

    def test_unknown_tool(self):
        result = self.call("delete_order", {})
        self.assertEqual(
            result["error"]["code"], "UNKNOWN_TOOL"
        )

    def test_unknown_order(self):
        result = self.call("get_order", {
            "order_id": "MS-99999"
        })
        self.assertEqual(
            result["error"]["code"], "ORDER_NOT_FOUND"
        )

    def test_missing_argument(self):
        self.assertFalse(
            self.call("get_order", {})["success"]
        )

    def test_extra_argument(self):
        result = self.call("get_order", {
            "order_id": "MS-10422",
            "admin": True
        })
        self.assertFalse(result["success"])

    def test_wrong_type(self):
        self.assertFalse(self.call(
            "get_order", {"order_id": 10422}
        )["success"])

    def test_sql_injection(self):
        self.assertFalse(self.call("get_order", {
            "order_id": "' OR 1=1 --"
        })["success"])

    def test_invalid_json(self):
        self.assertFalse(execute_tool(
            "get_order", "{invalid"
        )["success"])

    def test_duplicate_keys(self):
        self.assertFalse(execute_tool(
            "get_order",
            '{"order_id":"MS-10422","order_id":"MS-99999"}'
        )["success"])

    def test_invalid_constant(self):
        self.assertFalse(execute_tool(
            "calculate", '{"expression":NaN}'
        )["success"])

    def test_oversized_arguments(self):
        self.assertFalse(self.call("calculate", {
            "expression": "1" * 5000
        })["success"])

    def test_unsafe_calculation(self):
        self.assertFalse(self.call("calculate", {
            "expression": "__import__('os')"
        })["success"])

    def test_zero_limit(self):
        self.assertFalse(self.call("search_catalog", {
            "query": "",
            "filters": {"limit": 0}
        })["success"])

    def test_nested_extra_field(self):
        self.assertFalse(self.call("search_catalog", {
            "query": "",
            "filters": {"admin": True}
        })["success"])

    def test_audit_logging(self):
        self.call("get_order", {"order_id": "MS-10422"})
        self.call("delete_order", {})

        rows = [
            json.loads(line)
            for line in self.audit.read_text().splitlines()
        ]

        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0]["executed"])
        self.assertFalse(rows[1]["executed"])
        self.assertNotIn("arguments", rows[0])
        self.assertNotIn("data", rows[0])

    def test_result_size_limit(self):
        with patch("desk.tool_gateway.MAX_RESULT_BYTES", 10):
            result = self.call("get_order", {
                "order_id": "MS-10422"
            })
        self.assertEqual(
            result["error"]["code"], "RESULT_LIMIT"
        )

    def test_audit_failure(self):
        with patch(
            "desk.tool_gateway.AUDIT_FILE",
            Path(self.temp.name)
        ):
            result = self.call("get_order", {
                "order_id": "MS-10422"
            })
        self.assertEqual(
            result["error"]["code"], "AUDIT_UNAVAILABLE"
        )

    def test_calculator_scale(self):
        with self.assertRaises(CalculationError):
            evaluate_expression("1e-100000")

    def test_direct_zero_limit(self):
        with self.assertRaises(BusinessToolError):
            search_catalog("", {"limit": 0})


if __name__ == "__main__":
    unittest.main()
