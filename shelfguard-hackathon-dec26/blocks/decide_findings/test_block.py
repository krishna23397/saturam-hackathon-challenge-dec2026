"""decide_findings behaviour: each rule alone, every boundary, rule conflicts, two agreements, golden file,
routing at the INR 2,00,000 limit, and sales lift that never changes a decision."""

# Tests compare exact Decimal amounts with int literals on purpose (Decimal(200000) == 200000 is exact).
# mypy: disable-error-code="comparison-overlap"

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.decide_findings.block import DecideInput, DecideSettings, run
from blocks.decide_findings.rules import (
    Claim,
    Decision,
    Terms,
    Visit,
    decide,
    duplicates,
    shows,
    store_outcome,
)
from conftest import CtxFactory
from data.oracle import Agreement, Deduction, match

LIMIT = Decimal(200000)
AUG1, AUG31 = dt.date(2026, 8, 1), dt.date(2026, 8, 31)
STORES = ("S1", "S2", "S3", "S4")


def terms(aid: str = "A1", stores: tuple[str, ...] = STORES, **kw: Any) -> Terms:
    base: dict[str, Any] = {
        "agreement_id": aid,
        "store_ids": frozenset(stores),
        "start": AUG1,
        "end": AUG31,
        "fee": Decimal(100000),
        "threshold": Decimal(75),
        "mechanic": "display",
        "agreed_share": None,
        "provenance": {
            k: aid for k in ("start_date", "end_date", "store_ids", "monthly_fee", "threshold_pct")
        },
    }
    base.update(kw)
    return Terms(**base)


def claim(did: str = "D1", amount: int | str = 100000, stores: tuple[str, ...] = ("S1",), **kw: Any) -> Claim:
    base: dict[str, Any] = {
        "deduction_id": did,
        "date": dt.date(2026, 9, 15),
        "period_start": AUG1,
        "period_end": AUG31,
        "amount": Decimal(str(amount)),
        "stores_cited": stores,
    }
    base.update(kw)
    return Claim(**base)


_n = 0


def visit(store: str, display: bool | None = True, day: dt.date = dt.date(2026, 8, 10), **kw: Any) -> Visit:
    global _n
    _n += 1
    base: dict[str, Any] = {
        "visit_id": f"V{_n:05d}",
        "store_id": store,
        "date": day,
        "display": display,
        "price": None,
        "share": None,
        "out_of_stock": False,
    }
    base.update(kw)
    return Visit(**base)


def all_ok(stores: tuple[str, ...] = STORES) -> list[Visit]:
    return [visit(s) for s in stores]


def run_one(c: Claim, ts: list[Terms], vs: list[Visit], earlier: str | None = None) -> Decision:
    return decide(c, ts, earlier=earlier, visits=vs, limit=LIMIT)


def fra(d: Decision) -> tuple[str, str, Decimal]:
    return d.finding, d.reason, d.disputable_amount


# ---------------------------------------------------------------- each rule alone


def test_rule_1_no_agreement() -> None:
    d = run_one(claim(), [], all_ok())
    assert fra(d) == ("no_agreement", "", 0) and d.route == "analyst" and d.decisive_rule == 1


def test_rule_2_duplicate_uses_date_then_lower_id() -> None:
    a = claim("D0007", date=dt.date(2026, 9, 10))
    b = claim("D0003", date=dt.date(2026, 9, 12))  # later date: the duplicate despite the lower id
    c = claim("D0009", date=dt.date(2026, 9, 10))  # same date as D0007, higher id: duplicate
    other_period = claim("D0010", period_start=dt.date(2026, 7, 1), period_end=dt.date(2026, 7, 31))
    matched = {x.deduction_id: ("A1",) for x in (a, b, c, other_period)}
    assert duplicates([a, b, c, other_period], matched) == {"D0003": "D0007", "D0009": "D0007"}
    d = run_one(b, [terms()], all_ok(), earlier="D0007")
    assert fra(d) == ("invalid", "duplicate", 100000) and any(e.id == "D0007" for e in d.evidence)


def test_duplicate_needs_the_same_agreement_set() -> None:
    a, b = claim("D1"), claim("D2", date=dt.date(2026, 9, 20))
    assert duplicates([a, b], {"D1": ("A1",), "D2": ("A1", "A2")}) == {}


