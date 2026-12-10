"""track_outcomes: one ledger row per deduction and separate amount buckets (Statement 3 p1 stage 6).

Buckets are never merged: claimed (deduction amount), disputable (invalid or partial findings), eligible
(routed auto_filed), filed (outbox write actually performed), disputed, settled, recovered. The last three
come only from explicit outcome events (optional `clean.dispute_outcomes`: deduction_id, status, amount_inr).
Without events they are 0. Filing a dispute is not a recovery.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

NAME = "track_outcomes"
EVENT_STATUSES = ("disputed", "settled", "recovered", "rejected")
NOTE = "Filed is not recovered: recovered counts only amounts confirmed by an outcome event."


class OutcomeSettings(BlockSettings):
    pass


class OutcomeInput(BlockInput):
    packs_table: str = "evidence_packs"
    routes_table: str = "dispute_routes"
    audit_table: str = "filing_audit"
    outcomes_table: str = "dispute_outcomes"
    ledger_table: str = "dispute_ledger"
    summary_table: str = "outcome_summary"


class OutcomeOutput(BlockOutput):
    deductions: int
    by_status: dict[str, int]
    amounts_inr: dict[str, Decimal]
    outcome_events: int
    ignored_events: int
    note: str
    complete: bool


def _dec(value: Any) -> Decimal:
    try:
        return Decimal(str(value)) if value not in (None, "") else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


def run(inp: OutcomeInput, settings: OutcomeSettings, ctx: Context) -> BlockResult[OutcomeOutput]:
    record: RunRecord = ctx.new_record(NAME)

    def rows(layer: Literal["clean", "kpi"], table: str, required: bool = True) -> list[dict[str, Any]]:
        if not ctx.store.has(layer, table):
            if required:
                record.error(f"{layer}.{table} not built")
            return []
        record.read(f"{layer}.{table}")
        return ctx.store.get(layer, table)

    packs = {str(p["deduction_id"]): p for p in rows("clean", inp.packs_table)}
    routes = {str(r["deduction_id"]): r for r in rows("clean", inp.routes_table)}
    audit = {str(a["deduction_id"]): a for a in rows("kpi", inp.audit_table)}
    events: dict[str, list[dict[str, Any]]] = {}
    ignored = 0
    for e in rows("clean", inp.outcomes_table, required=False):
        did, status = str(e.get("deduction_id") or ""), str(e.get("status") or "")
        filed = bool(audit.get(did, {}).get("performed"))
        if status not in EVENT_STATUSES or not filed:
            ignored += 1  # an outcome for a dispute we never filed cannot be counted
            record.error(f"outcome event ignored for {did!r}: status {status!r}, filed={filed}")
            continue
        events.setdefault(did, []).append(e)

    names = ("claimed", "disputable", "eligible", "filed", "disputed", "settled", "recovered")
    buckets = {k: Decimal(0) for k in names}
    ledger: list[dict[str, Any]] = []
    by_status: dict[str, int] = {}
    for did in sorted(packs):
        p, r, a = packs[did], routes.get(did, {}), audit.get(did, {})
        route = str(r.get("route") or "analyst")
        claimed, disputable = _dec(p.get("amount_claimed_inr")), _dec(p.get("disputable_amount_inr"))
        buckets["claimed"] += claimed
        if p.get("finding") in ("invalid", "partial"):
            buckets["disputable"] += disputable
        status = {"none": "none", "analyst": "queued_for_analyst"}.get(route, "eligible_planned")
        row_amounts = {"disputed": Decimal(0), "settled": Decimal(0), "recovered": Decimal(0)}
        if route == "auto_filed":
            buckets["eligible"] += disputable
            if a.get("performed"):
                buckets["filed"] += disputable
                status = "filed"
        for e in events.get(did, []):
            s = str(e["status"])
            status = s
            if s in row_amounts:
                amount = _dec(e.get("amount_inr")) if e.get("amount_inr") not in (None, "") else disputable
                row_amounts[s] += amount
                buckets[s] += amount
        by_status[status] = by_status.get(status, 0) + 1
        ledger.append(
            {
                "deduction_id": did,
                "route": route,
                "status": status,
                "amount_claimed_inr": str(claimed),
                "disputable_amount_inr": str(disputable),
                **{f"{k}_inr": str(v) for k, v in row_amounts.items()},
            }
        )
    ctx.store.put("kpi", inp.ledger_table, ledger)
    summary = [{"bucket": k, "amount_inr": str(v)} for k, v in buckets.items()]
    summary.append({"bucket": "note", "amount_inr": NOTE})
    ctx.store.put("kpi", inp.summary_table, summary)
    record.wrote(f"kpi.{inp.ledger_table}", "store", performed=True)
    record.wrote(f"kpi.{inp.summary_table}", "store", performed=True)
    out = OutcomeOutput(
        deductions=len(ledger),
        by_status=dict(sorted(by_status.items())),
        amounts_inr=buckets,
        outcome_events=sum(len(v) for v in events.values()),
        ignored_events=ignored,
        note=NOTE,
        complete=bool(packs) and bool(routes),
    )
    return BlockResult(out, record)
