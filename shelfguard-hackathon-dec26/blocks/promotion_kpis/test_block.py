"""promotion_kpis behaviour: exact-half boundaries, mechanic rules, month and store filters, sales phases."""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.promotion_kpis.block import PromotionKpisInput, PromotionKpisSettings, months_between, run
from conftest import CtxFactory, layer_settings
from contract.block import Context


@pytest.fixture()
def settings() -> PromotionKpisSettings:
    return PromotionKpisSettings.model_validate(layer_settings("promotion_kpis"))


def term(
    aid: str = "A1",
    stores: tuple[str, ...] = ("S1", "S2", "S3", "S4"),
    mechanic: str = "display",
    start: str = "2026-08-01",
    end: str = "2026-08-31",
    share: str | None = None,
) -> dict[str, Any]:
    return {
        "agreement_id": aid,
        "retailer_id": "R1",
        "store_ids": list(stores),
        "product_ids": ["P1"],
        "mechanic": mechanic,
        "start_date": start,
        "end_date": end,
        "monthly_fee": "100000",
        "threshold_pct": "80",
        "agreed_share_pct": share,
        "promo_code": "NV-R1-26-0001",
        "provenance": {},
    }


def visit(vid: str, store: str, day: str = "2026-08-10", **kw: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "_evidence_id": vid,
        "store_id": store,
        "date": date.fromisoformat(day),
        "month": day[:7],
        "display_present": True,
        "display_effective": True,
        "price_effective": True,
        "shelf_share_pct": Decimal("35"),
        "out_of_stock": False,
    }
    row.update(kw)
    return row


def setup(
    ctx: Context,
    terms: list[dict[str, Any]],
    visits: list[dict[str, Any]],
    panel: list[dict[str, Any]] | None = None,
    deductions: list[dict[str, Any]] | None = None,
) -> None:
    ctx.store.put("clean", "effective_terms", terms)
    ctx.store.put("clean", "visits_interpreted", visits)
    ctx.store.put("clean", "deductions", deductions or [])
    ctx.store.put("kpi", "weekly_sales_panel", panel or [])


def by_key(ctx: Context, table: str, *keys: str) -> dict[tuple[Any, ...], dict[str, Any]]:
    return {tuple(r[k] for k in keys): r for r in ctx.store.get("kpi", table)}