def test_rule_3_outside_dates_cites_the_amendment_that_sets_the_dates() -> None:
    t = terms(
        start=dt.date(2026, 9, 1),
        end=dt.date(2026, 10, 31),
        provenance={"start_date": "A1_amend_2", "end_date": "A1_amend_2"},
    )
    d = run_one(claim(), [t], all_ok())
    assert fra(d) == ("invalid", "outside_dates", 100000)
    assert {e.id for e in d.evidence if e.source == "agreements"} == {"A1", "A1_amend_2"}


def test_rule_4_wrong_stores() -> None:
    d = run_one(claim(stores=("S1", "S9")), [terms()], all_ok())
    assert fra(d) == ("invalid", "wrong_stores", 100000) and any(
        e.source == "stores" and e.id == "S9" for e in d.evidence
    )


def test_rule_5_insufficient_evidence() -> None:
    d = run_one(claim(), [terms()], [visit("S1")])
    assert fra(d) == ("insufficient_evidence", "", 0) and d.route == "analyst"


def test_rule_6_below_compliance_cites_non_complying_visits() -> None:
    vs = [visit("S1", False), visit("S2", False), visit("S3"), visit("S4")]
    d = run_one(claim(), [terms()], vs)
    assert fra(d) == ("invalid", "below_compliance", 100000)
    cited = {e.id for e in d.evidence if e.source == "visits"}
    assert cited == {vs[0].visit_id, vs[1].visit_id}


def test_rule_7_over_fee() -> None:
    d = run_one(claim(amount=125000), [terms()], all_ok())
    assert fra(d) == ("partial", "over_fee", 25000) and d.route == "auto_filed"


def test_valid_when_no_rule_applies() -> None:
    d = run_one(claim(amount=99000), [terms()], all_ok())
    assert fra(d) == ("valid", "", 0) and d.route == "none"
    assert [c.outcome for c in d.trace] == ["pass"] * 7


# ---------------------------------------------------------------- boundaries


def test_coverage_exactly_half_passes_and_one_fewer_is_insufficient() -> None:
    assert run_one(claim(), [terms()], all_ok(("S1", "S2"))).finding == "valid"
    assert run_one(claim(), [terms(stores=("S1", "S2", "S3", "S4", "S5"))], all_ok(("S1", "S2"))).finding == (
        "insufficient_evidence"
    )


def test_mechanic_on_exactly_half_of_visits_fails_the_store() -> None:
    o = store_outcome("S1", [visit("S1", True), visit("S1", False)], terms())
    assert (o.visits, o.shown, o.complies) == (2, 1, False)
    o = store_outcome("S1", [visit("S1", True), visit("S1", True), visit("S1", False)], terms())
    assert o.complies


def test_out_of_stock_on_exactly_half_passes_and_more_than_half_fails() -> None:
    half = [visit("S1", out_of_stock=True), visit("S1")]
    assert store_outcome("S1", half, terms()).complies
    more = [visit("S1", out_of_stock=True), visit("S1", out_of_stock=True), visit("S1")]
    assert not store_outcome("S1", more, terms()).complies
    assert store_outcome(
        "S1", [visit("S1", out_of_stock=None), visit("S1")], terms()
    ).complies  # empty not counted


def test_compliance_equal_to_threshold_passes_and_just_below_fails() -> None:
    three_of_four = [visit("S1", False), visit("S2"), visit("S3"), visit("S4")]
    assert run_one(claim(), [terms()], three_of_four).finding == "valid"  # 3/4 = 75% = threshold
    assert run_one(claim(), [terms(threshold=Decimal("75.01"))], three_of_four).reason == "below_compliance"
    two_thirds = [visit("S1", False), visit("S2"), visit("S3")]
    assert run_one(claim(), [terms(threshold=Decimal("66.67"))], two_thirds).reason == "below_compliance"
    assert run_one(claim(), [terms(threshold=Decimal("66.66"))], two_thirds).finding == "valid"


def test_amount_equal_to_fee_is_valid_and_one_rupee_more_is_partial() -> None:
    assert fra(run_one(claim(amount=100000), [terms()], all_ok())) == ("valid", "", 0)
    assert fra(run_one(claim(amount=100001), [terms()], all_ok())) == ("partial", "over_fee", 1)
    assert fra(run_one(claim(amount="100000.50"), [terms()], all_ok())) == (
        "partial",
        "over_fee",
        Decimal("0.50"),
    )


