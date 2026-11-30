"""Challenge 1 tests: no live API consumption."""

import os
import unittest
import tempfile
import json

from pathlib import Path
from unittest.mock import patch

from desk.llm import ask, is_retryable
from desk.metrics import calculate_cost, record_metrics


TEST_ENV = {
    "LLM_PROVIDER": "bedrock",
    "BEDROCK_MODEL_ID": "test-model",
    "DESK_MAX_OUTPUT_TOKENS": "512",
    "DESK_MAX_INPUT_CHARS": "12000",
    "DESK_TIMEOUT_SECONDS": "30",
    "BEDROCK_INPUT_USD_PER_1M": "2",
    "BEDROCK_OUTPUT_USD_PER_1M": "8",
}


@patch.dict(os.environ, TEST_ENV)
class TestChallenge01(unittest.TestCase):

    def test_cost_calculation(self):
        self.assertAlmostEqual(
            calculate_cost("bedrock", 1000, 500),
            0.006,
        )

    def test_missing_pricing(self):
        with patch.dict(os.environ, {
            "BEDROCK_INPUT_USD_PER_1M": ""
        }):
            self.assertIsNone(
                calculate_cost("bedrock", 1000, 500)
            )

    def test_invalid_pricing(self):
        with patch.dict(os.environ, {
            "BEDROCK_INPUT_USD_PER_1M": "-1"
        }):
            self.assertIsNone(
                calculate_cost("bedrock", 1000, 500)
            )

    def test_missing_usage(self):
        self.assertIsNone(
            calculate_cost("bedrock", None, None)
        )

    @patch("desk.llm.build_client")
    @patch("desk.llm.invoke")
    def test_single_successful_call(self, invoke, client):
        invoke.return_value = (
            "A purchase order is a buying document.",
            100, 50, "end_turn"
        )

        answer, metrics = ask("What is a purchase order?")

        self.assertEqual(metrics["status"], "success")
        self.assertEqual(metrics["attempts"], 1)
        self.assertEqual(metrics["total_tokens"], 150)
        self.assertTrue(answer)
        invoke.assert_called_once()

    @patch("desk.llm.time.sleep")
    @patch("desk.llm.build_client")
    def test_rate_limit_retry(self, client, sleep):
        answer, metrics = ask(
            "Test", simulate="429"
        )

        self.assertIsNone(answer)
        self.assertEqual(metrics["attempts"], 3)
        self.assertEqual(metrics["status"], "failed")
        self.assertEqual(metrics["total_tokens"], 0)
        self.assertEqual(sleep.call_count, 2)
        client.assert_not_called()

    @patch("desk.llm.time.sleep")
    @patch("desk.llm.build_client")
    def test_timeout_retry(self, client, sleep):
        answer, metrics = ask(
            "Test", simulate="timeout"
        )

        self.assertEqual(metrics["attempts"], 3)
        self.assertEqual(metrics["status"], "failed")
        self.assertEqual(sleep.call_count, 2)
        client.assert_not_called()

    @patch("desk.llm.build_client")
    def test_empty_input(self, client):
        answer, metrics = ask(" ")

        self.assertEqual(metrics["attempts"], 0)
        self.assertEqual(metrics["status"], "failed")
        client.assert_not_called()

    @patch("desk.llm.build_client")
    def test_input_limit(self, client):
        answer, metrics = ask("x" * 12001)

        self.assertEqual(metrics["attempts"], 0)
        client.assert_not_called()

    @patch("desk.llm.build_client")
    @patch("desk.llm.invoke")
    def test_permanent_error(self, invoke, client):
        invoke.side_effect = ValueError("Invalid request")

        answer, metrics = ask("Test")

        self.assertEqual(metrics["attempts"], 1)
        self.assertEqual(metrics["status"], "failed")
        invoke.assert_called_once()

    @patch("desk.llm.build_client")
    @patch("desk.llm.invoke")
    def test_incomplete_response(self, invoke, client):
        invoke.return_value = (
            "Partial answer", 100, 512, "max_tokens"
        )

        answer, metrics = ask("Test")

        self.assertEqual(metrics["status"], "incomplete")

    @patch("desk.llm.build_client")
    @patch("desk.llm.invoke")
    def test_override_model_cost(self, invoke, client):
        invoke.return_value = (
            "Answer", 100, 50, "end_turn"
        )

        answer, metrics = ask(
            "Test", model="another-model"
        )

        self.assertIsNone(metrics["estimated_cost_usd"])

    def test_metadata_only_logging(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "metrics.jsonl"

            with patch("desk.metrics.METRICS_FILE", path):
                record_metrics({
                    "request_id": "test-001",
                    "status": "success",
                    "prompt": "sensitive test prompt",
                    "api_key": "dummy-secret",
                    "answer": "private answer",
                })

            record = json.loads(path.read_text())

            self.assertNotIn("prompt", record)
            self.assertNotIn("api_key", record)
            self.assertNotIn("answer", record)

    def test_permanent_error_classification(self):
        self.assertFalse(
            is_retryable(ValueError("Invalid request"))
        )


if __name__ == "__main__":
    unittest.main()
