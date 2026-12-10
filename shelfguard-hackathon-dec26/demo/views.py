"""View models for the enterprise demonstration UI (spec 08, EI-R1 to EI-R5).

Every number is computed here from the tables of one pipeline run (`Tables`) or from measured
`research/*.json` files. Nothing is typed in. Binding results (finding, reason, amount, route, evidence)
are passed through unchanged; analysis lives in separate `recommendations` with `binding: False`.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_DOWN, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

Row = dict[str, Any]
CENT = Decimal("0.01")
NOT_BINDING = "Analytical recommendation (not a finding, not binding)"
ALLOCATION_RULE = (
    "Each deduction amount is split equally across its cited stores (remainder to the last store in id "
    "order), so store, region and cluster parts add up exactly to the total. Case counts are not summed."
)


@dataclass
class Tables:
    """The run outputs the views read. Built from a PipelineRun by `from_run` (or by tests directly)."""

    findings: list[Row] = field(default_factory=list)  # clean.findings_reviewed (or clean.findings)
    ledger: list[Row] = field(default_factory=list)  # kpi.dispute_ledger
    outcome_summary: list[Row] = field(default_factory=list)  # kpi.outcome_summary
    packs: list[Row] = field(default_factory=list)  # clean.evidence_packs
    audit: list[Row] = field(default_factory=list)  # kpi.filing_audit
    deductions: list[Row] = field(default_factory=list)  # clean.deductions
    retailers: list[Row] = field(default_factory=list)
    stores: list[Row] = field(default_factory=list)
    terms: list[Row] = field(default_factory=list)  # clean.effective_terms
    agreement_terms: list[Row] = field(default_factory=list)  # clean.agreement_terms (per document)
    coverage: list[Row] = field(default_factory=list)  # kpi.promo_coverage
    store_compliance: list[Row] = field(default_factory=list)  # kpi.promo_store_compliance
    compliance: list[Row] = field(default_factory=list)  # kpi.promo_compliance
    sales_summary: list[Row] = field(default_factory=list)  # kpi.promo_sales_summary
    weekly_totals: list[Row] = field(default_factory=list)  # aggregated kpi.weekly_sales_panel
    issues: list[Row] = field(default_factory=list)  # kpi.data_quality_issues
    quarantine: list[Row] = field(default_factory=list)  # clean.quarantine
    visits: list[Row] = field(default_factory=list)  # clean.visits_interpreted
    raw_counts: dict[str, int] = field(default_factory=dict)  # raw rows per table
    clean_counts: dict[str, int] = field(default_factory=dict)
    agent_trace: list[Row] = field(default_factory=list)  # kpi.agent_trace
    run_info: Row = field(default_factory=dict)  # runtime, timings, model calls, tokens, cost


def dec(value: Any) -> Decimal:
    """A money or numeric cell as Decimal; empty or unreadable is 0 (only used for sums of amounts)."""
    if value is None or value == "":
        return Decimal(0)
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return Decimal(0)


def money(value: Decimal) -> str:
    return str(value.quantize(CENT))


def ratio(n: int | Decimal, d: int | Decimal) -> dict[str, Any]:
    return {"n": str(n), "d": str(d), "rate": round(float(Decimal(n) / Decimal(d)), 4) if d else None}


def _by(rows: Iterable[Row], key: str) -> dict[str, Row]:
    return {str(r[key]): r for r in rows if r.get(key) is not None}


def _count(rows: Iterable[Row], key: Callable[[Row], str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = key(r)
        out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


# ------------------------------------------------------------------------------------- allocation
def allocate(amount: Decimal, keys: list[str]) -> dict[str, Decimal]:
    """Equal split of `amount` across `keys` (sorted); the remainder goes to the last key (EI-R3.2)."""
    keys = sorted(set(keys))
    if not keys:
        return {}
    share = (amount / len(keys)).quantize(CENT, rounding=ROUND_DOWN)
    parts = {k: share for k in keys}
    parts[keys[-1]] += amount - share * len(keys)
    return parts


def allocated_by(
    tables: Tables, dimension: str, amount_of: Callable[[Row], Decimal]
) -> tuple[list[Row], dict[str, Any]]:
    """Amounts by store, region or cluster with equal allocation, plus a reconciliation line."""
    stores = _by(tables.stores, "store_id")
    parts: dict[str, Decimal] = {}
    touching: dict[str, set[str]] = {}
    total = Decimal(0)
    for d in tables.deductions:
        amount = amount_of(d)
        total += amount
        cited = [str(s) for s in d.get("stores_cited") or [] if str(s) in stores]
        split = allocate(amount, cited) or {"(unattributed)": amount}
        for store_id, part in split.items():
            key = store_id if dimension == "store_id" else str(stores.get(store_id, {}).get(dimension) or "")
            key = key or "(unattributed)"
            parts[key] = parts.get(key, Decimal(0)) + part
            touching.setdefault(key, set()).add(str(d["deduction_id"]))
    rows = [
        {dimension: k, "allocated_inr": money(v), "deductions_touching": len(touching[k])}
        for k, v in sorted(parts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    reconciled = sum(parts.values(), Decimal(0)) == total
    return rows, {
        "total_inr": money(total),
        "sum_of_parts_inr": money(sum(parts.values(), Decimal(0))),
        "reconciles": reconciled,
        "rule": ALLOCATION_RULE,
    }


# --------------------------------------------------------------------------------- 1 executive
def executive(t: Tables) -> Row:
    findings = t.findings
    ledger = t.ledger
    open_cases = [f for f in findings if f.get("finding") in ("invalid", "partial")]
    auto = [f for f in findings if f.get("route") == "auto_filed"]
    analyst = [f for f in findings if f.get("route") == "analyst"]
    routes: dict[str, Row] = {}
    ledger_by = _by(ledger, "deduction_id")
    for f in findings:
        row = ledger_by.get(str(f["deduction_id"]), {})
        r = routes.setdefault(
            str(f.get("route")), {"deductions": 0, "claimed": Decimal(0), "disputable": Decimal(0)}
        )
        r["deductions"] += 1
        r["claimed"] += dec(row.get("amount_claimed_inr"))
        r["disputable"] += dec(f.get("disputable_amount"))
    return {
        "deductions": len(findings),
        "claimed_exposure_inr": money(sum((dec(r.get("amount_claimed_inr")) for r in ledger), Decimal(0))),
        "disputable_revenue_inr": money(
            sum((dec(f.get("disputable_amount")) for f in open_cases), Decimal(0))
        ),
        "buckets_inr": {
            str(b["bucket"]): str(b["amount_inr"]) for b in t.outcome_summary if b.get("bucket") != "note"
        },
        "findings": _count(findings, lambda f: str(f.get("finding"))),
        "routes": {
            k: {
                "deductions": v["deductions"],
                "claimed_inr": money(v["claimed"]),
                "disputable_inr": money(v["disputable"]),
            }
            for k, v in sorted(routes.items())
        },
        "automation_rate": ratio(len(auto), len(open_cases)),
        "automation_definition": "auto-filed deductions / invalid or partial findings",
        "analyst_workload": {"queue": len(analyst), "by_reason": _count(analyst, _reason_group)},
        "note": "Filed is not recovered: recovered stays 0 unless outcome events exist. No ROI is shown "
        "because there is no manual-handling baseline.",
    }


def _reason_group(f: Row) -> str:
    reason = str(f.get("route_reason") or f.get("finding") or "")
    return reason.split(":")[0].strip() or "(no reason given)"


# ---------------------------------------------------------------------------------- 2 analyst
def _case_row(f: Row, deds: Mapping[str, Row]) -> Row:
    d = deds.get(str(f["deduction_id"]), {})
    return {
        "deduction_id": f["deduction_id"],
        "retailer_id": d.get("retailer_id"),
        "month": d.get("month"),
        "amount_claimed_inr": money(dec(d.get("amount"))),
        "agreement_ids": list(f.get("agreement_ids") or []),
        "finding": f.get("finding"),
        "reason": f.get("reason"),
        "disputable_amount_inr": money(dec(f.get("disputable_amount"))),
        "route": f.get("route"),
        "route_reason": f.get("route_reason") or "",
    }


def analyst(t: Tables) -> Row:
    deds = _by(t.deductions, "deduction_id")
    rows = [_case_row(f, deds) for f in sorted(t.findings, key=lambda f: str(f["deduction_id"]))]
    return {
        "auto_filed": [r for r in rows if r["route"] == "auto_filed"],
        "exceptions": [r for r in rows if r["route"] == "analyst"],
        "valid": [r for r in rows if r["finding"] == "valid"],
        "note": "Binding results exactly as the pipeline produced them (dry run: nothing was sent).",
    }


def case_detail(t: Tables, deduction_id: str) -> Row | None:
    finding = _by(t.findings, "deduction_id").get(deduction_id)
    if finding is None:
        return None
    return {
        "case": _case_row(finding, _by(t.deductions, "deduction_id")),
        "evidence_pack": _by(t.packs, "deduction_id").get(deduction_id),
        "ledger": _by(t.ledger, "deduction_id").get(deduction_id),
        "audit": _by(t.audit, "deduction_id").get(deduction_id),
        "agent": finding.get("agent"),
    }


# ----------------------------------------------------------------------- shared compliance helpers
def _compliance_by_agreement(t: Tables) -> dict[str, Row]:
    """Sum of complying / visited store-months over in-date months (rate_num / rate_den)."""
    out: dict[str, Row] = {}
    for c in t.compliance:
        if not c.get("in_effective_dates") or c.get("rate_den") in (None, 0):
            continue
        a = out.setdefault(str(c["agreement_id"]), {"num": 0, "den": 0, "months": 0, "months_below": 0})
        a["num"] += int(c["rate_num"])
        a["den"] += int(c["rate_den"])
        a["months"] += 1
        threshold = dec(c.get("threshold_pct"))
        if Decimal(int(c["rate_num"])) * 100 < threshold * int(c["rate_den"]):
            a["months_below"] += 1  # analysis only; the finding is decided by decide_findings
    return out


# ------------------------------------------------------------------------------------- 3 KAM
def key_account(t: Tables) -> Row:
    deds = _by(t.deductions, "deduction_id")
    findings = _by(t.findings, "deduction_id")
    names = {str(r["retailer_id"]): r.get("name") for r in t.retailers}
    comp = _compliance_by_agreement(t)
    lifts = {str(s["agreement_id"]): s.get("lift") for s in t.sales_summary}

    retailers: dict[str, Row] = {}
    for did, d in deds.items():
        rid = str(d.get("retailer_id"))
        f = findings.get(did, {})
        r = retailers.setdefault(
            rid,
            {
                "retailer_id": rid,
                "name": names.get(rid),
                "deductions": 0,
                "claimed": Decimal(0),
                "disputable": Decimal(0),
                "auto_filed": 0,
                "analyst": 0,
                "valid": 0,
            },
        )
        r["deductions"] += 1
        r["claimed"] += dec(d.get("amount"))
        r["disputable"] += dec(f.get("disputable_amount"))
        r["auto_filed"] += f.get("route") == "auto_filed"
        r["analyst"] += f.get("route") == "analyst"
        r["valid"] += f.get("finding") == "valid"
    for term in t.terms:
        owner = retailers.get(str(term.get("retailer_id")))
        if owner is not None:
            c = comp.get(str(term["agreement_id"]))
            owner["c_num"] = owner.get("c_num", 0) + (c["num"] if c else 0)
            owner["c_den"] = owner.get("c_den", 0) + (c["den"] if c else 0)
            owner["agreements"] = owner.get("agreements", 0) + 1
    retailer_rows = [
        {
            "retailer_id": r["retailer_id"],
            "name": r["name"],
            "deductions": r["deductions"],
            "claimed_inr": money(r["claimed"]),
            "disputable_inr": money(r["disputable"]),
            "auto_filed": r["auto_filed"],
            "analyst": r["analyst"],
            "valid": r["valid"],
            "agreements": r.get("agreements", 0),
            "store_month_compliance": ratio(r.get("c_num", 0), r.get("c_den", 0)),
        }
        for r in sorted(retailers.values(), key=lambda r: -r["claimed"])
    ]

    # Promotions: a two-agreement deduction is split equally between its agreements (no double count).
    per_agreement: dict[str, Row] = {}
    for did, f in findings.items():
        amount = dec(deds.get(did, {}).get("amount"))
        for aid, part in allocate(amount, [str(a) for a in f.get("agreement_ids") or []]).items():
            p = per_agreement.setdefault(aid, {"deductions": 0, "claimed": Decimal(0)})
            p["deductions"] += 1
            p["claimed"] += part
    promotions = []
    for term in sorted(t.terms, key=lambda x: str(x["agreement_id"])):
        aid = str(term["agreement_id"])
        c = comp.get(aid)
        p = per_agreement.get(aid, {"deductions": 0, "claimed": Decimal(0)})
        promotions.append(
            {
                "agreement_id": aid,
                "retailer_id": term.get("retailer_id"),
                "mechanic": term.get("mechanic"),
                "promo_code": term.get("promo_code"),
                "monthly_fee_inr": money(dec(term.get("monthly_fee"))),
                "threshold_pct": str(term.get("threshold_pct")),
                "stores": len(term.get("store_ids") or []),
                "deductions": p["deductions"],
                "claimed_allocated_inr": money(p["claimed"]),
                "store_month_compliance": ratio(c["num"], c["den"]) if c else ratio(0, 0),
                "months_below_threshold": c["months_below"] if c else None,
                "lift": None if lifts.get(aid) is None else str(lifts[aid]),
            }
        )

    def claimed(d: Row) -> Decimal:
        return dec(d.get("amount"))

    tables_out: dict[str, Any] = {}
    for dim in ("store_id", "region", "cluster"):
        rows, rec = allocated_by(t, dim, claimed)
        tables_out[dim] = {
            "rows": rows[:100] if dim == "store_id" else rows,
            "rows_total": len(rows),
            "reconciliation": rec,
        }
    return {
        "retailers": retailer_rows,
        "promotions": promotions,
        "stores": tables_out["store_id"],
        "regions": tables_out["region"],
        "clusters": tables_out["cluster"],
        "compliance_definition": "complying visited store-months / visited store-months, in effective dates",
    }


# ----------------------------------------------------------------------------- 4 monitoring
GAP_KINDS = {
    "cpg_monitoring_gap": "CPG field monitoring gap: contracted store not visited in the month",
    "stockout_unresolved": "Unresolved stockout responsibility: store fails with out of stock in more "
    "than half of its visits (retailer replenishment or CPG supply: not in the data)",
    "retailer_execution_gap": "Retailer execution gap: store visited, mechanic not shown in more than "
    "half of the visits, stock not the main cause",
    "not_computable": "Compliance not computable (missing term or empty values): not a gap",
}


def classify_store(row: Row) -> str | None:
    """Gap kind of one visited store-month (EI-R4). None means it complies."""
    complies = row.get("store_complies")
    if complies is None:
        return "not_computable"
    if complies:
        return None
    visits = int(row.get("visits") or 0)
    if int(row.get("oos_true") or 0) * 2 > visits:
        return "stockout_unresolved"
    return "retailer_execution_gap"


def gap_rows(t: Tables) -> list[Row]:
    """Every gap per agreement, in-date month and contracted store, with its kind."""
    in_dates = {(str(c["agreement_id"]), str(c["month"])) for c in t.coverage if c.get("in_effective_dates")}
    contracted = {str(x["agreement_id"]): sorted(set(x.get("store_ids") or [])) for x in t.terms}
    retailer_of = {str(x["agreement_id"]): x.get("retailer_id") for x in t.terms}
    visited: dict[tuple[str, str], Row] = {}
    for s in t.store_compliance:
        visited[(f"{s['agreement_id']}|{s['month']}", str(s["store_id"]))] = s
    out: list[Row] = []
    for aid, month in sorted(in_dates):
        for store in contracted.get(aid, []):
            row = visited.get((f"{aid}|{month}", store))
            kind = "cpg_monitoring_gap" if row is None else classify_store(row)
            if kind is None:
                continue
            out.append(
                {
                    "agreement_id": aid,
                    "retailer_id": retailer_of.get(aid),
                    "month": month,
                    "store_id": store,
                    "kind": kind,
                    "visits": 0 if row is None else row.get("visits"),
                    "successes": None if row is None else row.get("successes"),
                    "oos_true": None if row is None else row.get("oos_true"),
                    "visit_ids": [] if row is None else row.get("visit_ids"),
                }
            )
    return out


def monitoring(t: Tables) -> Row:
    gaps = gap_rows(t)
    in_dates = [c for c in t.coverage if c.get("in_effective_dates")]
    coverage_alerts = [
        {
            "agreement_id": c["agreement_id"],
            "month": c["month"],
            "visited_n": c["visited_n"],
            "contracted_n": c["contracted_n"],
        }
        for c in in_dates
        if int(c["visited_n"]) * 2 < int(c["contracted_n"])
    ]
    store_months = sum(int(c["contracted_n"]) for c in in_dates)
    stockout_indicators = [s for s in t.store_compliance if int(s.get("oos_true") or 0) > 0]
    by_kind = _count(gaps, lambda g: str(g["kind"]))
    by_retailer: dict[str, dict[str, int]] = {}
    for g in gaps:
        r = by_retailer.setdefault(str(g["retailer_id"]), {k: 0 for k in GAP_KINDS})
        r[str(g["kind"])] += 1
    return {
        "contracted_store_months": store_months,
        "gaps_by_kind": by_kind,
        "gap_definitions": GAP_KINDS,
        "gaps_by_retailer": dict(sorted(by_retailer.items())),
        "gaps": gaps[:300],
        "gaps_total": len(gaps),
        "coverage_alerts": coverage_alerts,
        "coverage_alert_definition": "fewer than half of the contracted stores visited in the month",
        "stockout_indicator_store_months": len(stockout_indicators),
        "recommendations": recommendations(gaps, t),
    }


def recommendations(gaps: list[Row], t: Tables) -> list[Row]:
    """Analysis only (EI-R5): never written to results, ledger or outbox."""
    names = {str(r["retailer_id"]): r.get("name") for r in t.retailers}
    actions = {
        "cpg_monitoring_gap": "Raise field visit frequency for these stores (CPG field team).",
        "stockout_unresolved": "Review replenishment and supply with the retailer before the next claim.",
        "retailer_execution_gap": "Raise execution with the retailer's key account manager.",
    }
    out: list[Row] = []
    for kind, action in actions.items():
        counts = _count((g for g in gaps if g["kind"] == kind), lambda g: str(g["retailer_id"]))
        if counts:
            rid, n = next(iter(counts.items()))
            out.append(
                {
                    "label": NOT_BINDING,
                    "binding": False,
                    "kind": kind,
                    "retailer_id": rid,
                    "retailer": names.get(rid),
                    "store_months": n,
                    "action": action,
                }
            )
    return out


# ---------------------------------------------------------------------------- 5 data quality
def data_quality(t: Tables) -> Row:
    contradictions = [
        {
            "visit_id": v.get("visit_id"),
            "store_id": v.get("store_id"),
            "date": v.get("date"),
            "rep_notes": v.get("rep_notes_raw", v.get("rep_notes")),
            "language": v.get("note_language"),
            "display_raw": v.get("display_present_raw"),
            "display_effective": v.get("display_effective"),
            "price_raw": v.get("promo_price_seen_raw"),
            "price_effective": v.get("price_effective"),
            "lineage": {
                "source": v.get("_source"),
                "record": v.get("_record"),
                "row_sha256": v.get("_row_sha256"),
            },
        }
        for v in t.visits
        if v.get("notes_contradict_display") or v.get("notes_contradict_price")
    ]
    missing_terms = [
        {"doc_id": a.get("doc_id"), "kind": a.get("kind"), "missing": a.get("missing")}
        for a in t.agreement_terms
        if a.get("missing")
    ] + [
        {"doc_id": x.get("agreement_id"), "kind": "effective", "missing": x.get("incomplete")}
        for x in t.terms
        if x.get("incomplete")
    ]
    tables = sorted(set(t.raw_counts) | set(t.clean_counts))
    quarantined = _count(t.quarantine, lambda q: str(q.get("table")))
    lineage = [
        {
            "table": name,
            "raw_rows": t.raw_counts.get(name),
            "clean_rows": t.clean_counts.get(name),
            "quarantined_rows": quarantined.get(name, 0),
            "source": f"{name}.csv",
        }
        for name in tables
    ]
    return {
        "issues_by_severity": _count(t.issues, lambda i: str(i.get("severity"))),
        "issues_by_check": _count(t.issues, lambda i: str(i.get("check"))),
        "issues": t.issues[:300],
        "issues_total": len(t.issues),
        "quarantine": t.quarantine[:200],
        "quarantine_total": len(t.quarantine),
        "missing_terms": missing_terms,
        "contradictory_notes": contradictions[:300],
        "contradictory_notes_total": len(contradictions),
        "notes_needing_review": sum(bool(v.get("note_needs_review")) for v in t.visits),
        "lineage": lineage,
        "note": "Notes are shown verbatim as untrusted data. Notes can turn a true checkbox false, never "
        "the other way round.",
    }


# ------------------------------------------------------------------------------------ 7 sales
def weekly_totals(panel: Iterable[Row]) -> list[Row]:
    """Aggregate the weekly panel to one row per week with the month split of straddling weeks."""
    weeks: dict[date, Row] = {}
    for p in panel:
        week = p.get("week")
        if not isinstance(week, date):
            continue
        w = weeks.setdefault(week, {"units": Decimal(0), "revenue": Decimal(0), "months": {}})
        w["units"] += dec(p.get("units"))
        revenue = dec(p.get("revenue"))
        w["revenue"] += revenue
        for month, days in (p.get("month_days") or {}).items():
            w["months"][month] = w["months"].get(month, Decimal(0)) + revenue * Decimal(int(days)) / 7
    return [
        {
            "week": k.isoformat(),
            "units": str(v["units"]),
            "revenue_inr": money(v["revenue"]),
            "revenue_by_month_inr": {m: money(x) for m, x in sorted(v["months"].items())},
        }
        for k, v in sorted(weeks.items())
    ]


def sales(t: Tables) -> Row:
    comp = _compliance_by_agreement(t)
    thresholds = {str(x["agreement_id"]): dec(x.get("threshold_pct")) for x in t.terms}
    points: list[Row] = []
    quadrants: dict[str, int] = {}
    for s in sorted(t.sales_summary, key=lambda s: str(s["agreement_id"])):
        aid = str(s["agreement_id"])
        c = comp.get(aid)
        lift = None if s.get("lift") is None else dec(s["lift"])
        rate = Decimal(c["num"]) / Decimal(c["den"]) if c and c["den"] else None
        if rate is None or lift is None:
            quadrant = "not computable"
        else:
            compliant = rate * 100 >= thresholds.get(aid, Decimal(0))
            quadrant = (
                f"{'compliant' if compliant else 'non-compliant'} / {'lift' if lift > 1 else 'no lift'}"
            )
        quadrants[quadrant] = quadrants.get(quadrant, 0) + 1
        points.append(
            {
                "agreement_id": aid,
                "compliance_rate": None if rate is None else round(float(rate), 4),
                "threshold_pct": str(thresholds.get(aid)),
                "lift": None if lift is None else str(lift),
                "quadrant": quadrant,
            }
        )
    month_totals: dict[str, Decimal] = {}
    for w in t.weekly_totals:
        for m, v in w["revenue_by_month_inr"].items():
            month_totals[m] = month_totals.get(m, Decimal(0)) + dec(v)
    return {
        "weekly": t.weekly_totals,
        "monthly_revenue_inr": {m: money(v) for m, v in sorted(month_totals.items())},
        "month_split_rule": "a Monday week's revenue is split to months by its days in each month",
        "lift_vs_compliance": points,
        "quadrants": dict(sorted(quadrants.items())),
        "note": "Supporting analysis only: sales lift never decides a finding.",
    }


# ----------------------------------------------------------------------------- 8 observability
def _load(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except ValueError:
        return None


def research_summary(folder: Path) -> Row:
    comparisons = []
    for path in sorted(folder.glob("comparison_*.json")):
        c = _load(path)
        if not c:
            continue
        strategies = {}
        for name, s in c.get("strategies", {}).items():
            run = (s.get("runs") or [None])[0]
            strategies[name] = (
                s.get("note")
                if run is None
                else {
                    k: run.get(k)
                    for k in (
                        "agreement_set_with_agreement",
                        "finding_reason_amount_open",
                        "correct_auto_filing_open",
                        "valid_incorrectly_filed",
                        "runtime_s",
                        "model_calls",
                        "input_tokens",
                        "output_tokens",
                        "cost_usd",
                    )
                }
            )
        comparisons.append({"file": path.name, "data_dir": c.get("data_dir"), "strategies": strategies})
    experiments = _load(folder / "experiments.json") or {}
    live = _load(folder / "experiments_live.json") or {}
    live_runs: list[Row] = []
    hooks_live = live.get("hooks_live") if isinstance(live.get("hooks_live"), dict) else None
    for arm, a in ((hooks_live or {}).get("arms") or {}).items():
        for r in a.get("runs") or []:
            live_runs.append(
                {
                    "arm": arm,
                    "stop_reason": r.get("stop_reason"),
                    "steps": r.get("steps"),
                    "input_tokens": r.get("input_tokens"),
                    "output_tokens": r.get("output_tokens"),
                    "latency_s": r.get("latency_s"),
                    "cost_usd": r.get("cost_usd", "unknown"),
                }
            )
    return {
        "comparisons": comparisons or "not measured",
        "experiments": {k: v for k, v in experiments.items() if k in ("hooks", "latency", "triage")}
        or "not measured",
        "injection": (experiments.get("injection") or {}).get("deterministic_path", "not measured"),
        "live_model_runs": {
            "model": (hooks_live or {}).get("model"),
            "data_dir": live.get("data_dir"),
            "runs": live_runs,
        }
        if live_runs
        else "not measured",
    }


def observability(t: Tables, research_dir: Path | None) -> Row:
    traces = t.agent_trace
    stops = _count(traces, lambda x: str(x.get("stop_reason")))
    costs = [x.get("cost_usd") for x in traces]
    info = t.run_info
    return {
        "run": info,
        "agent": {
            "cases": len(traces),
            "stop_reasons": stops,
            "tool_calls": sum(len(x.get("tool_calls") or []) for x in traces),
            "tool_failures": sum(len(x.get("tool_failures") or []) for x in traces),
            "denied_calls": sum(len(x.get("denied") or []) for x in traces),
            "repairs": sum(int(x.get("repairs") or 0) for x in traces),
            "input_tokens": sum(int(x.get("input_tokens") or 0) for x in traces),
            "output_tokens": sum(int(x.get("output_tokens") or 0) for x in traces),
            "latency_s": round(sum(float(x.get("latency_s") or 0) for x in traces), 3),
            "cost_usd": "unknown (prices not verified)"
            if any(c is None for c in costs) and info.get("model_calls")
            else round(sum(float(c or 0) for c in costs), 6),
        },
        "research": research_summary(research_dir) if research_dir else "not measured",
        "note": "Cost is shown only from verified prices; otherwise it is 'unknown'. Offline runs make 0 "
        "model calls, so unclear cases are escalated to the analyst.",
    }


# ------------------------------------------------------------------------------------- run glue
def from_run(run: Any) -> Tables:
    """Read the tables of a PipelineRun (usecase.pipeline). The store refuses `_key/`."""
    store = run.ctx.store

    def get(layer: str, name: str) -> list[Row]:
        return store.get(layer, name) if store.has(layer, name) else []

    findings = get("clean", "findings_reviewed") or get("clean", "findings")
    raw_names = store.tables("raw")
    records = [r.record for r in run.results.values()]
    config = getattr(run.ctx.model, "config", None)
    return Tables(
        findings=findings,
        ledger=get("kpi", "dispute_ledger"),
        outcome_summary=get("kpi", "outcome_summary"),
        packs=get("clean", "evidence_packs"),
        audit=get("kpi", "filing_audit"),
        deductions=get("clean", "deductions"),
        retailers=get("clean", "retailers"),
        stores=get("clean", "stores"),
        terms=get("clean", "effective_terms"),
        agreement_terms=get("clean", "agreement_terms"),
        coverage=get("kpi", "promo_coverage"),
        store_compliance=get("kpi", "promo_store_compliance"),
        compliance=get("kpi", "promo_compliance"),
        sales_summary=get("kpi", "promo_sales_summary"),
        weekly_totals=weekly_totals(get("kpi", "weekly_sales_panel")),
        issues=get("kpi", "data_quality_issues"),
        quarantine=get("clean", "quarantine"),
        visits=get("clean", "visits_interpreted"),
        raw_counts={n: len(get("raw", n)) for n in raw_names if n != "documents"},
        clean_counts={n: len(get("clean", n)) for n in raw_names if store.has("clean", n)},
        agent_trace=get("kpi", "agent_trace"),
        run_info={
            "data_dir": run.ctx.run_id,
            "model": run.ctx.model.name,
            "dry_run": run.ctx.dry_run,
            "runtime_s": run.runtime_s,
            "complete": run.complete,
            "errors": list(run.errors),
            "timings_s": dict(run.timings),
            "model_calls": run.model_calls,
            "input_tokens": sum(r.input_tokens for r in records),
            "output_tokens": sum(r.output_tokens for r in records),
            "cost_usd": run.cost_usd
            if config is not None and config.prices_verified
            else ("unknown (prices not verified)" if run.model_calls else 0.0),
        },
    )


def all_views(t: Tables, research_dir: Path | None) -> dict[str, Row]:
    return {
        "executive": executive(t),
        "analyst": analyst(t),
        "key_account": key_account(t),
        "monitoring": monitoring(t),
        "data_quality": data_quality(t),
        "sales": sales(t),
        "observability": observability(t, research_dir),
    }


def jsonable(value: Any) -> Any:
    """Decimals and dates as strings, sets as sorted lists (for the JSON API)."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [jsonable(v) for v in value]
    if isinstance(value, set):
        return sorted(jsonable(v) for v in value)
    return value
