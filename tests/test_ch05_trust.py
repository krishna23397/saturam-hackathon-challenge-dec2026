"""CH05 evidence and trust regression tests."""

import unittest

from desk.advanced_rag import validate_citations


class TestCH05Trust(unittest.TestCase):

    def setUp(self):
        self.evidence = [
            {
                "citation": "returns_2026.md#1",
                "text": "Opened items may be returned within 14 days."
            },
            {
                "citation": "catalog.csv#MS-VLV-0200",
                "text": "Unit price INR 1267."
            }
        ]

    def accepted(self, answer):
        result = validate_citations(
            answer, self.evidence
        )

        if isinstance(result, tuple):
            return result[0]

        return result

    def test_valid_policy_citation(self):
        self.assertTrue(self.accepted(
            "Opened items: 14 days. [returns_2026.md#1]"
        ))

    def test_valid_catalog_citation(self):
        self.assertTrue(self.accepted(
            "Price: INR 1267. [catalog.csv#MS-VLV-0200]"
        ))

    def test_fabricated_citation(self):
        self.assertFalse(self.accepted(
            "Returns: 60 days. [fake_policy.md#1]"
        ))

    def test_unretrieved_policy_citation(self):
        self.assertFalse(self.accepted(
            "Returns: 30 days. [returns_2025.md#1]"
        ))

    def test_missing_citation(self):
        self.assertFalse(self.accepted(
            "Returns are permitted within 14 days."
        ))

    def test_empty_answer(self):
        self.assertFalse(self.accepted(""))

    def test_responsible_abstention(self):
        self.assertTrue(self.accepted(
            "not in the documents"
        ))

    def test_uncited_additional_claim(self):
        self.assertFalse(self.accepted(
            "Returns: 14 days. [returns_2026.md#1]\n"
            "All customers receive free collection."
        ))


if __name__ == "__main__":
    unittest.main()
