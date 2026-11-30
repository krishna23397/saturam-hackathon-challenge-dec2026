"""CH03: Extraction and repair mechanism tests."""

import json
import unittest

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from desk.extraction import extract_email


class TestExtraction(unittest.TestCase):

    def setUp(self):

        self.valid = {
            "customer": "Apex Industries",
            "intent": "order",
            "additional_intents": [],
            "other_request_types": [],
            "line_items": [
                {
                    "sku": "MS-PMP-0001",
                    "description": None,
                    "quantity": 12,
                    "unit": "units",
                    "request_type": "order",
                }
            ],
            "order_references": [],
            "requested_date": None,
            "urgency": "unspecified",
            "confidence": 0.95,
        }

        self.invalid = deepcopy(self.valid)

        self.invalid["line_items"][0]["quantity"] = -12

        self.email = (
            "From: Apex Industries\n\n"
            "Please order 12 units of MS-PMP-0001."
        )

        self.client = MagicMock()

        self.addCleanup(patch.stopall)

        patch(
            "desk.extraction.load_dotenv"
        ).start()

        patch.dict(
            "os.environ",
            {
                "AZURE_OPENAI_MODEL": "mock-model",
                "DESK_TIMEOUT_SECONDS": "30",
                "DESK_MAX_INPUT_CHARS": "12000",
                "DESK_EXTRACTION_MAX_TOKENS": "1024",
            },
        ).start()

        self.build = patch(
            "desk.extraction.build_client",
            return_value=self.client,
        ).start()

        self.metrics = patch(
            "desk.extraction.record_metrics"
        ).start()

        patch(
            "desk.extraction.calculate_cost",
            return_value=None,
        ).start()

        patch(
            "desk.extraction.time.sleep"
        ).start()

    def response(self, data, status="completed"):

        return SimpleNamespace(
            status=status,
            output=[],
            output_text=json.dumps(data),
            usage=SimpleNamespace(
                input_tokens=100,
                output_tokens=50,
            ),
        )

    def test_first_pass_success(self):

        self.client.responses.create.return_value = (
            self.response(self.valid)
        )

        result = extract_email(self.email)

        self.assertEqual(result["status"], "valid")
        self.assertTrue(result["first_pass_valid"])
        self.assertEqual(result["repair_attempts"], 0)
        self.assertEqual(result["api_attempts"], 1)

    def test_repair_success(self):

        self.client.responses.create.side_effect = [
            self.response(self.invalid),
            self.response(self.valid),
        ]

        result = extract_email(self.email)

        self.assertEqual(result["status"], "valid")
        self.assertFalse(result["first_pass_valid"])
        self.assertEqual(result["repair_attempts"], 1)
        self.assertEqual(result["api_attempts"], 2)
        self.assertEqual(result["total_tokens"], 300)

    def test_second_repair_success(self):

        self.client.responses.create.side_effect = [
            self.response(self.invalid),
            self.response(self.invalid),
            self.response(self.valid),
        ]

        result = extract_email(self.email)

        self.assertEqual(result["status"], "valid")
        self.assertEqual(result["repair_attempts"], 2)
        self.assertEqual(result["api_attempts"], 3)

    def test_repair_limit_exhausted(self):

        self.client.responses.create.return_value = (
            self.response(self.invalid)
        )

        result = extract_email(self.email)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["repair_attempts"], 2)
        self.assertEqual(result["api_attempts"], 3)
        self.assertIsNone(result["data"])

    def test_repair_receives_validation_feedback(self):

        self.client.responses.create.side_effect = [
            self.response(self.invalid),
            self.response(self.valid),
        ]

        extract_email(self.email)

        second_call = (
            self.client.responses.create.call_args_list[1]
        )

        payload = json.loads(
            second_call.kwargs["input"]
        )

        self.assertEqual(payload["email"], self.email)
        self.assertIn("validation_errors", payload)

        self.assertIn(
            "Quantity must be positive",
            json.dumps(payload["validation_errors"]),
        )

    def test_native_schema_enforcement(self):

        self.client.responses.create.return_value = (
            self.response(self.valid)
        )

        extract_email(self.email)

        kwargs = (
            self.client.responses.create.call_args.kwargs
        )

        self.assertEqual(
            kwargs["text"]["format"]["type"],
            "json_schema",
        )

        self.assertTrue(
            kwargs["text"]["format"]["strict"]
        )

        self.assertFalse(kwargs["store"])

    def test_azure_only(self):

        self.client.responses.create.return_value = (
            self.response(self.valid)
        )

        extract_email(self.email)

        self.build.assert_called_once_with(
            "azure", 30.0
        )

    def test_incomplete_response(self):

        self.client.responses.create.return_value = (
            self.response(
                self.valid,
                status="incomplete",
            )
        )

        result = extract_email(self.email)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["api_attempts"], 1)

    def test_model_refusal(self):

        response = self.response(self.valid)

        response.output = [
            SimpleNamespace(
                content=[
                    SimpleNamespace(type="refusal")
                ]
            )
        ]

        self.client.responses.create.return_value = (
            response
        )

        result = extract_email(self.email)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["api_attempts"], 1)

    def test_empty_email(self):

        result = extract_email("")

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["api_attempts"], 0)

        self.client.responses.create.assert_not_called()

    def test_missing_token_usage(self):

        response = self.response(self.valid)
        response.usage = None

        self.client.responses.create.return_value = (
            response
        )

        result = extract_email(self.email)

        self.assertEqual(result["status"], "valid")
        self.assertFalse(result["usage_complete"])
        self.assertIsNone(result["estimated_cost_usd"])

    def test_metrics_for_every_repair(self):

        self.client.responses.create.side_effect = [
            self.response(self.invalid),
            self.response(self.valid),
        ]

        extract_email(self.email)

        self.assertEqual(self.metrics.call_count, 2)

    def test_transport_retry(self):

        self.client.responses.create.side_effect = [
            TimeoutError("simulated"),
            self.response(self.valid),
        ]

        with patch(
            "desk.extraction.is_retryable",
            return_value=True,
        ):

            result = extract_email(self.email)

        self.assertEqual(result["status"], "valid")
        self.assertEqual(result["api_attempts"], 2)
        self.assertEqual(result["repair_attempts"], 0)
        self.assertFalse(result["usage_complete"])

    def test_permanent_failure(self):

        self.client.responses.create.side_effect = (
            ValueError("simulated permanent error")
        )

        with patch(
            "desk.extraction.is_retryable",
            return_value=False,
        ):

            result = extract_email(self.email)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["api_attempts"], 1)


if __name__ == "__main__":
    unittest.main()
