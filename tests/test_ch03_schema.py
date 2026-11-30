"""Challenge 3: schema and business validation tests."""

import unittest
from copy import deepcopy

from pydantic import ValidationError

from desk.schemas import OrderRequest


class TestOrderRequest(unittest.TestCase):

    def setUp(self):

        self.sample = {
            "customer": "Apex Industries",
            "intent": "order",
            "additional_intents": ["status"],
            "other_request_types": [],
            "line_items": [
                {
                    "sku": None,
                    "description": "2-inch brass valve",
                    "quantity": 3,
                    "unit": None,
                    "request_type": "order",
                }
            ],
            "order_references": ["MS-10004"],
            "requested_date": None,
            "urgency": "unspecified",
            "confidence": 0.95,
        }

    def validate(self, data):
        return OrderRequest.model_validate(data)

    def test_valid_multi_intent(self):
        result = self.validate(self.sample)
        self.assertEqual(result.intent, "order")
        self.assertEqual(
            result.additional_intents, ["status"]
        )

    def test_quantity_as_string(self):
        data = deepcopy(self.sample)
        data["line_items"][0]["quantity"] = "three"

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_negative_quantity(self):
        data = deepcopy(self.sample)
        data["line_items"][0]["quantity"] = -3

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_zero_quantity(self):
        data = deepcopy(self.sample)
        data["line_items"][0]["quantity"] = 0

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_missing_product(self):
        data = deepcopy(self.sample)
        data["line_items"][0]["description"] = None

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_invalid_intent(self):
        data = deepcopy(self.sample)
        data["intent"] = "unknown"

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_duplicate_intent(self):
        data = deepcopy(self.sample)
        data["additional_intents"] = ["order"]

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_invalid_confidence(self):
        data = deepcopy(self.sample)
        data["confidence"] = 1.5

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_unexpected_field(self):
        data = deepcopy(self.sample)
        data["password"] = "unexpected"

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_invalid_date(self):
        data = deepcopy(self.sample)
        data["requested_date"] = "2026-02-30"

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_missing_required_field(self):
        data = deepcopy(self.sample)
        del data["customer"]

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_valid_quotation(self):
        data = deepcopy(self.sample)

        data["intent"] = "status"
        data["additional_intents"] = ["other"]
        data["other_request_types"] = ["quotation"]
        data["line_items"][0]["request_type"] = "quotation"

        result = self.validate(data)

        self.assertEqual(
            result.line_items[0].request_type,
            "quotation",
        )

    def test_quotation_without_intent(self):
        data = deepcopy(self.sample)
        data["line_items"][0]["request_type"] = "quotation"

        with self.assertRaises(ValidationError):
            self.validate(data)

    def test_valid_missing_optional_values(self):
        data = deepcopy(self.sample)
        data["customer"] = None
        data["line_items"][0]["quantity"] = None

        result = self.validate(data)

        self.assertIsNone(result.customer)
        self.assertIsNone(
            result.line_items[0].quantity
        )

    def test_status_without_line_items(self):
        data = deepcopy(self.sample)
        data["intent"] = "status"
        data["additional_intents"] = []
        data["line_items"] = []

        result = self.validate(data)
        self.assertEqual(result.line_items, [])


if __name__ == "__main__":
    unittest.main()
