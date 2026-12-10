"""decide_findings: apply the Statement 3 finding rules to every deduction (spec 04).

Inputs are the clean deductions, the matches from match_deductions, the effective terms from
resolve_amendments and the interpreted visits (checkbox values kept; note contradictions flagged). The
pure engine in `rules.py` applies rules 1 to 7 in order with exact Decimal arithmetic, routes each case
under the auto-filing limit, and cites the evidence S p4 asks for. No model is used and no setting can
change a rule. Sales lift may be attached as supporting evidence only; it is never an engine input.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pydantic import Field

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

from .quality import QualityIssue, issue
from .rules import Claim, Decision, Terms, Visit, decide, duplicates

NAME = "decide_findings"


class DecideSettings(BlockSettings):
    auto_file_limit_inr: Decimal = Field(default=Decimal(200000), gt=0)  # from meta.json params
    display_field: str = "display_present"
    price_field: str = "promo_price_seen"
    share_field: str = "shelf_share_pct"
    stock_field: str = "out_of_stock"
    contradict_display_field: str = "notes_contradict_display"
    contradict_price_field: str = "notes_contradict_price"
    max_visit_citations: int = Field(default=10, ge=1)


class DecideInput(BlockInput):
    deductions_table: str = "deductions"
    matches_table: str = "deduction_matches"
    terms_table: str = "effective_terms"
    visits_table: str = "visits_interpreted"
    sales_summary_table: str = "promo_sales_summary"  # kpi, optional, supporting evidence only
    findings_table: str = "findings"
    issues_table: str = "issues_decide_findings"


class DecideOutput(BlockOutput):
    deductions: int
    by_finding: dict[str, int]
    by_route: dict[str, int]
    auto_filed_amount_inr: Decimal
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


def _dec(value: Any) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def _date(value: Any) -> dt.date | None:
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def to_terms(row: dict[str, Any]) -> Terms:
    return Terms(
        agreement_id=str(row["agreement_id"]),
        store_ids=frozenset(str(s) for s in row.get("store_ids") or []),
        start=_date(row.get("start_date")),
        end=_date(row.get("end_date")),
        fee=_dec(row.get("monthly_fee")),
        threshold=_dec(row.get("threshold_pct")),
        mechanic=row.get("mechanic"),
        agreed_share=_dec(row.get("agreed_share_pct")),
        provenance=dict(row.get("provenance") or {}),
        incomplete=tuple(row.get("incomplete") or ()),
    )


def to_visit(row: dict[str, Any], s: DecideSettings) -> Visit | None:
    day = _date(row.get("date"))
    if day is None or not row.get("store_id"):
        return None
    return Visit(
        visit_id=str(row.get("_evidence_id") or row.get("visit_id")),
        store_id=str(row["store_id"]),
        date=day,
        display=row.get(s.display_field),
        price=row.get(s.price_field),
        share=_dec(row.get(s.share_field)),
        out_of_stock=row.get(s.stock_field),
        contradict_display=bool(row.get(s.contradict_display_field)),
        contradict_price=bool(row.get(s.contradict_price_field)),
    )


def money(value: Decimal) -> str:
    return str(int(value)) if value == value.to_integral_value() else format(value.normalize(), "f")


def to_row(d: Decision, supporting: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "deduction_id": d.deduction_id,
        "agreement_ids": list(d.agreement_ids),
        "finding": d.finding,
        "reason": d.reason,
        "disputable_amount": d.disputable_amount,
        "route": d.route,
        "route_reason": d.route_reason,
        "decisive_rule": d.decisive_rule,
        "trace": [c.__dict__ for c in d.trace],
        "evidence": [c.__dict__ for c in d.evidence],
        "facts": [
            {
                "agreement_id": f.agreement_id,
                "stores": f.stores,
                "visited": f.visited,
                "complying": f.complying,
                "overridden_visits": f.overridden,
                "non_complying_stores": [o.store_id for o in f.outcomes if not o.complies],
            }
            for f in d.facts
        ],
        "supporting": supporting or {},
    }


def run(inp: DecideInput, settings: DecideSettings, ctx: Context) -> BlockResult[DecideOutput]:
    record: RunRecord = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    needed = (inp.deductions_table, inp.matches_table, inp.terms_table, inp.visits_table)
    missing = [t for t in needed if not ctx.store.has("clean", t)]
    for t in missing:
        issues.append(issue("error", "missing_source", t, f"clean.{t} not built; findings cannot be decided"))
    if inp.deductions_table in missing or inp.matches_table in missing:
        ctx.store.put("clean", inp.findings_table, [])
        ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
        empty = DecideOutput(
            deductions=0,
            by_finding={},
            by_route={},
            auto_filed_amount_inr=Decimal(0),
            complete=False,
            issues=issues,
        )
        return BlockResult(empty, record)

    def rows(layer: str, table: str) -> list[dict[str, Any]]:
        if not ctx.store.has(layer, table):  # type: ignore[arg-type]
            return []
        record.read(f"{layer}.{table}")
        return ctx.store.get(layer, table)  # type: ignore[arg-type]

    deductions = rows("clean", inp.deductions_table)
    matches = {str(m["deduction_id"]): m for m in rows("clean", inp.matches_table)}
    terms = {str(t["agreement_id"]): to_terms(t) for t in rows("clean", inp.terms_table)}
    visits_by_store: dict[str, list[Visit]] = {}
    for v in rows("clean", inp.visits_table):
        visit = to_visit(v, settings)
        if visit is not None:
            visits_by_store.setdefault(visit.store_id, []).append(visit)
    sales: dict[tuple[str, str], dict[str, Any]] = {}
    for s in rows("kpi", inp.sales_summary_table):
        sales[(str(s.get("agreement_id")), str(s.get("month", "")))] = s

    claims: list[Claim] = []
    for d in deductions:
        day, start, end = _date(d.get("date")), _date(d.get("period_start")), _date(d.get("period_end"))
        amount = _dec(d.get("amount"))
        did = str(d.get("_evidence_id") or d["deduction_id"])
        if day is None or start is None or end is None or amount is None:
            message = "deduction lacks a date, period or amount; sent to the analyst"
            issues.append(issue("error", "undecidable_deduction", "deductions", message, record_id=did))
            continue
        claims.append(Claim(did, day, start, end, amount, tuple(str(s) for s in d.get("stores_cited") or [])))
    matched = {
        c.deduction_id: tuple(matches.get(c.deduction_id, {}).get("agreement_ids") or []) for c in claims
    }
    earlier = duplicates(claims, matched)

    out: list[dict[str, Any]] = []
    for c in sorted(claims, key=lambda c: c.deduction_id):
        m = matches.get(c.deduction_id, {})
        ids = matched[c.deduction_id]
        unknown_ids = [a for a in ids if a not in terms]
        reasons = list(m.get("reasons") or [])
        if unknown_ids:
            reasons.append(f"matched agreements without terms: {unknown_ids}")
        if c.deduction_id not in matches:
            reasons.append("no match row")
        agreement_terms = [terms[a] for a in ids if a in terms]
        stores = {s for t in agreement_terms for s in t.store_ids}
        visits = [v for s in stores for v in visits_by_store.get(s, [])]
        decision = decide(
            c,
            agreement_terms,
            earlier=earlier.get(c.deduction_id),
            visits=visits,
            limit=settings.auto_file_limit_inr,
            needs_analyst=reasons,
            max_visit_citations=settings.max_visit_citations,
        )
        month = c.period_start.isoformat()[:7]
        supporting = {
            "sales": {a: sales[(a, month)] for a in ids if (a, month) in sales},
            "note": "supporting evidence only; sales never decide a finding",
        }
        row = to_row(decision, supporting if supporting["sales"] else None)
        out.append(row)
        record.decide(c.deduction_id, f"{decision.finding}/{decision.reason or '-'}", decision.route)

    ctx.store.put("clean", inp.findings_table, out)
    record.wrote(f"clean.{inp.findings_table}", "store", performed=True)
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    record.wrote(f"kpi.{inp.issues_table}", "store", performed=True)
    by_finding: dict[str, int] = {}
    by_route: dict[str, int] = {}
    for r in out:
        label = f"{r['finding']}/{r['reason']}" if r["reason"] else r["finding"]
        by_finding[label] = by_finding.get(label, 0) + 1
        by_route[r["route"]] = by_route.get(r["route"], 0) + 1
    filed = sum((r["disputable_amount"] for r in out if r["route"] == "auto_filed"), Decimal(0))
    output = DecideOutput(
        deductions=len(out),
        by_finding=dict(sorted(by_finding.items())),
        by_route=dict(sorted(by_route.items())),
        auto_filed_amount_inr=filed,
        complete=not missing,
        issues=issues,
    )
    return BlockResult(output, record)
