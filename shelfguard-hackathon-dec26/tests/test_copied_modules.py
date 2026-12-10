"""Modules copied between blocks (blocks never import each other, handbook §4 rule 3) must stay identical."""

from __future__ import annotations

from pathlib import Path

import pytest

BLOCKS = Path(__file__).parents[1] / "blocks"
COPIES = [
    ("decide_findings/rules.py", "investigate_evidence/rules.py"),
    ("extract_terms/structured.py", "match_deductions/structured.py"),
    *[
        ("extract_terms/quality.py", f"{b}/quality.py")
        for b in (
            "resolve_amendments",
            "match_deductions",
            "decide_findings",
            "build_graph",
            "investigate_evidence",
        )
    ],
]


@pytest.mark.parametrize(("source", "copy"), COPIES)
def test_copies_are_identical(source: str, copy: str) -> None:
    assert (BLOCKS / source).read_text(encoding="utf-8") == (BLOCKS / copy).read_text(encoding="utf-8"), copy
