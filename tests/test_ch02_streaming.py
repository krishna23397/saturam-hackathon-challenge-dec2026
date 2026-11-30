"""Challenge 2 streaming and resilience tests."""

import unittest

from unittest.mock import patch, Mock

from desk.streaming import stream_reply


MESSAGES = [
    {"role": "user", "content": "Hello"}
]


class TestStreaming(unittest.TestCase):

    @patch("desk.streaming.build_client")
    @patch("desk.streaming.provider_events")
    def test_streaming_success(self, events, client):

        events.return_value = iter([
            ("text", "Hello "),
            ("text", "customer"),
            ("usage", (100, 20)),
            ("stop", "end_turn"),
        ])

        callback = Mock()

        answer, metrics = stream_reply(
            "bedrock", "test", MESSAGES,
            on_text=callback
        )

        self.assertEqual(answer, "Hello customer")
        self.assertEqual(callback.call_count, 2)
        self.assertEqual(metrics["total_tokens"], 120)
        self.assertEqual(metrics["status"], "success")
        self.assertIsNotNone(metrics["ttft_seconds"])

    @patch("desk.streaming.build_client")
    @patch("desk.streaming.provider_events")
    def test_incomplete_response(self, events, client):

        events.return_value = iter([
            ("text", "Partial answer"),
            ("usage", (100, 256)),
            ("stop", "max_tokens"),
        ])

        _, metrics = stream_reply(
            "bedrock", "test", MESSAGES
        )

        self.assertEqual(metrics["status"], "incomplete")

    @patch("desk.streaming.build_client")
    @patch("desk.streaming.provider_events")
    def test_no_retry_after_partial_output(
        self, events, client
    ):

        def broken_stream():
            yield "text", "Partial answer"
            raise ConnectionError("Disconnected")

        events.return_value = broken_stream()

        _, metrics = stream_reply(
            "azure", "test", MESSAGES
        )

        self.assertEqual(metrics["attempts"], 1)
        self.assertEqual(metrics["status"], "failed")
        self.assertFalse(metrics["usage_complete"])

    @patch("desk.streaming.time.sleep")
    @patch("desk.streaming.is_retryable", return_value=True)
    @patch("desk.streaming.build_client")
    @patch("desk.streaming.provider_events")
    def test_retry_before_output(
        self, events, client, retryable, sleep
    ):

        events.side_effect = [
            ConnectionError("Temporary failure"),
            iter([
                ("text", "Recovered"),
                ("usage", (10, 5)),
                ("stop", "completed"),
            ]),
        ]

        answer, metrics = stream_reply(
            "azure", "test", MESSAGES
        )

        self.assertEqual(answer, "Recovered")
        self.assertEqual(metrics["attempts"], 2)
        self.assertEqual(metrics["status"], "success")
        self.assertFalse(metrics["usage_complete"])

    @patch("desk.streaming.build_client")
    @patch("desk.streaming.provider_events")
    def test_missing_usage(self, events, client):

        events.return_value = iter([
            ("text", "Hello"),
            ("stop", "completed"),
        ])

        _, metrics = stream_reply(
            "azure", "test", MESSAGES
        )

        self.assertIsNone(metrics["total_tokens"])
        self.assertFalse(metrics["usage_complete"])

    @patch("desk.streaming.build_client")
    @patch("desk.streaming.provider_events")
    def test_missing_terminal_event(self, events, client):

        events.return_value = iter([
            ("text", "Partial"),
        ])

        _, metrics = stream_reply(
            "bedrock", "test", MESSAGES
        )

        self.assertEqual(metrics["status"], "failed")


if __name__ == "__main__":
    unittest.main()
