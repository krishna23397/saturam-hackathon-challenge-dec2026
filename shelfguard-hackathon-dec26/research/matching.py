"""Matching accuracy against an answer key (spec 03 AI-R4.7). Pure; used by eval and tests only.

- `exact_set_accuracy`: share of all deductions whose `agreement_ids` equal the key's, compared as sets.
- `with_agreement_accuracy`: the pass-test line 1 (S p4): share of deductions that have an agreement in the
  key and get exactly the right `agreement_ids`.
- `confusion`: every mismatch by deduction id, with the key's finding, so errors can be traced to findings.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MatchScore:
    strategy: str
    deductions: int
    exact_set_accuracy: float
    with_agreement: int
    with_agreement_accuracy: float
    needs_analyst: int
    mismatches: list[dict[str, Any]] = field(default_factory=list)


def score(strategy: str, matches: Iterable[dict[str, Any]], key: dict[str, Any]) -> MatchScore:
    truth = {r["deduction_id"]: r for r in key["records"]["deductions"]}
    rows = {m["deduction_id"]: m for m in matches}
    right = with_total = with_right = analyst = 0
    mismatches: list[dict[str, Any]] = []
    for did, record in sorted(truth.items()):
        want = set(record["agreement_ids"])
        got_row = rows.get(did)
        got = set(got_row["agreement_ids"]) if got_row else None
        analyst += int(bool(got_row and got_row.get("needs_analyst")))
        ok = got == want
        right += ok
        if want:
            with_total += 1
            with_right += ok
        if not ok:
            mismatches.append(
                {
                    "deduction_id": did,
                    "expected": sorted(want),
                    "got": None if got is None else sorted(got),
                    "finding": record["finding"],
                    "reason": record["reason"],
                    "reference_text": got_row.get("quotes") if got_row else None,
                }
            )
    n = len(truth)
    return MatchScore(
        strategy=strategy,
        deductions=n,
        exact_set_accuracy=right / n if n else 0.0,
        with_agreement=with_total,
        with_agreement_accuracy=with_right / with_total if with_total else 0.0,
        needs_analyst=analyst,
        mismatches=mismatches,
    )
