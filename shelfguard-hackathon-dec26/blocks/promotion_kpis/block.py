"""promotion_kpis: agreement-level KPI inputs (clean + KPI layers -> KPI layer).

For each agreement and each relevant month (inside its effective dates, plus any month a deduction of the
same retailer covers), using only visits in that month to that agreement's stores (Statement 3, p2):

- coverage: visited stores / contracted stores, as an exact fraction
- per visited store: visits, visits showing the agreed mechanic, out-of-stock visits, and whether the
  store complies (more than half show the mechanic AND no more than half are out of stock)
- compliance rate: complying stores / visited stores, as an exact fraction

and weekly sales of the agreement's products at its stores (baseline, promotion and post weeks), with a
lift figure marked as supporting evidence only.

This block never compares a rate with the agreement threshold, never tests coverage against one half,
and never sets a finding: those are business rules applied later. The threshold is only carried along.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, ValidationError

from contract.block import BlockInput, BlockModel, BlockOutput, BlockResult, BlockSettings, Context

from .quality import QualityIssue, issue

NAME = "promotion_kpis"
SUPPORTING_NOTE = "supporting evidence only; sales never decide a finding"


class MechanicRule(BlockModel):
    """How a visit shows the agreed mechanic: a true flag, or a value at or above an agreement term."""

    kind: Literal["flag", "at_least_term"]
    field: str
    term: str | None = None


class PromotionKpisSettings(BlockSettings):
    mechanics: dict[str, MechanicRule]
    stock_field: str = "out_of_stock"
    baseline_weeks: int = Field(default=8, ge=0)
    post_weeks: int = Field(default=4, ge=0)


class EffectiveTerms(BlockModel):
    """Interface table produced by spec 03 (resolve_amendments): effective terms after amendments."""

    agreement_id: str
    retailer_id: str
    store_ids: list[str]
    product_ids: list[str]
    mechanic: str
    start_date: date
    end_date: date
    monthly_fee: Decimal
    threshold_pct: Decimal
    agreed_share_pct: Decimal | None = None
    promo_code: str | None = None
    provenance: dict[str, str] = Field(default_factory=dict)


class PromotionKpisInput(BlockInput):
    terms_table: str = "effective_terms"
    terms_layer: Literal["clean", "kpi"] = "clean"
    visits_table: str = "visits_interpreted"
    deductions_table: str = "deductions"
    panel_table: str = "weekly_sales_panel"
    coverage_table: str = "promo_coverage"
    store_table: str = "promo_store_compliance"
    compliance_table: str = "promo_compliance"
    weekly_table: str = "promo_weekly_sales"
    summary_table: str = "promo_sales_summary"
    issues_table: str = "issues_promotion_kpis"


class PromotionKpisOutput(BlockOutput):
    agreements: int
    agreement_months: int
    overlaps: int
    agreements_without_sales: int
    skipped_terms: int
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


def month_key(day: date) -> str:
    return day.strftime("%Y-%m")


def months_between(start: date, end: date) -> list[str]:
    months: list[str] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def _load_terms(
    inp: PromotionKpisInput, ctx: Context, issues: list[QualityIssue]
) -> tuple[list[EffectiveTerms], int, bool]:
    if not ctx.store.has(inp.terms_layer, inp.terms_table):
        message = f"{inp.terms_layer}.{inp.terms_table} not built (effective agreement terms are needed)"
        issues.append(issue("error", "missing_source", inp.terms_table, message))
        return [], 0, False
    terms: list[EffectiveTerms] = []
    skipped = 0
    for row in ctx.store.get(inp.terms_layer, inp.terms_table):
        try:
            # Read only the interface columns: the producer (resolve_amendments) adds lineage columns
            # (base terms, amendments, evidence) that this block does not use. Missing or invalid
            # interface values are still rejected below.
            fields = {k: row[k] for k in EffectiveTerms.model_fields if k in row}
            terms.append(EffectiveTerms.model_validate(fields))
        except ValidationError as exc:
            skipped += 1
            rid = str(row.get("agreement_id", ""))
            message = f"effective terms row is not usable ({exc.error_count()} problem(s)); agreement skipped"
            issues.append(issue("error", "invalid_terms", inp.terms_table, message, record_id=rid))
    return sorted(terms, key=lambda t: t.agreement_id), skipped, True


def _shows_mechanic(visit: dict[str, Any], rule: MechanicRule, term_value: Decimal | None) -> bool:
    value = visit.get(rule.field)
    if rule.kind == "flag":
        return value is True  # an empty value does not show the mechanic
    if value is None or term_value is None:
        return False
    return Decimal(value) >= term_value


def _overlaps(terms: list[EffectiveTerms], issues: list[QualityIssue], source: str) -> int:
    owners: dict[tuple[str, str], list[str]] = {}
    for term in terms:
        for month in months_between(term.start_date, term.end_date):
            for store in set(term.store_ids):
                owners.setdefault((store, month), []).append(term.agreement_id)
    count = 0
    for (store, month), agreements in sorted(owners.items()):
        if len(agreements) > 1:
            count += 1
            message = f"store {store} is covered by several agreements in {month}: {sorted(agreements)}"
            issues.append(
                issue(
                    "error",
                    "overlapping_agreements",
                    source,
                    message,
                    record_id=f"{store}|{month}",
                    raw_value="|".join(sorted(agreements)),
                )
            )
    return count


def _compliance_rows(
    term: EffectiveTerms,
    month: str,
    visits_by: dict[tuple[str, str], list[dict[str, Any]]],
    settings: PromotionKpisSettings,
    rule: MechanicRule | None,
    term_value: Decimal | None,
    in_dates: bool,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    usable = rule is not None and (rule.kind == "flag" or term_value is not None)
    contracted = sorted(set(term.store_ids))
    visited = [s for s in contracted if visits_by.get((s, month))]
    coverage = {
        "agreement_id": term.agreement_id,
        "month": month,
        "in_effective_dates": in_dates,
        "contracted_n": len(contracted),
        "visited_n": len(visited),
        "visited_store_ids": visited,
        "coverage_num": len(visited),
        "coverage_den": len(contracted),
    }
    stores: list[dict[str, Any]] = []
    complying = 0
    for store in visited:
        items = visits_by[(store, month)]
        n = len(items)
        ids = [str(v.get("_evidence_id", "")) for v in items]
        successes = sum(1 for v in items if rule is not None and _shows_mechanic(v, rule, term_value))
        oos_true = sum(1 for v in items if v.get(settings.stock_field) is True)
        complies: bool | None = None
        if usable:
            complies = successes * 2 > n and oos_true * 2 <= n  # exactly half is not more than half
            complying += int(complies)
        stores.append(
            {
                "agreement_id": term.agreement_id,
                "month": month,
                "store_id": store,
                "visits": n,
                "successes": successes,
                "mechanic_empty": sum(1 for v in items if rule is not None and v.get(rule.field) is None),
                "oos_true": oos_true,
                "oos_empty": sum(1 for v in items if v.get(settings.stock_field) is None),
                "store_complies": complies,
                "visit_ids": ids,
                "noncomplying_visit_ids": ids if complies is False else [],
            }
        )
    compliance = {
        "agreement_id": term.agreement_id,
        "month": month,
        "in_effective_dates": in_dates,
        "mechanic": term.mechanic,
        "agreed_share_pct": term.agreed_share_pct,
        "threshold_pct": term.threshold_pct,  # carried for the finding step; never compared here
        "visited_n": len(visited),
        "complying_n": complying if usable else None,
        "rate_num": complying if usable and visited else None,
        "rate_den": len(visited) if usable and visited else None,
    }
    return coverage, stores, compliance


def _phase(week: date, start: date, end: date, settings: PromotionKpisSettings) -> tuple[str | None, int]:
    week_end = week + timedelta(days=6)
    overlap = (min(week_end, end) - max(week, start)).days + 1
    days_in_promo = max(0, overlap)
    if days_in_promo > 0:
        return "promo", days_in_promo
    if week_end < start and (start - week).days <= 7 * settings.baseline_weeks:
        return "baseline", 0
    if week > end and (week - end).days <= 7 * settings.post_weeks:
        return "post", 0
    return None, 0


def _sales_rows(
    term: EffectiveTerms,
    panel_by: dict[tuple[str, str], list[dict[str, Any]]],
    settings: PromotionKpisSettings,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cells: dict[tuple[date, str], dict[str, Any]] = {}
    for store in sorted(set(term.store_ids)):
        for product in sorted(set(term.product_ids)):
            for row in panel_by.get((store, product), []):
                week = row["week"]
                phase, days = _phase(week, term.start_date, term.end_date, settings)
                if phase is None:
                    continue
                new_cell: dict[str, Any] = {
                    "agreement_id": term.agreement_id,
                    "week": week,
                    "product_id": product,
                    "phase": phase,
                    "days_in_promo": days,
                    "units": Decimal(0),
                    "revenue": None,
                    "stores": set(),
                }
                cell = cells.setdefault((week, product), new_cell)
                if row.get("units") is not None:
                    cell["units"] += Decimal(row["units"])
                    cell["stores"].add(store)
                if row.get("revenue") is not None:
                    cell["revenue"] = (cell["revenue"] or Decimal(0)) + Decimal(row["revenue"])
    weekly: list[dict[str, Any]] = []
    for key in sorted(cells):
        cell = dict(cells[key])
        stores_with_sales = sorted(cell.pop("stores"))
        weekly.append({**cell, "stores_with_sales": len(stores_with_sales)})
    totals: dict[str, dict[date, Decimal]] = {"baseline": {}, "promo": {}}
    for row in weekly:
        if row["phase"] in totals:
            totals[row["phase"]][row["week"]] = (
                totals[row["phase"]].get(row["week"], Decimal(0)) + row["units"]
            )
    baseline = list(totals["baseline"].values())
    promo = list(totals["promo"].values())
    baseline_avg = sum(baseline, Decimal(0)) / len(baseline) if baseline else None
    promo_avg = sum(promo, Decimal(0)) / len(promo) if promo else None
    lift = None
    if baseline_avg and promo_avg is not None:
        lift = (promo_avg / baseline_avg).quantize(Decimal("0.0001"))
    summary = {
        "agreement_id": term.agreement_id,
        "baseline_weeks_n": len(baseline),
        "promo_weeks_n": len(promo),
        "baseline_avg_units": baseline_avg,
        "promo_avg_units": promo_avg,
        "lift": lift,
        "note": SUPPORTING_NOTE,
    }
    return weekly, summary


def run(
    inp: PromotionKpisInput, settings: PromotionKpisSettings, ctx: Context
) -> BlockResult[PromotionKpisOutput]:
    """Build coverage, store compliance inputs, compliance rates and weekly promotion sales."""
    record = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    terms, skipped, have_terms = _load_terms(inp, ctx, issues)
    record.read(f"{inp.terms_layer}.{inp.terms_table}")
    complete = have_terms

    visits_by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    if ctx.store.has("clean", inp.visits_table):
        record.read(f"clean.{inp.visits_table}")
        for visit in ctx.store.get("clean", inp.visits_table):
            if visit.get("store_id") and visit.get("month"):
                visits_by.setdefault((str(visit["store_id"]), str(visit["month"])), []).append(visit)
        for items in visits_by.values():
            items.sort(key=lambda v: (str(v.get("date") or ""), str(v.get("_evidence_id", ""))))
    else:
        complete = False
        issues.append(
            issue("error", "missing_source", inp.visits_table, f"clean.{inp.visits_table} not built")
        )

    deduction_months: dict[str, set[str]] = {}
    if ctx.store.has("clean", inp.deductions_table):
        record.read(f"clean.{inp.deductions_table}")
        for row in ctx.store.get("clean", inp.deductions_table):
            if row.get("retailer_id") and row.get("month"):
                deduction_months.setdefault(str(row["retailer_id"]), set()).add(str(row["month"]))

    panel_by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    if ctx.store.has("kpi", inp.panel_table):
        record.read(f"kpi.{inp.panel_table}")
        for row in ctx.store.get("kpi", inp.panel_table):
            if isinstance(row.get("week"), date):
                panel_by.setdefault((str(row["store_id"]), str(row["product_id"])), []).append(row)
    else:
        issues.append(issue("warning", "missing_source", inp.panel_table, f"kpi.{inp.panel_table} not built"))

    overlaps = _overlaps(terms, issues, inp.terms_table)
    coverage_rows: list[dict[str, Any]] = []
    store_rows: list[dict[str, Any]] = []
    compliance_rows: list[dict[str, Any]] = []
    weekly_rows: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    without_sales = 0
    for term in terms:
        rule = settings.mechanics.get(term.mechanic)
        term_value: Decimal | None = None
        if rule is None:
            message = f"mechanic {term.mechanic!r} has no rule in settings; compliance not computed"
            issues.append(
                issue("error", "unknown_mechanic", inp.terms_table, message, record_id=term.agreement_id)
            )
        elif rule.kind == "at_least_term":
            raw_value = getattr(term, rule.term or "", None)
            term_value = Decimal(raw_value) if raw_value is not None else None
            if term_value is None:
                message = (
                    f"term {rule.term} is missing for a {term.mechanic} agreement; compliance not computed"
                )
                issues.append(
                    issue("error", "missing_term", inp.terms_table, message, record_id=term.agreement_id)
                )
        in_dates = set(months_between(term.start_date, term.end_date))
        months = sorted(in_dates | deduction_months.get(term.retailer_id, set()))
        for month in months:
            coverage, stores, compliance = _compliance_rows(
                term, month, visits_by, settings, rule, term_value, month in in_dates
            )
            coverage_rows.append(coverage)
            store_rows += stores
            compliance_rows.append(compliance)
        weekly, summary = _sales_rows(term, panel_by, settings)
        weekly_rows += weekly
        summaries.append(summary)
        if not weekly:
            without_sales += 1
            message = "no sales observed for this agreement's products and stores in the analysis window"
            issues.append(
                issue("info", "no_sales_observed", inp.panel_table, message, record_id=term.agreement_id)
            )

    outputs = {
        inp.coverage_table: coverage_rows,
        inp.store_table: store_rows,
        inp.compliance_table: compliance_rows,
        inp.weekly_table: weekly_rows,
        inp.summary_table: summaries,
        inp.issues_table: [i.model_dump() for i in issues],
    }
    for table, rows in outputs.items():
        ctx.store.put("kpi", table, rows)
        record.wrote(f"kpi.{table}", "store", performed=True)
    record.decide("promotion_kpis", "complete" if complete else "incomplete", f"agreements={len(terms)}")
    output = PromotionKpisOutput(
        agreements=len(terms),
        agreement_months=len(coverage_rows),
        overlaps=overlaps,
        agreements_without_sales=without_sales,
        skipped_terms=skipped,
        complete=complete,
        issues=issues,
    )
    return BlockResult(output, record)
