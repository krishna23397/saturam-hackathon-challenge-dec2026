"""match_deductions behaviour: the binding rule under every reader, golden cases, fuzzy and model bounds."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from blocks.match_deductions.block import MatchInput, MatchSettings, run
from blocks.match_deductions.readers import Candidate, Reading, make_lookalike, resolve
from conftest import CtxFactory
from contract.block import Context
from contract.model import FakeModel, ModelReply, ModelTimeout

GOLDEN = json.loads((Path(__file__).parents[2] / "tests" / "golden_rules.json").read_text(encoding="utf-8"))


def term(
    aid: str = "A001", retailer: str = "R001", stores: tuple[str, ...] = ("S0001", "S0002"), **kw: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "agreement_id": aid,
        "retailer_id": retailer,
        "store_ids": list(stores),
        "start_date": dt.date(2026, 8, 1),
        "end_date": dt.date(2026, 8, 31),
        "promo_code": f"NV-{retailer}-26-{aid[1:].zfill(4)}",
        "provenance": {"store_ids": aid, "start_date": aid, "end_date": aid},
        "incomplete": [],
    }
    row.update(kw)
    return row


def deduction(
    did: str = "D0001", ref: str = "A001 aug", retailer: str = "R001", stores: tuple[str, ...] = ("S0001",)
) -> dict[str, Any]:
    return {
        "deduction_id": did,
        "_evidence_id": did,
        "retailer_id": retailer,
        "period_start": dt.date(2026, 8, 1),
        "period_end": dt.date(2026, 8, 31),
        "stores_cited": list(stores),
        "reference_text": ref,
    }


def match(
    make_ctx: CtxFactory,
    tmp_path: Path,
    terms: list[dict[str, Any]],
    deductions: list[dict[str, Any]],
    llm: Any = None,
    **settings: Any,
) -> tuple[dict[str, dict[str, Any]], Any, Context]:
    ctx = make_ctx(tmp_path / "d")
    if llm is not None:
        ctx.model = llm
    ctx.store.put("clean", "effective_terms", terms)
    ctx.store.put("clean", "deductions", deductions)
    result = run(MatchInput(), MatchSettings(**settings), ctx)
    rows = {r["deduction_id"]: r for r in ctx.store.get("clean", "deduction_matches")}
    return rows, result, ctx


# ---------------------------------------------------------------- golden cases (shared with the oracle)


def _golden_inputs(case: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    terms = []
    for over in case.get("agreements", [{}]):
        a = {**GOLDEN["defaults"]["agreement"], **over}
        terms.append(
            {
                "agreement_id": a["agreement_id"],
                "retailer_id": a["retailer_id"],
                "store_ids": a["store_ids"],
                "start_date": dt.date.fromisoformat(a["start"]),
                "end_date": dt.date.fromisoformat(a["end"]),
                "promo_code": a["promo_code"],
                "monthly_fee": Decimal(str(a["monthly_fee"])),
                "provenance": {},
                "incomplete": [],
            }
        )
    deductions = []
    for over in case.get("deductions", [{}]):
        d = {**GOLDEN["defaults"]["deduction"], **over}
        deductions.append(
            {
                "deduction_id": d["deduction_id"],
                "retailer_id": d["retailer_id"],
                "period_start": dt.date.fromisoformat(d["period_start"]),
                "period_end": dt.date.fromisoformat(d["period_end"]),
                "stores_cited": d["stores_cited"],
                "reference_text": d["reference_text"],
            }
        )
    return terms, deductions


CASES = [c for c in GOLDEN["cases"] if "expect" in c]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
@pytest.mark.parametrize("strategy", ["exact", "fuzzy"])
def test_golden_matching(case: dict[str, Any], strategy: str, make_ctx: CtxFactory, tmp_path: Path) -> None:
    terms, deductions = _golden_inputs(case)
    rows, _, _ = match(make_ctx, tmp_path, terms, deductions, strategy=strategy)
    for did, want in case["expect"].items():
        assert rows[did]["agreement_ids"] == want["agreement_ids"], (case["id"], did)
        assert rows[did]["needs_analyst"] is False


@pytest.mark.parametrize(
    ("case_id", "reason"),
    [
        ("e01_known_and_unknown_code_together", "mixed_known_unknown"),
        ("e02_fallback_fits_two_agreements", "fallback_ambiguous"),
        ("e03_empty_stores_cited", "empty_stores_cited"),
    ],
)
def test_open_conventions_go_to_the_analyst(
    case_id: str, reason: str, make_ctx: CtxFactory, tmp_path: Path
) -> None:
    case = next(c for c in GOLDEN["cases"] if c["id"] == case_id)
    terms, deductions = _golden_inputs(case)
    rows, _, _ = match(make_ctx, tmp_path, terms, deductions)
    assert rows["D0001"]["needs_analyst"] is True and reason in rows["D0001"]["reasons"]


# ---------------------------------------------------------------- binding rule details


def test_retailer_restriction_and_explicit_and_multiple_references(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    terms = [term("A001"), term("A002", stores=("S0003",)), term("A003", retailer="R002", stores=("S0101",))]
    deductions = [
        deduction("D1", "A001 + NV-R001-26-0002", stores=("S0001", "S0003")),
        deduction("D2", "A001 and NV-R001-26-0001"),  # id and code of the same agreement count once
        deduction("D3", "A003 aug"),  # another retailer's id: no agreement for R001
        deduction("D4", "end cap aug", stores=("S0003",)),  # names nothing: fallback on stores and dates
        deduction("D5", "end cap aug", stores=("S0001", "S0003")),  # fits no single agreement
    ]
    rows, result, _ = match(make_ctx, tmp_path, terms, deductions)
    assert rows["D1"]["agreement_ids"] == ["A001", "A002"] and rows["D1"]["basis"] == "named"
    assert rows["D2"]["agreement_ids"] == ["A001"]
    assert (
        rows["D3"]["agreement_ids"] == []
        and rows["D3"]["basis"] == "none"
        and rows["D3"]["unknown"] == ["A003"]
    )
    assert rows["D4"]["agreement_ids"] == ["A002"] and rows["D4"]["basis"] == "fallback"
    assert rows["D5"]["agreement_ids"] == [] and rows["D5"]["basis"] == "none"
    assert result.output.stats[0].named == 2 + 0 and result.output.stats[0].fallback == 1


def test_fallback_uses_amended_dates_and_cites_the_deciding_files(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    amended = term(
        start_date=dt.date(2026, 6, 1),
        provenance={"store_ids": "A001", "start_date": "A001_amend_1", "end_date": "A001_amend_1"},
    )
    rows, _, _ = match(make_ctx, tmp_path, [amended], [deduction(ref="NutriVale display charges")])
    assert rows["D0001"]["agreement_ids"] == ["A001"] and rows["D0001"]["basis"] == "fallback"
    assert {e["id"] for e in rows["D0001"]["evidence"]} == {"D0001", "A001", "A001_amend_1"}


def test_unseen_id_formats_and_lookalikes_by_shape(make_ctx: CtxFactory, tmp_path: Path) -> None:
    terms = [term("AG-0042", retailer="RT-1", stores=("ST-17",), promo_code="PC-42")]
    deductions = [
        deduction("DED-1", "promo ag0042 sep", retailer="RT-1", stores=("ST-17",)),
        deduction("DED-2", "claim AG-0099", retailer="RT-1", stores=("ST-17",)),  # same shape, unknown
        deduction("DED-3", "PC 42 display", retailer="RT-1", stores=("ST-17",)),
    ]
    rows, _, _ = match(make_ctx, tmp_path, terms, deductions)
    assert rows["DED-1"]["agreement_ids"] == ["AG-0042"]
    assert rows["DED-2"]["agreement_ids"] == [] and rows["DED-2"]["unknown"] == ["AG0099"]
    assert rows["DED-3"]["agreement_ids"] == ["AG-0042"]


def test_incomplete_agreement_is_matched_but_flagged(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows, _, _ = match(make_ctx, tmp_path, [term(incomplete=["threshold_pct"])], [deduction()])
    assert rows["D0001"]["agreement_ids"] == ["A001"] and "incomplete_terms" in rows["D0001"]["reasons"]


def test_resolver_blocks_readers_that_break_the_rule() -> None:
    own = [Candidate("A001", "R001", frozenset({"S1"}), dt.date(2026, 8, 1), dt.date(2026, 8, 31), ("A001",))]
    looks = make_lookalike(["A001", "A777"], [])
    bad = Reading(named={"A777": "A777"}, unknown={"AUG": "Aug"})  # another retailer's id; "Aug" is no code
    result = resolve(
        bad, cited=["S1"], period_start=dt.date(2026, 8, 1), period_end=dt.date(2026, 8, 31),
        candidates=own, looks_like=looks, incomplete=set(),
    )  # fmt: skip
    assert result.agreement_ids == ["A001"] and result.basis == "fallback"
    assert len(result.violations) == 2


def test_settings_cannot_switch_off_binding_rules() -> None:
    with pytest.raises(ValidationError):
        MatchSettings.model_validate({"allow_fuzzy_override": True})


# ---------------------------------------------------------------- fuzzy reader


def test_fuzzy_fixes_malformed_codes_but_never_well_formed_unknowns(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    terms = [term("A001", stores=("S0001",)), term("A002", stores=("S0002",))]
    deductions = [
        deduction("D1", "A0O1 aug", stores=("S0009",)),  # letter O for zero: malformed
        deduction("D2", "NV-R001-26-0011", stores=("S0001",)),  # well formed, one digit off: unknown
        deduction("D3", "NVR00126000X", stores=("S0001",)),  # equally close to both codes
    ]
    exact, _, _ = match(make_ctx, tmp_path, terms, deductions)
    fuzzy, result, _ = match(make_ctx, tmp_path / "f", terms, deductions, strategy="fuzzy")
    assert exact["D1"]["agreement_ids"] == [] and fuzzy["D1"]["agreement_ids"] == ["A001"]
    assert exact["D2"]["agreement_ids"] == fuzzy["D2"]["agreement_ids"] == []
    assert fuzzy["D3"]["needs_analyst"] and "fuzzy_tie" in fuzzy["D3"]["reasons"]
    assert fuzzy["D1"]["scores"]["A001"] == pytest.approx(1.0)
    assert result.output.stats[0].strategy == "fuzzy"


def test_comparison_mode_writes_one_table_per_strategy(make_ctx: CtxFactory, tmp_path: Path) -> None:
    _, result, ctx = match(make_ctx, tmp_path, [term()], [deduction()], compare=["fuzzy"])
    assert [s.strategy for s in result.output.stats] == ["exact", "fuzzy"]
    assert ctx.store.has("kpi", "match_exact") and ctx.store.has("kpi", "match_fuzzy")


# ---------------------------------------------------------------- model reader (FakeModel)


def mreply(
    named: list[tuple[str, str]], unknown: list[tuple[str, str]] | None = None, nothing: bool = False
) -> ModelReply:
    data = {
        "named": [{"code": c, "quote": q} for c, q in named],
        "unknown": [{"code": c, "quote": q} for c, q in unknown or []],
        "names_nothing": nothing,
        "confidence": 0.9,
    }
    return ModelReply(text=json.dumps(data), input_tokens=50, output_tokens=20, cost_usd=0.0005)


def test_model_reader_closed_list_and_quotes(make_ctx: CtxFactory, tmp_path: Path) -> None:
    terms = [term("A001"), term("A002", stores=("S0003",))]
    model = FakeModel([mreply([("A001", "A001")])])
    rows, result, _ = match(
        make_ctx, tmp_path, terms, [deduction(ref="Promo A001 Aug")], model, strategy="model"
    )
    assert rows["D0001"]["agreement_ids"] == ["A001"] and rows["D0001"]["reader"] == "model"
    assert rows["D0001"]["confidence"] == 0.9
    assert result.output.stats[0].model_calls == 1 and result.record.cost_usd == pytest.approx(0.0005)


def test_model_reply_outside_the_list_is_repaired_then_falls_back(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    bad = mreply([("A999", "A001")])  # not in the retailer's list
    model = FakeModel([bad, mreply([("A001", "not in text")])])
    rows, result, _ = match(make_ctx, tmp_path, [term()], [deduction()], model, strategy="model")
    assert rows["D0001"]["reader"] == "exact_fallback" and rows["D0001"]["agreement_ids"] == ["A001"]
    assert result.output.stats[0].reader_fallbacks == 1 and len(model.calls) == 2


def test_model_cannot_invent_an_unknown_code(make_ctx: CtxFactory, tmp_path: Path) -> None:
    model = FakeModel([mreply([], [("AUG", "aug")])])
    rows, result, _ = match(
        make_ctx, tmp_path, [term()], [deduction(ref="end cap aug")], model, strategy="model"
    )
    assert rows["D0001"]["agreement_ids"] == ["A001"] and rows["D0001"]["basis"] == "fallback"
    assert result.output.stats[0].violations_blocked == 1


def test_model_timeout_and_cap_fall_back_to_exact(make_ctx: CtxFactory, tmp_path: Path) -> None:
    model = FakeModel([ModelTimeout("slow")])
    deductions = [deduction("D1"), deduction("D2", "NV-R001-26-0001")]
    rows, result, _ = match(
        make_ctx, tmp_path, [term()], deductions, model, strategy="model", model={"max_calls": 1}
    )
    assert {r["reader"] for r in rows.values()} == {"exact_fallback"}
    assert all(r["agreement_ids"] == ["A001"] for r in rows.values())
    stats = result.output.stats[0]
    assert stats.reader_fallbacks == 2 and stats.model_capped == 1


def test_missing_tables_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path / "e")
    result = run(MatchInput(), MatchSettings(), ctx)
    assert result.output.complete is False and ctx.store.get("clean", "deduction_matches") == []