def test_coverage_is_an_exact_fraction_and_exactly_half_is_kept(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    setup(ctx, [term()], [visit("V1", "S1"), visit("V2", "S2"), visit("V3", "S2", "2026-08-20")])
    run(PromotionKpisInput(), settings, ctx)
    cov = by_key(ctx, "promo_coverage", "agreement_id", "month")[("A1", "2026-08")]
    assert (cov["coverage_num"], cov["coverage_den"]) == (2, 4)  # exactly half: no rounding, no decision
    assert cov["visited_store_ids"] == ["S1", "S2"] and cov["in_effective_dates"] is True


def test_store_compliance_boundaries(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    visits = [
        # S1: mechanic shown on exactly half of the visits -> does not comply
        visit("V1", "S1"),
        visit("V2", "S1", "2026-08-20", display_effective=False),
        # S2: out of stock on exactly half of the visits -> complies (no more than half)
        visit("V3", "S2"),
        visit("V4", "S2", "2026-08-20", out_of_stock=True),
        # S3: raw checkbox true but notes turned it false; empty value never shows the mechanic
        visit("V5", "S3", display_effective=False),
        visit("V6", "S3", "2026-08-20", display_present=None, display_effective=None),
        # S4: shows it on 2 of 3 visits -> complies
        visit("V7", "S4"),
        visit("V8", "S4", "2026-08-15"),
        visit("V9", "S4", "2026-08-25", display_effective=False),
    ]
    setup(ctx, [term()], visits)
    run(PromotionKpisInput(), settings, ctx)
    rows = by_key(ctx, "promo_store_compliance", "store_id")
    assert rows[("S1",)]["store_complies"] is False and rows[("S1",)]["successes"] == 1
    assert rows[("S1",)]["noncomplying_visit_ids"] == ["V1", "V2"]  # citations for a later finding
    assert rows[("S2",)]["store_complies"] is True and rows[("S2",)]["oos_true"] == 1
    assert rows[("S3",)]["store_complies"] is False and rows[("S3",)]["mechanic_empty"] == 1
    assert rows[("S4",)]["store_complies"] is True and rows[("S4",)]["noncomplying_visit_ids"] == []
    comp = by_key(ctx, "promo_compliance", "agreement_id", "month")[("A1", "2026-08")]
    assert (comp["rate_num"], comp["rate_den"]) == (2, 4) and comp["threshold_pct"] == Decimal("80")
    assert "below" not in str(comp) and "finding" not in comp  # threshold carried, never compared


def test_shelf_share_at_agreed_share_counts_and_empty_does_not(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    visits = [
        visit("V1", "S1", shelf_share_pct=Decimal("30")),
        visit("V2", "S2", shelf_share_pct=Decimal("29.9")),
        visit("V3", "S3", shelf_share_pct=None),
    ]
    setup(ctx, [term(mechanic="shelf_placement", share="30", stores=("S1", "S2", "S3"))], visits)
    run(PromotionKpisInput(), settings, ctx)
    rows = by_key(ctx, "promo_store_compliance", "store_id")
    assert [rows[(s,)]["store_complies"] for s in ("S1", "S2", "S3")] == [True, False, False]


def test_price_cut_uses_effective_price(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    setup(ctx, [term(mechanic="price_cut", stores=("S1",))], [visit("V1", "S1", price_effective=False)])
    run(PromotionKpisInput(), settings, ctx)
    assert by_key(ctx, "promo_store_compliance", "store_id")[("S1",)]["store_complies"] is False


def test_only_visits_in_the_month_to_the_agreements_stores_count(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    visits = [visit("V1", "S1"), visit("V2", "S1", "2026-09-02"), visit("V3", "S9")]
    deductions = [{"retailer_id": "R1", "month": "2026-09"}]  # a deduction for a month outside the dates
    setup(ctx, [term()], visits, deductions=deductions)
    run(PromotionKpisInput(), settings, ctx)
    cov = by_key(ctx, "promo_coverage", "agreement_id", "month")
    assert cov[("A1", "2026-08")]["visited_store_ids"] == ["S1"]
    assert cov[("A1", "2026-09")]["in_effective_dates"] is False  # computed, the date rule is applied later
    assert by_key(ctx, "promo_store_compliance", "month", "store_id")[("2026-08", "S1")]["visits"] == 1


def test_overlapping_agreements_are_a_data_error(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    setup(ctx, [term("A1", ("S1", "S2")), term("A2", ("S2", "S3")), term("A3", ("S9",))], [])
    result = run(PromotionKpisInput(), settings, ctx)
    overlaps = [i for i in result.output.issues if i.check == "overlapping_agreements"]
    assert result.output.overlaps == 1 and overlaps[0].record_id == "S2|2026-08"
    assert overlaps[0].severity == "error" and overlaps[0].raw_value == "A1|A2"


def test_weekly_sales_phases_and_lift(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    panel = []
    week = date(2026, 6, 1)  # Monday, 9 weeks before the start
    while week <= date(2026, 10, 26):
        units = Decimal(20) if date(2026, 8, 1) <= week <= date(2026, 8, 31) else Decimal(10)
        panel.append(
            {"week": week, "store_id": "S1", "product_id": "P1", "units": units, "revenue": units * 2}
        )
        week += timedelta(days=7)
    setup(ctx, [term(stores=("S1",))], [], panel=panel)
    run(PromotionKpisInput(), settings, ctx)
    weekly = by_key(ctx, "promo_weekly_sales", "week")
    assert date(2026, 6, 1) not in {k[0] for k in weekly}  # 9 weeks before: outside the 8-week baseline
    assert weekly[(date(2026, 6, 8),)]["phase"] == "baseline"
    assert (
        weekly[(date(2026, 7, 27),)]["phase"] == "promo"
        and weekly[(date(2026, 7, 27),)]["days_in_promo"] == 2
    )
    assert weekly[(date(2026, 8, 31),)]["days_in_promo"] == 1
    assert weekly[(date(2026, 9, 7),)]["phase"] == "post"
    summary = ctx.store.get("kpi", "promo_sales_summary")[0]
    # 8-week window: weeks 8 Jun to 20 Jul lie wholly before the start (7 weeks); 27 Jul overlaps it (promo)
    assert summary["baseline_weeks_n"] == 7 and summary["note"].startswith("supporting evidence only")
    assert summary["lift"] is not None and summary["lift"] > 1


def test_no_baseline_means_no_lift_and_no_sales_is_reported(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    panel = [
        {"week": date(2026, 8, 3), "store_id": "S1", "product_id": "P1", "units": Decimal(5), "revenue": None}
    ]
    setup(ctx, [term("A1", ("S1",)), term("A2", ("S7",))], [], panel=panel)
    result = run(PromotionKpisInput(), settings, ctx)
    summaries = {s["agreement_id"]: s for s in ctx.store.get("kpi", "promo_sales_summary")}
    assert summaries["A1"]["lift"] is None and summaries["A1"]["promo_weeks_n"] == 1
    assert [i.record_id for i in result.output.issues if i.check == "no_sales_observed"] == ["A2"]


def test_unusable_inputs_are_reported_not_guessed(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    ctx = make_ctx(tmp_path)
    broken = term("A9")
    del broken["start_date"]
    terms = [
        term("A1", ("S1",), mechanic="shelf_placement"),
        term("A2", ("S2",), mechanic="sampling"),
        broken,
    ]
    setup(ctx, terms, [visit("V1", "S1"), visit("V2", "S2")])
    result = run(PromotionKpisInput(), settings, ctx)
    checks = {i.check: i.record_id for i in result.output.issues}
    assert (
        checks["missing_term"] == "A1"
        and checks["unknown_mechanic"] == "A2"
        and checks["invalid_terms"] == "A9"
    )
    assert result.output.skipped_terms == 1
    rows = by_key(ctx, "promo_store_compliance", "agreement_id")
    assert rows[("A1",)]["store_complies"] is None and rows[("A2",)]["store_complies"] is None
    empty = run(PromotionKpisInput(), settings, make_ctx(tmp_path / "none"))
    assert not empty.output.complete


def test_extra_lineage_columns_from_resolve_amendments_are_accepted(
    tmp_path: Path, make_ctx: CtxFactory, settings: PromotionKpisSettings
) -> None:
    """Spec 03 task 3.3: the effective_terms table, with its lineage columns, is read unchanged."""
    ctx = make_ctx(tmp_path)
    row = term("A1", ("S1",))
    row.update({"cluster": None, "base_cluster": None, "base_store_ids": ["S1"], "amendments": [],
                "evidence": {}, "incomplete": [], "base_start_date": row["start_date"],
                "base_end_date": row["end_date"]})  # fmt: skip
    setup(ctx, [row], [visit("V1", "S1")])
    result = run(PromotionKpisInput(), settings, ctx)
    assert result.output.skipped_terms == 0
    assert not [i for i in result.output.issues if i.check == "invalid_terms"]
    assert ctx.store.get("kpi", "promo_compliance")


def test_months_between_spans_years() -> None:
    assert months_between(date(2026, 11, 1), date(2027, 2, 28)) == [
        "2026-11",
        "2026-12",
        "2027-01",
        "2027-02",
    ]


def test_block_contains_no_threshold_or_half_coverage_comparison() -> None:
    """Conformance F6: the data layer computes inputs only (no invented or early business rules)."""
    source = (Path(__file__).parent / "block.py").read_text(encoding="utf-8")
    code = "\n".join(line.split("#", 1)[0] for line in source.splitlines())
    assert not re.search(r"threshold\w*\s*[<>]|[<>]=?\s*\w*threshold", code)
    assert not re.search(r"coverage\w*\s*[<>]|[<>]=?\s*\w*coverage", code)
    assert "finding" not in code.replace("never sets a finding", "").replace("never decide a finding", "")