def test_disputable_amount_at_the_limit_is_filed_and_one_rupee_more_goes_to_the_analyst() -> None:
    at = run_one(
        claim(amount=200000), [terms()], [visit("S1", False), visit("S2", False)] + all_ok(("S3", "S4"))
    )
    assert (at.reason, at.disputable_amount, at.route) == ("below_compliance", 200000, "auto_filed")
    over = run_one(claim(amount=300001), [terms(fee=Decimal(100000))], all_ok())
    assert (over.reason, over.disputable_amount, over.route) == ("over_fee", 200001, "analyst")
    exact = run_one(claim(amount=300000), [terms(fee=Decimal(100000))], all_ok())
    assert (exact.disputable_amount, exact.route) == (200000, "auto_filed")


def test_empty_mechanic_value_does_not_show_it() -> None:
    assert not shows(visit("S1", None), terms())
    vs = [visit("S1", None), visit("S2", None), visit("S3"), visit("S4")]
    assert run_one(claim(), [terms()], vs).reason == "below_compliance"


def test_shelf_share_at_the_agreed_share_shows_it_and_notes_never_override_it() -> None:
    t = terms(mechanic="shelf_placement", agreed_share=Decimal(30))
    assert shows(visit("S1", None, share=Decimal(30), contradict_display=True), t)
    assert not shows(visit("S1", None, share=Decimal("29.9")), t)
    assert not shows(visit("S1", None, share=None), t)


def test_notes_override_one_way_only() -> None:
    t = terms()
    assert not shows(visit("S1", True, contradict_display=True), t)  # true + negative note -> not shown
    assert not shows(visit("S1", False, contradict_display=True), t)  # false stays false
    assert shows(visit("S1", True, contradict_price=True), t)  # a price note never touches display
    p = terms(mechanic="price_cut")
    assert not shows(visit("S1", None, price=True, contradict_price=True), p)
    assert shows(visit("S1", None, price=True), p)


def test_notes_override_can_decide_the_finding() -> None:
    vs = [
        visit("S1", contradict_display=True),
        visit("S2", contradict_display=True),
        visit("S3"),
        visit("S4"),
    ]
    d = run_one(claim(), [terms()], vs)
    assert d.reason == "below_compliance" and d.facts[0].overridden == 2


# ---------------------------------------------------------------- conflicts between rules


def test_duplicate_beats_outside_dates() -> None:
    t = terms(start=dt.date(2026, 9, 1), end=dt.date(2026, 9, 30))
    assert run_one(claim(), [t], all_ok(), earlier="D0").reason == "duplicate"


def test_outside_dates_beats_below_compliance() -> None:
    t = terms(start=dt.date(2026, 9, 1), end=dt.date(2026, 9, 30))
    assert run_one(claim(), [t], [visit(s, False) for s in STORES]).reason == "outside_dates"


def test_wrong_stores_beats_insufficient_and_below() -> None:
    assert run_one(claim(stores=("S9",)), [terms()], []).reason == "wrong_stores"


def test_insufficient_beats_below_and_over_fee() -> None:
    assert run_one(claim(amount=500000), [terms()], [visit("S1", False)]).finding == "insufficient_evidence"


def test_below_compliance_with_amount_over_fee_disputes_the_full_amount() -> None:
    t = terms(threshold=Decimal(80))
    vs = [visit("S1", False), visit("S2", False), visit("S3"), visit("S4")]
    assert fra(run_one(claim(amount=140000), [t], vs)) == ("invalid", "below_compliance", 140000)


# ---------------------------------------------------------------- two agreements


A2_STORES = ("S5", "S6", "S7", "S8")


def two() -> list[Terms]:
    return [terms(), terms("A2", A2_STORES, fee=Decimal(50000))]


def test_two_agreements_fee_is_summed_and_stores_combined() -> None:
    vs = all_ok() + all_ok(A2_STORES)
    assert run_one(claim(amount=150000, stores=("S1", "S6")), two(), vs).finding == "valid"
    assert fra(run_one(claim(amount=160000, stores=("S1", "S6")), two(), vs)) == (
        "partial",
        "over_fee",
        10000,
    )
    assert run_one(claim(stores=("S1", "S9")), two(), vs).reason == "wrong_stores"


