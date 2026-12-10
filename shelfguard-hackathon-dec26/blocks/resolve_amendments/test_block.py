"""resolve_amendments behaviour: highest number wins per term, numeric order, clusters, provenance, issues."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

from blocks.resolve_amendments.block import ResolveAmendmentsInput, ResolveAmendmentsSettings, run
from conftest import CtxFactory
from contract.block import Context

STORES = [
    {"store_id": "S1", "retailer_id": "R1", "cluster": "R1-BLR-East"},
    {"store_id": "S2", "retailer_id": "R1", "cluster": "R1-BLR-East"},
    {"store_id": "S3", "retailer_id": "R1", "cluster": "R1-BLR-West"},
    {"store_id": "S4", "retailer_id": "R1", "cluster": "R1-BLR-West"},
    {"store_id": "S9", "retailer_id": "R2", "cluster": "R2-CHE-North"},
]


def t(value: Any, quote: str = "q") -> dict[str, Any]:
    return {"value": value, "quote": quote, "start": 0, "end": len(quote)}


def base(aid: str = "A1", **over: Any) -> dict[str, Any]:
    terms = {
        "retailer_id": t("R1"),
        "cluster": t("R1-BLR-East", "cluster R1-BLR-East"),
        "product_ids": t(["P1"]),
        "mechanic": t("display"),
        "start_date": t("2026-07-01", "from 1 July 2026"),
        "end_date": t("2026-09-30", "to 30 September 2026"),
        "monthly_fee": t("100000", "INR 1,00,000"),
        "threshold_pct": t("80", "80%"),
        "promo_code": t("NV-R1-26-0001"),
    }
    terms.update(over)
    terms = {k: v for k, v in terms.items() if v is not None}
    return {"doc_id": aid, "kind": "base", "base_id": aid, "amend_no": None, "terms": terms, "missing": []}


def amend(aid: str, n: int, **terms: Any) -> dict[str, Any]:
    return {"doc_id": f"{aid}_amend_{n}", "kind": "amendment", "base_id": aid, "amend_no": n, "terms": terms}


def resolve(make_ctx: CtxFactory, tmp_path: Path, rows: list[dict[str, Any]]) -> tuple[dict[str, Any], Any]:
    ctx: Context = make_ctx(tmp_path / "d")
    ctx.store.put("clean", "stores", STORES)
    ctx.store.put("clean", "agreement_terms", rows)
    result = run(ResolveAmendmentsInput(), ResolveAmendmentsSettings(), ctx)
    return {r["agreement_id"]: r for r in ctx.store.get("clean", "effective_terms")}, result


def test_base_terms_with_cluster_expanded(make_ctx: CtxFactory, tmp_path: Path) -> None:
    eff, result = resolve(make_ctx, tmp_path, [base()])
    a = eff["A1"]
    assert a["store_ids"] == ["S1", "S2"] and a["cluster"] == "R1-BLR-East"
    assert (a["start_date"], a["end_date"]) == (dt.date(2026, 7, 1), dt.date(2026, 9, 30))
    assert a["monthly_fee"] == Decimal(100000) and a["threshold_pct"] == Decimal(80)
    assert a["provenance"]["monthly_fee"] == "A1" and a["amendments"] == []
    assert result.output.agreements == 1 and not result.output.issues


def test_highest_numbered_amendment_wins_per_term(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows = [
        base(),
        amend("A1", 1, monthly_fee=t("120000", "fee 1,20,000"), threshold_pct=t("70", "70%")),
        amend("A1", 2, monthly_fee=t("90000", "fee 90,000")),
    ]
    eff, _ = resolve(make_ctx, tmp_path, rows)
    a = eff["A1"]
    assert a["monthly_fee"] == Decimal(90000) and a["provenance"]["monthly_fee"] == "A1_amend_2"
    assert a["threshold_pct"] == Decimal(70) and a["provenance"]["threshold_pct"] == "A1_amend_1"
    assert a["evidence"]["monthly_fee"] == {"doc_id": "A1_amend_2", "quote": "fee 90,000"}
    assert a["provenance"]["start_date"] == "A1"


def test_amendments_apply_in_numeric_not_text_order(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows = [base()] + [
        amend("A1", n, monthly_fee=t(str(100000 + n * 1000))) for n in (10, 2, 9, 1, 3, 4, 5, 6, 7, 8)
    ]
    eff, _ = resolve(make_ctx, tmp_path, rows)
    assert eff["A1"]["amendments"] == list(range(1, 11))
    assert (
        eff["A1"]["monthly_fee"] == Decimal(110000)
        and eff["A1"]["provenance"]["monthly_fee"] == "A1_amend_10"
    )


def test_dates_and_stores_change_for_every_period(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows = [
        base(),
        amend(
            "A1", 1, start_date=t("2026-08-01"), end_date=t("2026-10-31"), store_ids=t(["S1", "S3"], "S1, S3")
        ),
    ]
    eff, _ = resolve(make_ctx, tmp_path, rows)
    a = eff["A1"]
    assert (a["start_date"], a["end_date"]) == (dt.date(2026, 8, 1), dt.date(2026, 10, 31))
    assert a["base_start_date"] == dt.date(2026, 7, 1)  # kept so spec 04 can explain an outside-dates claim
    assert a["store_ids"] == ["S1", "S3"] and a["cluster"] is None and a["base_store_ids"] == ["S1", "S2"]
    assert a["provenance"]["store_ids"] == "A1_amend_1" and a["provenance"]["start_date"] == "A1_amend_1"


def test_cluster_replaced_by_another_cluster(make_ctx: CtxFactory, tmp_path: Path) -> None:
    eff, _ = resolve(
        make_ctx, tmp_path, [base(), amend("A1", 1, cluster=t("R1-BLR-West", "cluster R1-BLR-West"))]
    )
    assert (
        eff["A1"]["store_ids"] == ["S3", "S4"]
        and eff["A1"]["evidence"]["store_ids"]["doc_id"] == "A1_amend_1"
    )


def test_defects_are_reported_not_fixed(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows = [
        base(),
        base("A2", cluster=None, store_ids=t(["S2", "S9"])),  # S9 is R2's; S2 overlaps A1 in Jul-Sep
        amend("A1", 1, end_date=t("2026-10-15")),
        amend("A3", 1, monthly_fee=t("5")),
        amend("A1", 3, monthly_fee=t("110000")),
    ]
    eff, result = resolve(make_ctx, tmp_path, rows)
    checks = {i.check for i in result.output.issues}
    assert {"foreign_stores", "overlapping_agreements", "orphan_amendment", "partial_month_dates"} <= checks
    assert "amendment_gap" in checks and "half_dates" in checks
    assert eff["A2"]["store_ids"] == ["S2", "S9"]  # reported, never silently corrected
    assert result.output.overlaps == 3


def test_incomplete_agreements_are_still_written(make_ctx: CtxFactory, tmp_path: Path) -> None:
    row = base(threshold_pct=None)
    row["missing"] = ["threshold_pct"]
    eff, result = resolve(make_ctx, tmp_path, [row])
    assert eff["A1"]["threshold_pct"] is None and eff["A1"]["incomplete"] == ["threshold_pct"]
    assert result.output.incomplete_agreements == 1


def test_missing_terms_table_is_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path / "e")
    result = run(ResolveAmendmentsInput(), ResolveAmendmentsSettings(), ctx)
    assert result.output.complete is False and ctx.store.get("clean", "effective_terms") == []
