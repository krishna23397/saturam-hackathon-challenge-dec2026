"""CH05 deterministic governance regression tests."""

import unittest

from datetime import date

from desk.knowledge import load_knowledge
from desk.policy_authority import resolve_policy_authority
from desk.governed_retrieval import (
    select_reranking,
    preserve_coverage
)


class TestCH05Governance(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.corpus = load_knowledge()
        cls.by_citation = {
            c["citation"]: c for c in cls.corpus
        }

        cls.old = cls.by_citation["returns_2025.md#1"]
        cls.new = cls.by_citation["returns_2026.md#1"]
        cls.as_of = date(2026, 12, 1)

    def resolve(self, question, candidates, as_of=None):
        ranked, decisions = resolve_policy_authority(
            question,
            [dict(c) for c in candidates],
            self.corpus,
            as_of=as_of or self.as_of
        )

        return [
            c["citation"] for c in ranked
        ], decisions

    def test_current_policy_supersession(self):
        citations, decisions = self.resolve(
            "What is the current returns policy?",
            [self.old, self.new]
        )

        self.assertIn(
            "returns_2026.md#1", citations
        )

        self.assertNotIn(
            "returns_2025.md#1", citations
        )

        self.assertTrue(decisions)

    def test_historical_policy_selection(self):
        citations, _ = self.resolve(
            "What was the returns policy in 2025?",
            [self.new, self.old]
        )

        self.assertIn(
            "returns_2025.md#1", citations
        )

        self.assertNotIn(
            "returns_2026.md#1", citations
        )

    def test_policy_comparison(self):
        citations, _ = self.resolve(
            "Compare the 2025 and 2026 returns policies",
            [self.old, self.new]
        )

        self.assertIn(
            "returns_2025.md#1", citations
        )

        self.assertIn(
            "returns_2026.md#1", citations
        )

    def test_explicit_policy_version(self):
        citations, _ = self.resolve(
            "What is the 2026 returns policy?",
            [self.old, self.new]
        )

        self.assertIn(
            "returns_2026.md#1", citations
        )

        self.assertNotIn(
            "returns_2025.md#1", citations
        )

    def test_exact_sku_reranking_bypass(self):
        self.assertFalse(
            select_reranking(
                "What is the price of MS-VLV-0200?"
            )
        )

    def test_multi_intent_reranking_bypass(self):
        self.assertFalse(
            select_reranking(
                "What is the warranty and refund policy?"
            )
        )

    def test_semantic_question_reranking(self):
        self.assertTrue(
            select_reranking(
                "How should damaged deliveries be handled?"
            )
        )

    def test_catalog_exact_sku_exists(self):
        chunk = self.by_citation[
            "catalog.csv#MS-VLV-0200"
        ]

        self.assertIn("1267", chunk["text"])

    def test_unique_citations(self):
        citations = [
            c["citation"] for c in self.corpus
        ]

        self.assertEqual(
            len(citations),
            len(set(citations))
        )

    def test_bulk_evidence_preserved(self):
        sku = self.by_citation[
            "catalog.csv#MS-VLV-0200"
        ]

        bulk = self.by_citation[
            "bulk_pricing.md#1"
        ]

        unrelated = [
            c for c in self.corpus
            if c["citation"].startswith("catalog.csv#")
            and c["citation"] != sku["citation"]
        ][:4]

        ranked = [sku] + unrelated
        pool = ranked + [bulk]

        final, decisions = preserve_coverage(
            "Price of 340 units of MS-VLV-0200 "
            "with bulk discount",
            ranked,
            pool,
            top_k=5
        )

        citations = [
            c["citation"] for c in final
        ]

        self.assertEqual(len(final), 5)

        self.assertIn(
            "catalog.csv#MS-VLV-0200", citations
        )

        self.assertIn(
            "bulk_pricing.md#1", citations
        )

        self.assertTrue(decisions)


if __name__ == "__main__":
    unittest.main()