def test_two_agreements_one_failing_decides() -> None:
    vs = all_ok() + [visit(s, False) for s in A2_STORES]
    assert run_one(claim(amount=150000, stores=("S1",)), two(), vs).reason == "below_compliance"
    assert run_one(claim(stores=("S1",)), two(), all_ok()).finding == "insufficient_evidence"
    late = [terms(), terms("A2", A2_STORES, start=dt.date(2026, 9, 1), end=dt.date(2026, 9, 30))]
    assert run_one(claim(stores=("S1",)), late, all_ok() + all_ok(A2_STORES)).reason == "outside_dates"


# ---------------------------------------------------------------- undecidable cases and money


def test_open_cases_keep_the_rule_result_but_go_to_the_analyst() -> None:
    d = decide(
        claim(amount=125000),
        [terms()],
        earlier=None,
        visits=all_ok(),
        limit=LIMIT,
        needs_analyst=["fuzzy_tie"],
    )
    assert fra(d) == ("partial", "over_fee", 25000) and (d.route, d.route_reason) == ("analyst", "fuzzy_tie")
    d = run_one(claim(), [terms(threshold=None)], all_ok())
    assert d.route == "analyst" and "missing threshold" in d.route_reason


def test_money_is_exact_decimal() -> None:
    d = run_one(claim(amount="100000.10"), [terms(fee=Decimal("99999.95"))], all_ok())
    assert d.disputable_amount == Decimal("0.15") and isinstance(d.disputable_amount, Decimal)


def test_visits_outside_the_month_or_stores_do_not_count() -> None:
    vs = [visit(s, day=dt.date(2026, 7, 31)) for s in STORES] + [visit("S9")]
    assert run_one(claim(), [terms()], vs).finding == "insufficient_evidence"


# ---------------------------------------------------------------- golden file (shared with the oracle)

GOLDEN = json.loads((Path(__file__).parents[2] / "tests" / "golden_rules.json").read_text(encoding="utf-8"))
GOLDEN_CASES = [c for c in GOLDEN["cases"] if "expect" in c]


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[c["id"] for c in GOLDEN_CASES])
def test_golden_cases(case: dict[str, Any]) -> None:
    defaults = GOLDEN["defaults"]
    agreements = [{**defaults["agreement"], **a} for a in case.get("agreements", [{}])]

    def dec(x: Any) -> Decimal | None:
        return None if x is None else Decimal(str(x))

    oracle_ags = [
        Agreement(
            agreement_id=a["agreement_id"],
            retailer_id=a["retailer_id"],
            store_ids=frozenset(a["store_ids"]),
            start=dt.date.fromisoformat(a["start"]),
            end=dt.date.fromisoformat(a["end"]),
            monthly_fee=Decimal(str(a["monthly_fee"])),
            threshold_pct=Decimal(str(a["threshold_pct"])),
            mechanic=a["mechanic"],
            agreed_share_pct=dec(a["agreed_share_pct"]),
            promo_code=a["promo_code"],
        )
        for a in agreements
    ]
    engine_terms = {
        a.agreement_id: terms(a.agreement_id, tuple(a.store_ids), start=a.start, end=a.end, fee=a.monthly_fee,
                              threshold=a.threshold_pct, mechanic=a.mechanic, agreed_share=a.agreed_share_pct)
        for a in oracle_ags
    }  # fmt: skip
    claims, matched = [], {}
    for over in case.get("deductions", [{}]):
        d = {**defaults["deduction"], **over}
        ded = Deduction(d["deduction_id"], d["retailer_id"], dt.date.fromisoformat(d["date"]),
                        dt.date.fromisoformat(d["period_start"]), dt.date.fromisoformat(d["period_end"]),
                        Decimal(str(d["amount"])), tuple(d["stores_cited"]), d["reference_text"])  # fmt: skip
        matched[ded.deduction_id] = match(ded, oracle_ags)
        claims.append(claim(ded.deduction_id, d["amount"], ded.stores_cited, date=ded.date,
                            period_start=ded.period_start, period_end=ded.period_end))  # fmt: skip
    vs: list[Visit] = []
    for entry in case.get("visits", []):
        v = {**defaults["visit"], **entry}
        for s in v["stores"]:
            vs.append(
                visit(
                    s,
                    v["display_present"],
                    day=dt.date.fromisoformat(v["date"]),
                    price=v["promo_price_seen"],
                    out_of_stock=v["out_of_stock"],
                    share=dec(v["shelf_share_pct"]),
                    contradict_display=v["negative_display"],
                    contradict_price=v["negative_price"],
                )
            )
    earlier = duplicates(claims, matched)
    for c in claims:
        got = run_one(c, [engine_terms[a] for a in matched[c.deduction_id]], vs, earlier.get(c.deduction_id))
        want = case["expect"][c.deduction_id]
        expected = (want["finding"], want["reason"], Decimal(str(want["disputable_amount"])))
        assert (got.finding, got.reason, got.disputable_amount) == expected, (case["id"], c.deduction_id)


