"""file_disputes: the final routing guard and the local-only filing (Statement 3 p2 "Limits required").

A dispute is filed automatically only if the finding is invalid or partial, the disputable amount is at most
the limit (INR 2,00,000 from meta.json params), its evidence pack passed verification, and no earlier stage
sent it to the analyst. Everything else goes to the analyst exception queue with a reason; valid
deductions get route none. There is no approval step for eligible filings (Process Automation).

Filing writes `disputes/<deduction_id>.json` to the injected outbox; exceptions write
`analyst_queue/<deduction_id>.json`. In dry run nothing is written: the writes are only planned. Payloads
are deterministic, so filing twice is a no-op; a different payload under the same id is refused and the
case goes to the analyst. Every decision gets an audit row.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.outbox import OutboxConflict
from contract.records import RunRecord

NAME = "file_disputes"
Route = Literal["auto_filed", "analyst", "none"]
ACTIONS = {"auto_filed": "file_dispute", "analyst": "queue_for_analyst", "none": "no_action"}


class FileSettings(BlockSettings):
    auto_file_limit_inr: Decimal = Field(default=Decimal(200000), gt=0)
    write_analyst_queue: bool = True


class FileInput(BlockInput):
    packs_table: str = "evidence_packs"
    checks_table: str = "evidence_checks"
    routes_table: str = "dispute_routes"
    audit_table: str = "filing_audit"


class FileOutput(BlockOutput):
    deductions: int
    by_route: dict[str, int]
    auto_filed_amount_inr: Decimal
    planned_writes: int
    performed_writes: int
    conflicts: int
    dry_run: bool
    complete: bool


def decide_route(pack: dict[str, Any], check: dict[str, Any] | None, limit: Decimal) -> tuple[Route, str]:
    """Pure routing guard. Can only keep or lower a route, never raise one to auto_filed on its own."""
    finding = str(pack.get("finding") or "")
    amount = Decimal(str(pack.get("disputable_amount_inr") or 0))
    upstream = str(pack.get("route") or "")
    if finding == "valid":
        return "none", ""
    if finding == "no_agreement":
        return "analyst", "no agreement"
    if finding == "insufficient_evidence":
        return "analyst", "insufficient evidence"
    if finding not in ("invalid", "partial"):
        return "analyst", f"unresolved finding {finding!r}"
    if upstream == "analyst":
        return "analyst", str(pack.get("route_reason") or "sent to the analyst upstream")
    if amount > limit:
        return "analyst", f"disputable INR {amount} is over the auto-filing limit INR {limit}"
    if amount <= 0:
        return "analyst", "no disputable amount"
    if check is None or not check.get("supported"):
        problems = "; ".join((check or {}).get("problems") or ["no evidence check"])
        return "analyst", f"evidence does not support the finding: {problems}"
    return "auto_filed", "within limit, evidence verified"


def payload(pack: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "promotion_deduction_dispute",
        "deduction_id": pack["deduction_id"],
        "retailer_id": pack.get("retailer_id"),
        "invoice_id": pack.get("invoice_id"),
        "period": pack.get("period"),
        "amount_claimed_inr": pack.get("amount_claimed_inr"),
        "finding": pack.get("finding"),
        "reason": pack.get("reason"),
        "disputable_amount_inr": pack.get("disputable_amount_inr"),
        "agreement_ids": pack.get("agreement_ids"),
        "evidence": [{k: e.get(k) for k in ("source", "id", "quote")} for e in pack.get("evidence") or []],
        "status": "filed, awaiting retailer response (not a recovery)",
    }


def run(inp: FileInput, settings: FileSettings, ctx: Context) -> BlockResult[FileOutput]:
    record: RunRecord = ctx.new_record(NAME)
    packs = ctx.store.get("clean", inp.packs_table) if ctx.store.has("clean", inp.packs_table) else []
    checks = (
        {str(c["deduction_id"]): c for c in ctx.store.get("clean", inp.checks_table)}
        if ctx.store.has("clean", inp.checks_table)
        else {}
    )
    for t in (inp.packs_table, inp.checks_table):
        if ctx.store.has("clean", t):
            record.read(f"clean.{t}")
        else:
            record.error(f"clean.{t} not built")
    routes: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    planned = performed = conflicts = 0
    for pack in sorted(packs, key=lambda p: str(p["deduction_id"])):
        did = str(pack["deduction_id"])
        route, reason = decide_route(pack, checks.get(did), settings.auto_file_limit_inr)
        kind = {"auto_filed": "disputes", "analyst": "analyst_queue"}.get(route)
        body = (
            payload(pack) if route == "auto_filed" else {"deduction_id": did, "reason": reason, "pack": pack}
        )
        key = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        target, done = None, False
        if kind is not None and (kind == "disputes" or settings.write_analyst_queue):
            target = ctx.outbox.target(kind, did)
            try:
                path = ctx.outbox.write(kind, did, body)
                done = path is not None
                planned += 1
                performed += int(done)
            except OutboxConflict as exc:
                conflicts += 1
                route, reason = "analyst", f"outbox conflict: {exc}"
            record.wrote(f"outbox:{target}", kind, performed=done)
        routes.append({"deduction_id": did, "route": route, "route_reason": reason})
        audit.append(
            {
                "deduction_id": did,
                "action": ACTIONS[route],
                "route": route,
                "reason": reason,
                "idempotency_key": key,
                "outbox_target": target,
                "performed": done,
                "dry_run": ctx.dry_run,
            }
        )
        record.decide(did, route, reason)
    ctx.store.put("clean", inp.routes_table, routes)
    ctx.store.put("kpi", inp.audit_table, audit)
    record.wrote(f"clean.{inp.routes_table}", "store", performed=True)
    record.wrote(f"kpi.{inp.audit_table}", "store", performed=True)
    by_route: dict[str, int] = {}
    for r in routes:
        by_route[r["route"]] = by_route.get(r["route"], 0) + 1
    amounts = {str(p["deduction_id"]): Decimal(str(p.get("disputable_amount_inr") or 0)) for p in packs}
    filed = sum((amounts[r["deduction_id"]] for r in routes if r["route"] == "auto_filed"), Decimal(0))
    out = FileOutput(
        deductions=len(routes),
        by_route=dict(sorted(by_route.items())),
        auto_filed_amount_inr=filed,
        planned_writes=planned,
        performed_writes=performed,
        conflicts=conflicts,
        dry_run=ctx.dry_run,
        complete=bool(packs) and bool(checks),
    )
    return BlockResult(out, record)
