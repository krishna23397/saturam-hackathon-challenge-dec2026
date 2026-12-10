"""Golden-case tests for data/oracle.py (spec 01 task 1.2, DF-R12, DF-R18.2)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

from data.oracle import (
    Agreement,
    ConventionError,
    Deduction,
    Mechanic,
    Verdict,
    Visit,
    compact,
    evaluate,
    read_reference,
)

GOLDEN = json.loads((Path(__file__).parent / "golden_rules.json").read_text(encoding="utf-8"))
CASES: list[dict[str, Any]] = GOLDEN["cases"]
DEFAULTS: dict[str, dict[str, Any]] = GOLDEN["defaults"]


def _dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _agreement(over: dict[str, Any]) -> Agreement:
    a = {**DEFAULTS["agreement"], **over}
    fee = _dec(a["monthly_fee"])
    threshold = _dec(a["threshold_pct"])
    assert fee is not None and threshold is not None
    return Agreement(
        agreement_id=a["agreement_id"],
        retailer_id=a["retailer_id"],
        store_ids=frozenset(a["store_ids"]),
        start=date.fromisoformat(a["start"]),
        end=date.fromisoformat(a["end"]),
        monthly_fee=fee,
        threshold_pct=threshold,
        mechanic=cast(Mechanic, a["mechanic"]),
        agreed_share_pct=_dec(a["agreed_share_pct"]),
        promo_code=a["promo_code"],
    )


def _deduction(over: dict[str, Any]) -> Deduction:
    d = {**DEFAULTS["deduction"], **over}
    amount = _dec(d["amount"])
    assert amount is not None
    return Deduction(
        deduction_id=d["deduction_id"],
        retailer_id=d["retailer_id"],
        date=date.fromisoformat(d["date"]),
        period_start=date.fromisoformat(d["period_start"]),
        period_end=date.fromisoformat(d["period_end"]),
        amount=amount,
        stores_cited=tuple(d["stores_cited"]),
        reference_text=d["reference_text"],
    )


def _visits(entries: list[dict[str, Any]]) -> list[Visit]:
    out: list[Visit] = []
    for entry in entries:
        v = {**DEFAULTS["visit"], **entry}
        for store_id in v["stores"]:
            out.append(
                Visit(
                    visit_id=f"V{len(out) + 1:05d}",
                    store_id=store_id,
                    date=date.fromisoformat(v["date"]),
                    display_present=v["display_present"],
                    shelf_share_pct=_dec(v["shelf_share_pct"]),
                    promo_price_seen=v["promo_price_seen"],
                    out_of_stock=v["out_of_stock"],
                    negative_display=v["negative_display"],
                    negative_price=v["negative_price"],
                )
            )
    return out


def _run(case: dict[str, Any]) -> dict[str, Verdict]:
    agreements = [_agreement(a) for a in case.get("agreements", [{}])]
    deductions = [_deduction(d) for d in case.get("deductions", [{}])]
    return evaluate(agreements, deductions, _visits(case.get("visits", [])))


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_golden_case(case: dict[str, Any]) -> None:
    if "expect_error" in case:
        assert case["expect_error"] == "ConventionError"
        with pytest.raises(ConventionError):
            _run(case)
        return
    verdicts = _run(case)
    assert set(verdicts) == set(case["expect"])
    for deduction_id, want in case["expect"].items():
        got = verdicts[deduction_id]
        assert got.finding == want["finding"], deduction_id
        assert got.reason == want["reason"], deduction_id
        assert got.disputable_amount == Decimal(str(want["disputable_amount"])), deduction_id
        assert list(got.agreement_ids) == want["agreement_ids"], deduction_id
        if "overridden_visits" in want:
            assert sum(f.overridden_visits for f in got.facts) == want["overridden_visits"], deduction_id


def test_golden_file_covers_every_finding_reason_and_error() -> None:
    expectations = [w for c in CASES if "expect" in c for w in c["expect"].values()]
    assert {w["finding"] for w in expectations} == {
        "valid",
        "invalid",
        "partial",
        "no_agreement",
        "insufficient_evidence",
    }
    assert {w["reason"] for w in expectations} == {
        "",
        "below_compliance",
        "outside_dates",
        "wrong_stores",
        "duplicate",
        "over_fee",
    }
    assert sum(1 for c in CASES if "expect_error" in c) >= 3
    assert len({c["id"] for c in CASES}) == len(CASES)


def test_zero_amount_findings_have_empty_reason() -> None:
    for case in CASES:
        if "expect" not in case:
            continue
        for verdict in _run(case).values():
            if verdict.finding in ("valid", "no_agreement", "insufficient_evidence"):
                assert verdict.reason == "" and verdict.disputable_amount == 0
            else:
                assert verdict.reason != "" and verdict.disputable_amount > 0


def test_evaluate_does_not_depend_on_input_order() -> None:
    case = next(c for c in CASES if c["id"] == "c05_duplicate_by_later_date")
    forward = _run(case)
    reversed_case = {**case, "deductions": list(reversed(case["deductions"]))}
    assert _run(reversed_case) == forward


def test_compact_and_reference_reading() -> None:
    a001 = _agreement({})
    assert compact("nv-r001 26/0001") == "NVR001260001"
    assert read_reference("NV R001 26 0001", [a001]).named == ("A001",)
    assert read_reference("a001", [a001]).named == ("A001",)
    near = read_reference("NV-R001-26-0011", [a001])
    assert near.named == () and near.unknown == ("NVR001260011",)
    assert read_reference("aug end cap display", [a001]) == read_reference("", [a001])


def test_duplicate_agreement_ids_are_rejected() -> None:
    with pytest.raises(ConventionError):
        evaluate([_agreement({}), _agreement({})], [_deduction({})], [])