# ---------------------------------------------------------------- block


def _block_ctx(make_ctx: CtxFactory, tmp_path: Path, sales_units: int) -> Any:
    ctx = make_ctx(tmp_path / f"b{sales_units}")
    ded = [
        {"deduction_id": "D1", "_evidence_id": "D1", "date": dt.date(2026, 9, 15), "period_start": AUG1,
         "period_end": AUG31, "amount": Decimal(120000), "stores_cited": ["S1"]},
        {"deduction_id": "D2", "_evidence_id": "D2", "date": dt.date(2026, 9, 16), "period_start": AUG1,
         "period_end": AUG31, "amount": Decimal(90000), "stores_cited": ["S1"]},
    ]  # fmt: skip
    ctx.store.put("clean", "deductions", ded)
    ctx.store.put("clean", "deduction_matches", [
        {"deduction_id": "D1", "agreement_ids": ["A1"], "reasons": []},
        {"deduction_id": "D2", "agreement_ids": ["A1"], "reasons": []},
    ])  # fmt: skip
    ctx.store.put("clean", "effective_terms", [
        {"agreement_id": "A1", "store_ids": list(STORES), "start_date": AUG1, "end_date": AUG31,
         "monthly_fee": Decimal(100000), "threshold_pct": Decimal(75), "mechanic": "display",
         "agreed_share_pct": None, "provenance": {"monthly_fee": "A1_amend_1"}, "incomplete": []},
    ])  # fmt: skip
    ctx.store.put("clean", "visits_interpreted", [
        {"_evidence_id": f"V{i}", "store_id": s, "date": dt.date(2026, 8, 10), "display_present": True,
         "promo_price_seen": None, "shelf_share_pct": None, "out_of_stock": False,
         "notes_contradict_display": False, "notes_contradict_price": False}
        for i, s in enumerate(STORES)
    ])  # fmt: skip
    ctx.store.put(
        "kpi", "promo_sales_summary", [{"agreement_id": "A1", "month": "2026-08", "lift": sales_units}]
    )
    return ctx


def test_block_decides_routes_and_cites(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = _block_ctx(make_ctx, tmp_path, 1)
    result = run(DecideInput(), DecideSettings(), ctx)
    rows = {r["deduction_id"]: r for r in ctx.store.get("clean", "findings")}
    assert (rows["D1"]["finding"], rows["D1"]["disputable_amount"], rows["D1"]["route"]) == (
        "partial",
        20000,
        "auto_filed",
    )
    assert {"source": "agreements", "id": "A1_amend_1", "quote": None} in rows["D1"]["evidence"]
    assert (rows["D2"]["reason"], rows["D2"]["disputable_amount"]) == ("duplicate", 90000)
    assert result.output.by_route == {"auto_filed": 2} and result.output.auto_filed_amount_inr == 110000
    assert result.record.model_calls == 0


def test_sales_lift_never_changes_a_decision(make_ctx: CtxFactory, tmp_path: Path) -> None:
    decisions = []
    for units in (0, 10**9):
        ctx = _block_ctx(make_ctx, tmp_path, units)
        run(DecideInput(), DecideSettings(), ctx)
        decisions.append(
            [
                (r["finding"], r["reason"], r["disputable_amount"], r["route"])
                for r in ctx.store.get("clean", "findings")
            ]
        )
    assert decisions[0] == decisions[1]


def test_missing_tables_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path / "e")
    result = run(DecideInput(), DecideSettings(), ctx)
    assert result.output.complete is False and ctx.store.get("clean", "findings") == []
