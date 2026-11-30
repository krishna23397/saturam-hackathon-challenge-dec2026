"""Challenge 2 memory and session tests."""

import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from desk.memory import (
    estimate_tokens,
    select_context,
)

from desk.sessions import (
    save_session,
    load_session,
    session_path,
)


SYSTEM = "You are Desk. If you do not know, say so."

HISTORY = [
    {"role": "user", "content": "My name is Ravi"},
    {"role": "assistant", "content": "Hello Ravi"},
]


class TestMemory(unittest.TestCase):

    def test_token_estimation(self):
        self.assertEqual(estimate_tokens("abcdef"), 2)

    def test_empty_history(self):
        result = select_context(
            SYSTEM, [], "Hello"
        )
        self.assertEqual(len(result["messages"]), 1)

    def test_history_retained(self):
        result = select_context(
            SYSTEM, HISTORY, "What is my name?"
        )
        self.assertEqual(len(result["messages"]), 3)
        self.assertEqual(result["dropped_turns"], 0)

    def test_sliding_window(self):
        history = HISTORY * 30

        result = select_context(
            SYSTEM, history, "Hello", budget=200
        )

        self.assertGreater(result["dropped_turns"], 0)
        self.assertLessEqual(
            result["estimated_input_tokens"], 200
        )

    def test_first_turn_pinned(self):
        history = HISTORY + [
            {"role": "user", "content": "x" * 150},
            {"role": "assistant", "content": "y" * 150},
        ] * 10

        result = select_context(
            SYSTEM,
            history,
            "Hello",
            budget=200,
            pin_first=True,
        )

        self.assertEqual(
            result["messages"][0]["content"],
            "My name is Ravi",
        )

        self.assertGreater(result["dropped_turns"], 0)

    def test_oversized_question(self):
        with self.assertRaises(ValueError):
            select_context(
                SYSTEM, [], "x" * 1000, budget=100
            )

    def test_invalid_history(self):
        with self.assertRaises(ValueError):
            select_context(
                SYSTEM, HISTORY[:1], "Hello"
            )


class TestSessions(unittest.TestCase):

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as directory:

            with patch(
                "desk.sessions.SESSION_DIR",
                Path(directory),
            ):
                path = save_session("demo", HISTORY)

                self.assertTrue(path.exists())

                self.assertEqual(
                    load_session("demo"), HISTORY
                )

    def test_path_traversal(self):
        with self.assertRaises(ValueError):
            session_path("../../secret")

    def test_invalid_session_name(self):
        with self.assertRaises(ValueError):
            session_path("invalid name!")

    def test_invalid_session_history(self):
        with self.assertRaises(ValueError):
            save_session("demo", HISTORY[:1])

    def test_session_permissions(self):
        with tempfile.TemporaryDirectory() as directory:

            with patch(
                "desk.sessions.SESSION_DIR",
                Path(directory),
            ):
                path = save_session("demo", HISTORY)

                self.assertEqual(
                    path.stat().st_mode & 0o777,
                    0o600,
                )


if __name__ == "__main__":
    unittest.main()
