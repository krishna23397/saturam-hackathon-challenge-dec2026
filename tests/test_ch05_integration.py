"""CH05 application routing regression tests."""

import io
import unittest

from contextlib import redirect_stdout
from unittest.mock import patch

from desk.cli import main


class TestCH05Integration(unittest.TestCase):

    def test_advanced_rag_default(self):

        with patch(
            "sys.argv",
            ["desk", "ask", "What is the return policy?"]
        ), patch(
            "desk.advanced_rag.ask_advanced"
        ) as engine, patch(
            "desk.cli.record_metrics"
        ) as ledger, redirect_stdout(io.StringIO()):

            engine.return_value = (
                "Verified answer",
                {"answer_status": "answered"},
                [],
                {}
            )

            self.assertEqual(main(), 0)
            engine.assert_called_once()
            ledger.assert_called_once()

    def test_legacy_rag_retained(self):

        with patch(
            "sys.argv",
            ["desk", "ask", "Policy?", "--legacy-rag"]
        ), patch(
            "desk.rag.ask_grounded"
        ) as engine, patch(
            "desk.cli.record_metrics"
        ), redirect_stdout(io.StringIO()):

            engine.return_value = (
                "Legacy answer",
                {"answer_status": "answered"},
                []
            )

            self.assertEqual(main(), 0)
            engine.assert_called_once()

    def test_blocked_answer_returns_failure(self):

        with patch(
            "sys.argv",
            ["desk", "ask", "Policy?"]
        ), patch(
            "desk.advanced_rag.ask_advanced"
        ) as engine, patch(
            "desk.cli.record_metrics"
        ), redirect_stdout(io.StringIO()):

            engine.return_value = (
                "Manual review required",
                {"answer_status": "blocked"},
                [],
                {}
            )

            self.assertEqual(main(), 1)

    def test_advanced_chat_routing(self):

        with patch(
            "sys.argv",
            ["desk", "chat", "--rag"]
        ), patch(
            "desk.chat.chat", return_value=0
        ) as controller:

            self.assertEqual(main(), 0)

            kwargs = controller.call_args.kwargs

            self.assertTrue(kwargs["rag"])
            self.assertFalse(kwargs["legacy_rag"])
            self.assertEqual(kwargs["provider"], "azure")

    def test_legacy_chat_routing(self):

        with patch(
            "sys.argv",
            ["desk", "chat", "--legacy-rag"]
        ), patch(
            "desk.chat.chat", return_value=0
        ) as controller:

            self.assertEqual(main(), 0)

            kwargs = controller.call_args.kwargs

            self.assertTrue(kwargs["rag"])
            self.assertTrue(kwargs["legacy_rag"])


if __name__ == "__main__":
    unittest.main()
