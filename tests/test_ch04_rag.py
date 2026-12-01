import unittest
from unittest.mock import patch

from desk.rag import (
    validate_citations,
    ask_grounded
)


class TestChallenge04(unittest.TestCase):

    def setUp(self):
        self.evidence = [
            {
                "citation": "returns_2026.md#1",
                "text": "Opened items: 14 days.",
                "token_count": 10,
                "similarity": 0.85
            }
        ]

    def test_valid_citation(self):
        valid, _, _ = validate_citations(
            "Return within 14 days. [returns_2026.md#1]",
            self.evidence
        )
        self.assertTrue(valid)

    def test_unknown_citation(self):
        valid, error, _ = validate_citations(
            "Return within 14 days. [fake.md#1]",
            self.evidence
        )
        self.assertFalse(valid)
        self.assertEqual(error, "UnknownCitation")

    def test_missing_citation(self):
        valid, _, _ = validate_citations(
            "Return within 14 days.",
            self.evidence
        )
        self.assertFalse(valid)

    def test_uncited_answer_line(self):
        valid, _, _ = validate_citations(
            "14 days. [returns_2026.md#1]\n"
            "A fee of INR 500 applies.",
            self.evidence
        )
        self.assertFalse(valid)

    def test_empty_answer(self):
        valid, _, _ = validate_citations(
            "",
            self.evidence
        )
        self.assertFalse(valid)

    def test_responsible_abstention(self):
        valid, _, citations = validate_citations(
            "not in the documents",
            self.evidence
        )
        self.assertTrue(valid)
        self.assertEqual(citations, [])

    def test_partial_answer(self):
        valid, _, _ = validate_citations(
            "14 days. [returns_2026.md#1]\n"
            "Not in the documents: restocking fee",
            self.evidence
        )
        self.assertTrue(valid)

    def test_missing_information_only(self):
        valid, _, _ = validate_citations(
            "Not in the documents: restocking fee",
            self.evidence
        )
        self.assertFalse(valid)

    @patch("desk.rag.ask")
    @patch("desk.rag.retrieve")
    def test_grounded_answer(self, retrieve, ask):
        retrieve.return_value = (
            self.evidence, 0.01
        )

        ask.return_value = (
            "14 days. [returns_2026.md#1]",
            {"status": "success"}
        )

        answer, metrics, _ = ask_grounded(
            "Return window?"
        )

        retrieve.assert_called_once_with(
            "Return window?", top_k=4
        )

        self.assertEqual(
            metrics["answer_status"], "answered"
        )

        self.assertEqual(
            ask.call_args.kwargs["provider"], "azure"
        )

    @patch("desk.rag.ask")
    @patch("desk.rag.retrieve")
    def test_invalid_answer_blocked(self, retrieve, ask):
        retrieve.return_value = (
            self.evidence, 0.01
        )

        ask.return_value = (
            "Return within 90 days. [fake.md#1]",
            {"status": "success"}
        )

        answer, metrics, _ = ask_grounded(
            "Return window?"
        )

        self.assertEqual(
            metrics["answer_status"], "blocked"
        )

        self.assertNotIn("90 days", answer)

    @patch("desk.rag.ask")
    @patch("desk.rag.retrieve")
    def test_provider_failure(self, retrieve, ask):
        retrieve.return_value = (
            self.evidence, 0.01
        )

        ask.return_value = (
            "", {"status": "failed"}
        )

        _, metrics, _ = ask_grounded(
            "Return window?"
        )

        self.assertEqual(
            metrics["answer_status"], "failed"
        )

    @patch("desk.rag.ask")
    @patch("desk.rag.retrieve")
    def test_raw_followup_retrieval(self, retrieve, ask):
        retrieve.return_value = (
            self.evidence, 0.01
        )

        ask.return_value = (
            "not in the documents",
            {"status": "success"}
        )

        ask_grounded(
            "What about for bulk?",
            history=[
                {
                    "role": "user",
                    "content": "What discounts apply?"
                }
            ]
        )

        retrieve.assert_called_once_with(
            "What about for bulk?", top_k=4
        )


if __name__ == "__main__":
    unittest.main()
