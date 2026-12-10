"""store_observations: agreement-independent KPI tables (clean layer -> KPI layer).

1. Store-month observations: per (store, month) with at least one visit, how many visits there were and,
   for each configured checkbox, how many were true, false or empty; configured numeric values (for
   example shelf share) and counts of configured flags (for example note contradictions).
2. Weekly sales panel: per (week, store, product), units, price, revenue and the days of the week that
   fall in each month.

Only counts and values. No threshold, coverage or compliance decision is made here (spec 02 principle 1).
Visit ids in the output are the verbatim evidence ids, so later citations always exist in the data.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from pydantic import Field

from contract.block import BlockInput, BlockModel, BlockOutput, BlockResult, BlockSettings, Context

from .quality import QualityIssue, issue

NAME = "store_observations"


class FlagSpec(BlockModel):
    name: str
    field: str


class StoreObservationsSettings(BlockSettings):
    flags: list[FlagSpec]
    values: list[str] = Field(default_factory=list)
    count_true_fields: list[str] = Field(default_factory=list)
    store_field: str = "store_id"
    month_field: str = "month"
    date_field: str = "date"
    week_field: str = "week"
    week_ok_field: str = "week_is_monday"
    product_field: str = "product_id"
    units_field: str = "units"
    price_field: str = "price"


class StoreObservationsInput(BlockInput):
    visits_table: str = "visits_interpreted"
    sales_table: str = "sales_weekly"
    observations_table: str = "store_month_observations"
    panel_table: str = "weekly_sales_panel"
    issues_table: str = "issues_store_observations"


class StoreObservationsOutput(BlockOutput):
    store_months: int
    visits_used: int
    visits_excluded: int
    panel_rows: int
    sales_excluded: int
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


def month_days(week: date) -> dict[str, int]:
    """How many of the 7 days starting at `week` fall in each month (a week can straddle two)."""
    days: dict[str, int] = {}
    for offset in range(7):
        key = (week + timedelta(days=offset)).strftime("%Y-%m")
        days[key] = days.get(key, 0) + 1
    return days


def _observations(
    visits: list[dict[str, Any]], settings: StoreObservationsSettings
) -> tuple[list[dict[str, Any]], int, int]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    excluded = 0
    for visit in visits:
        store, month = visit.get(settings.store_field), visit.get(settings.month_field)
        if not store or not month:
            excluded += 1
            continue
        groups.setdefault((str(store), str(month)), []).append(visit)
    rows: list[dict[str, Any]] = []
    for (store, month), items in sorted(groups.items()):
        items.sort(key=lambda v: (str(v.get(settings.date_field) or ""), str(v.get("_evidence_id", ""))))
        row: dict[str, Any] = {
            "store_id": store,
            "month": month,
            "visits": len(items),
            "visit_ids": [str(v.get("_evidence_id", "")) for v in items],
        }
        for flag in settings.flags:
            values = [v.get(flag.field) for v in items]
            row[f"{flag.name}_true"] = sum(1 for x in values if x is True)
            row[f"{flag.name}_false"] = sum(1 for x in values if x is False)
            row[f"{flag.name}_empty"] = sum(1 for x in values if x is None)
        for field in settings.values:
            present = [v.get(field) for v in items if v.get(field) is not None]
            row[f"{field}_values"] = present
            row[f"{field}_empty"] = len(items) - len(present)
        for field in settings.count_true_fields:
            row[f"{field}_count"] = sum(1 for v in items if v.get(field) is True)
        rows.append(row)
    return rows, len(visits) - excluded, excluded


def _panel(
    sales: list[dict[str, Any]], settings: StoreObservationsSettings
) -> tuple[list[dict[str, Any]], int]:
    rows: list[dict[str, Any]] = []
    excluded = 0
    for sale in sales:
        week = sale.get(settings.week_field)
        store, product = sale.get(settings.store_field), sale.get(settings.product_field)
        if (
            not isinstance(week, date)
            or sale.get(settings.week_ok_field) is not True
            or not store
            or not product
        ):
            excluded += 1  # the row-level defect was already reported by standardize_tables
            continue
        units, price = sale.get(settings.units_field), sale.get(settings.price_field)
        revenue = units * price if isinstance(units, Decimal) and isinstance(price, Decimal) else None
        rows.append(
            {
                "week": week,
                "store_id": str(store),
                "product_id": str(product),
                "units": units,
                "price": price,
                "revenue": revenue,
                "month_days": month_days(week),
                "_evidence_source": sale.get("_evidence_source"),
                "_evidence_id": sale.get("_evidence_id"),
            }
        )
    rows.sort(key=lambda r: (r["week"], r["store_id"], r["product_id"]))
    return rows, excluded


def run(
    inp: StoreObservationsInput, settings: StoreObservationsSettings, ctx: Context
) -> BlockResult[StoreObservationsOutput]:
    """Build the store-month observation table and the weekly sales panel."""
    record = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    complete = True

    observations: list[dict[str, Any]] = []
    used = excluded_visits = 0
    if ctx.store.has("clean", inp.visits_table):
        record.read(f"clean.{inp.visits_table}")
        observations, used, excluded_visits = _observations(
            ctx.store.get("clean", inp.visits_table), settings
        )
    else:
        complete = False
        issues.append(
            issue("error", "missing_source", inp.visits_table, f"clean.{inp.visits_table} not built")
        )
    if excluded_visits:
        message = f"{excluded_visits} visit(s) without a store or month were left out of the observations"
        issues.append(
            issue("info", "visits_excluded", inp.visits_table, message, raw_value=str(excluded_visits))
        )

    panel: list[dict[str, Any]] = []
    excluded_sales = 0
    if ctx.store.has("clean", inp.sales_table):
        record.read(f"clean.{inp.sales_table}")
        panel, excluded_sales = _panel(ctx.store.get("clean", inp.sales_table), settings)
    else:
        complete = False
        issues.append(issue("error", "missing_source", inp.sales_table, f"clean.{inp.sales_table} not built"))
    if excluded_sales:
        message = (
            f"{excluded_sales} sales row(s) with a bad week, store or product were left out of the panel"
        )
        issues.append(
            issue("info", "sales_excluded", inp.sales_table, message, raw_value=str(excluded_sales))
        )

    ctx.store.put("kpi", inp.observations_table, observations)
    ctx.store.put("kpi", inp.panel_table, panel)
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    for table in (inp.observations_table, inp.panel_table, inp.issues_table):
        record.wrote(f"kpi.{table}", "store", performed=True)
    record.decide(
        "observations", "complete" if complete else "incomplete", f"store_months={len(observations)}"
    )
    output = StoreObservationsOutput(
        store_months=len(observations),
        visits_used=used,
        visits_excluded=excluded_visits,
        panel_rows=len(panel),
        sales_excluded=excluded_sales,
        complete=complete,
        issues=issues,
    )
    return BlockResult(output, record)
