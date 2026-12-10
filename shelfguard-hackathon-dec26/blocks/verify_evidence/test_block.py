"""verify_evidence behaviour: a supporting and a non-supporting pack for each reason of Statement 3 p4
"Evidence ids", nonexistent ids, missing matched-agreement citations, and the block run."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pytest

from blocks.verify_evidence.block import VerifyInput, VerifySettings, problems_for, run
from conftest import CtxFactory

AUG = (dt.date(2026, 8, 1), dt.date(2026, 8, 31))
DEDUCTIONS: dict[str, dict[str, Any]] = {
    "D0": {"deduction_id": "D0", "date": dt.date(2026, 9, 2), "period_start": AUG[0], "period_end": AUG[1]},
    "D1": {"deduction_id": "D1", "date": dt.date(2026, 9, 9), "period_start": AUG[0], "period_end": AUG[1]},
    "D9": {
        "deduction_id": "D9",
        "date": "2026-09-01",
        "period_start": "2026-07-01",
        "period_end": "2026-07-31",
    },
}
TERMS: dict[str, dict[str, Any]] = {
    "A1": {
        "agreement_id": "A1",
        "store_ids": ["S1", "S2"],
        "provenance": {
            "start_date": "A1_amend_2",
            "end_date": "A1_amend_2",
            "store_ids": "A1",
            "monthly_fee": "A1_amend_1",
        },
    }
}
DOCS = {"A1", "A1_amend_1", "A1_amend_2"}
VISITS: dict[str, dict[str, Any]] = {
    "V1": {"store_id": "S1", "date": dt.date(2026, 8, 12)},
    "V2": {"store_id": "S1", "date": dt.date(2026, 7, 12)},
    "V3": {"store_id": "S2", "date": "2026-08-20"},
}
STORES = {"S1", "S2", "S3"}


def pack(reason: str, *cites: tuple[str, str], did: str = "D1", **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "deduction_id": did,
        "agreement_ids": ["A1"],
        "finding": "partial" if reason == "over_fee" else "invalid",
        "reason": reason,
        "evidence": [{"source": "deductions", "id": did}, *({"source": s, "id": i} for s, i in cites)],
        "facts": [],
    }
    base.update(kw)
    return base


def problems(p: dict[str, Any]) -> list[str]:
    return problems_for(p, deductions=DEDUCTIONS, terms=TERMS, documents=DOCS, visits=VISITS, stores=STORES)


A1 = ("agreements", "A1")
FAILING_S1 = [{"agreement_id": "A1", "non_complying_stores": ["S1"]}]


@pytest.mark.parametrize(
    ("good", "bad"),
    [
        (pack("duplicate", A1, ("deductions", "D0")), pack("duplicate", A1)),
        (pack("outside_dates", A1, ("agreements", "A1_amend_2")), pack("outside_dates", A1)),
        (pack("wrong_stores", A1, ("stores", "S3")), pack("wrong_stores", ("agreements", "A1_amend_1"))),
        (
            pack("over_fee", A1, ("agreements", "A1_amend_1")),
            pack("over_fee", A1, ("agreements", "A1_amend_2")),
        ),
        (
            pack("below_compliance", A1, ("visits", "V1"), facts=FAILING_S1),
            pack("below_compliance", A1, ("visits", "V2"), facts=FAILING_S1),  # visit outside the period
        ),
    ],
    ids=["duplicate", "outside_dates", "wrong_stores", "over_fee", "below_compliance"],
)
def test_each_reason_has_a_supporting_and_a_failing_pack(good: dict[str, Any], bad: dict[str, Any]) -> None:
    assert problems(good) == []
    assert problems(bad) != []


def test_duplicate_must_cite_an_earlier_deduction_of_the_same_period() -> None:
    later = pack("duplicate", A1, ("deductions", "D1"), did="D0")  # D1 is later than D0
    other_period = pack("duplicate", A1, ("deductions", "D9"))
    assert "duplicate does not cite the earlier deduction" in problems(later)
    assert "duplicate does not cite the earlier deduction" in problems(other_period)


def test_below_compliance_needs_a_non_complying_store() -> None:
    complying = pack("below_compliance", A1, ("visits", "V3"), facts=FAILING_S1)  # S2 complied
    assert problems(complying) == ["below_compliance cites no in-period visit to a non-complying store"]


def test_nonexistent_ids_and_missing_agreement_citations_fail() -> None:
    p = pack("over_fee", ("agreements", "A1_amend_1"), ("visits", "V404"), ("stores", "S404"))
    found = problems(p)
    assert "cited visits/V404 does not exist" in found
    assert "cited stores/S404 does not exist" in found
    assert "does not cite matched agreement A1" in found


def test_run_checks_only_invalid_and_partial(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path / "v")
    ctx.store.put("clean", "evidence_packs", [
        pack("over_fee", A1, ("agreements", "A1_amend_1")),
        pack("over_fee", A1, did="D0"),
        {"deduction_id": "D9", "agreement_ids": ["A1"], "finding": "valid", "reason": None, "evidence": []},
    ])  # fmt: skip
    ctx.store.put("clean", "deductions", list(DEDUCTIONS.values()))
    ctx.store.put("clean", "effective_terms", list(TERMS.values()))
    ctx.store.put("clean", "agreement_documents", [{"doc_id": d} for d in sorted(DOCS)])
    ctx.store.put("clean", "visits_interpreted", [{"visit_id": k, **v} for k, v in VISITS.items()])
    ctx.store.put("clean", "stores", [{"store_id": s} for s in sorted(STORES)])
    out = run(VerifyInput(), VerifySettings(), ctx)
    assert (out.output.packs, out.output.supported, out.output.unsupported) == (3, 1, 1)
    checks = {c["deduction_id"]: c for c in ctx.store.get("clean", "evidence_checks")}
    assert checks["D9"] == {"deduction_id": "D9", "checked": False, "supported": True, "problems": []}
    assert checks["D0"]["supported"] is False


def test_missing_packs_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    out = run(VerifyInput(), VerifySettings(), make_ctx(tmp_path / "e"))
    assert out.output.complete is False and out.record.errors
