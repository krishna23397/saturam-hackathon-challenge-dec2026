"""store_observations behaviour: true/false/empty stay apart; the sales panel is keyed and split by month."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.store_observations.block import StoreObservationsInput, StoreObservationsSettings, month_days, run
from conftest import CtxFactory, layer_settings


@pytest.fixture()
def settings() -> StoreObservationsSettings:
    return StoreObservationsSettings.model_validate(layer_settings("store_observations"))


def visit(vid: str, store: str = "S1", month: str = "2026-08", day: int = 5, **kw: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "_evidence_id": vid,
        "store_id": store,
        "month": month,
        "date": date(int(month[:4]), int(month[5:]), day),
        "display_present": True,
        "display_effective": True,
        "promo_price_seen": None,
        "price_effective": None,
        "out_of_stock": False,
        "shelf_share_pct": Decimal("30"),
        "notes_contradict_display": False,
        "notes_contradict_price": False,
        "note_needs_review": False,
    }
    row.update(kw)
    return row


def sale(week: date, store: str = "S1", product: str = "P1", units: str = "10", **kw: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "week": week,
        "week_is_monday": week.weekday() == 0,
        "store_id": store,
        "product_id": product,
        "units": Decimal(units),
        "price": Decimal("20"),
        "_evidence_source": "sales_weekly",
        "_evidence_id": f"{week.isoformat()}|{store}|{product}",
    }
    row.update(kw)
    return row


def test_store_month_counts_keep_true_false_and_empty_apart(
    tmp_path: Path, make_ctx: CtxFactory, settings: StoreObservationsSettings
) -> None:
    ctx = make_ctx(tmp_path)
    visits = [
        visit("V2", day=20, display_effective=False, notes_contradict_display=True),
        visit("V1", day=3),
        visit(
            "V3",
            day=25,
            display_present=None,
            display_effective=None,
            shelf_share_pct=None,
            out_of_stock=True,
        ),
        visit("V4", store="S2", month="2026-09"),
    ]
    ctx.store.put("clean", "visits_interpreted", visits)
    ctx.store.put("clean", "sales_weekly", [])
    result = run(StoreObservationsInput(), settings, ctx)
    rows = {(r["store_id"], r["month"]): r for r in ctx.store.get("kpi", "store_month_observations")}
    s1 = rows[("S1", "2026-08")]
    assert s1["visits"] == 3 and s1["visit_ids"] == ["V1", "V2", "V3"]  # ordered by date, verbatim ids
    assert (s1["display_raw_true"], s1["display_raw_false"], s1["display_raw_empty"]) == (2, 0, 1)
    assert (s1["display_effective_true"], s1["display_effective_false"], s1["display_effective_empty"]) == (
        1,
        1,
        1,
    )
    assert s1["price_raw_empty"] == 3 and s1["price_raw_false"] == 0  # empty is never counted as false
    assert s1["out_of_stock_true"] == 1
    assert s1["shelf_share_pct_values"] == [Decimal("30"), Decimal("30")] and s1["shelf_share_pct_empty"] == 1
    assert s1["notes_contradict_display_count"] == 1
    assert rows[("S2", "2026-09")]["visits"] == 1
    assert result.output.store_months == 2 and result.output.complete


def test_no_threshold_or_decision_fields(
    tmp_path: Path, make_ctx: CtxFactory, settings: StoreObservationsSettings
) -> None:
    ctx = make_ctx(tmp_path)
    ctx.store.put("clean", "visits_interpreted", [visit("V1")])
    ctx.store.put("clean", "sales_weekly", [])
    run(StoreObservationsInput(), settings, ctx)
    row = ctx.store.get("kpi", "store_month_observations")[0]
    assert not any(word in key for key in row for word in ("complies", "threshold", "finding", "route"))


def test_weekly_panel_revenue_month_split_and_exclusions(
    tmp_path: Path, make_ctx: CtxFactory, settings: StoreObservationsSettings
) -> None:
    ctx = make_ctx(tmp_path)
    sales = [
        sale(date(2026, 8, 31)),  # Monday straddling August and September
        sale(date(2026, 8, 3), units="2.5"),
        sale(date(2026, 8, 5)),  # Wednesday: excluded from the panel
        sale(date(2026, 8, 10), price=None),
    ]
    ctx.store.put("clean", "visits_interpreted", [])
    ctx.store.put("clean", "sales_weekly", sales)
    result = run(StoreObservationsInput(), settings, ctx)
    panel = ctx.store.get("kpi", "weekly_sales_panel")
    assert [r["week"] for r in panel] == [date(2026, 8, 3), date(2026, 8, 10), date(2026, 8, 31)]
    assert panel[0]["revenue"] == Decimal("50.0") and panel[1]["revenue"] is None
    assert panel[2]["month_days"] == {"2026-08": 1, "2026-09": 6}
    assert panel[2]["_evidence_id"] == "2026-08-31|S1|P1"
    assert result.output.sales_excluded == 1
    assert [i.check for i in result.output.issues] == ["sales_excluded"]


def test_month_days_inside_one_month() -> None:
    assert month_days(date(2026, 8, 3)) == {"2026-08": 7}


def test_missing_inputs_are_reported(
    tmp_path: Path, make_ctx: CtxFactory, settings: StoreObservationsSettings
) -> None:
    result = run(StoreObservationsInput(), settings, make_ctx(tmp_path))
    assert not result.output.complete
    assert sorted(i.source for i in result.output.issues) == ["sales_weekly", "visits_interpreted"]


def test_visit_without_month_is_excluded_and_counted(
    tmp_path: Path, make_ctx: CtxFactory, settings: StoreObservationsSettings
) -> None:
    ctx = make_ctx(tmp_path)
    no_month = visit("V2")
    no_month["month"] = None  # for example a visit whose date failed to parse upstream
    ctx.store.put("clean", "visits_interpreted", [visit("V1"), no_month])
    ctx.store.put("clean", "sales_weekly", [])
    result = run(StoreObservationsInput(), settings, ctx)
    assert (result.output.visits_used, result.output.visits_excluded) == (1, 1)
