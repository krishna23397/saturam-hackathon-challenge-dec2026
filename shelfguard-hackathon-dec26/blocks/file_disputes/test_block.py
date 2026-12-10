"""file_disputes behaviour: the routing guard at the INR 2,00,000 limit, exception routes, no approval
step, dry run writes nothing, live writes are idempotent, conflicting payloads are refused, all audited."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.file_disputes.block import FileInput, FileSettings, decide_route, payload, run
from conftest import CtxFactory
from contract.block import Context

LIMIT = Decimal(200000)
OK = {"checked": True, "supported": True, "problems": []}


def pack(did: str = "D1", finding: str = "invalid", amount: str = "100000", **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "deduction_id": did,
        "retailer_id": "R1",
        "invoice_id": f"INV-{did}",
        "period": "2026-08-01..2026-08-31",
        "amount_claimed_inr": amount,
        "agreement_ids": ["A1"],
        "finding": finding,
        "reason": "over_fee" if finding == "partial" else "wrong_stores",
        "disputable_amount_inr": amount,
        "route": "auto_filed",
        "route_reason": "",
        "evidence": [
            {"source": "deductions", "id": did, "quote": "ref", "exists": True},
            {"source": "agreements", "id": "A1", "quote": "Stores: S1", "exists": True},
        ],
    }
    base.update(kw)
    return base


# ------------------------------------------------------------------ routing guard (pure)


def test_valid_gets_route_none() -> None:
    assert decide_route(pack(finding="valid", amount="0"), OK, LIMIT) == ("none", "")


@pytest.mark.parametrize(
    ("finding", "reason"),
    [("no_agreement", "no agreement"), ("insufficient_evidence", "insufficient evidence")],
)
def test_exception_findings_go_to_the_analyst(finding: str, reason: str) -> None:
    assert decide_route(pack(finding=finding), OK, LIMIT) == ("analyst", reason)


def test_exactly_at_the_limit_is_filed_automatically() -> None:
    assert decide_route(pack(amount="200000"), OK, LIMIT)[0] == "auto_filed"
    assert decide_route(pack(finding="partial", amount="200000.00"), OK, LIMIT)[0] == "auto_filed"


@pytest.mark.parametrize("amount", ["200000.01", "200001", "950000"])
def test_over_the_limit_goes_to_the_analyst(amount: str) -> None:
    route, reason = decide_route(pack(amount=amount), OK, LIMIT)
    assert route == "analyst" and "over the auto-filing limit" in reason


def test_upstream_escalation_is_never_upgraded() -> None:
    p = pack(route="analyst", route_reason="note reading changes the result")
    assert decide_route(p, OK, LIMIT) == ("analyst", "note reading changes the result")


def test_failed_or_missing_evidence_check_goes_to_the_analyst() -> None:
    bad = {"checked": True, "supported": False, "problems": ["does not cite matched agreement A1"]}
    assert decide_route(pack(), bad, LIMIT)[0] == "analyst"
    assert "A1" in decide_route(pack(), bad, LIMIT)[1]
    assert decide_route(pack(), None, LIMIT) == (
        "analyst",
        "evidence does not support the finding: no evidence check",
    )


def test_unknown_finding_and_zero_amount_go_to_the_analyst() -> None:
    assert decide_route(pack(finding="maybe"), OK, LIMIT)[0] == "analyst"
    assert decide_route(pack(amount="0"), OK, LIMIT) == ("analyst", "no disputable amount")


def test_payload_has_no_timestamp_and_is_not_called_a_recovery() -> None:
    body = payload(pack())
    assert not any("time" in k or k in ("date", "filed_at", "created") for k in body)
    assert "not a recovery" in body["status"]
    assert all(set(e) == {"source", "id", "quote"} for e in body["evidence"])


# ------------------------------------------------------------------ run: outbox, dry run, audit


def ctx_with(make_ctx: CtxFactory, tmp_path: Path, packs: list[dict[str, Any]], dry_run: bool) -> Context:
    ctx = make_ctx(tmp_path / "data", dry_run=dry_run, outbox_dir=tmp_path / "outbox")
    ctx.store.put("clean", "evidence_packs", packs)
    ctx.store.put("clean", "evidence_checks", [{"deduction_id": p["deduction_id"], **OK} for p in packs])
    return ctx


WORLD = [
    pack("D1"),
    pack("D2", amount="250000"),
    pack("D3", finding="valid", amount="0"),
    pack("D4", finding="no_agreement", agreement_ids=[]),
]


def test_dry_run_writes_nothing_to_the_outbox(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = ctx_with(make_ctx, tmp_path, WORLD, dry_run=True)
    out = run(FileInput(), FileSettings(), ctx)
    assert out.output.by_route == {"analyst": 2, "auto_filed": 1, "none": 1}
    assert out.output.auto_filed_amount_inr == Decimal(100000)
    assert out.output.performed_writes == 0 and out.output.planned_writes == 3
    assert ctx.outbox.written() == [] and not (tmp_path / "outbox").exists()
    assert all(w.performed is False for w in out.record.writes if w.target.startswith("outbox:"))
    audit = ctx.store.get("kpi", "filing_audit")
    assert len(audit) == 4 and all(a["dry_run"] and not a["performed"] for a in audit)
    assert {a["deduction_id"]: a["action"] for a in audit} == {
        "D1": "file_dispute", "D2": "queue_for_analyst", "D3": "no_action", "D4": "queue_for_analyst"
    }  # fmt: skip


def test_live_run_files_within_limit_without_an_approval_step(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = ctx_with(make_ctx, tmp_path, WORLD, dry_run=False)
    out = run(FileInput(), FileSettings(), ctx)
    assert ctx.outbox.written() == [
        "analyst_queue/D2.json", "analyst_queue/D4.json", "disputes/D1.json"
    ]  # fmt: skip
    filed = json.loads((tmp_path / "outbox" / "disputes" / "D1.json").read_text(encoding="utf-8"))
    assert filed["deduction_id"] == "D1" and filed["disputable_amount_inr"] == "100000"
    assert out.output.performed_writes == 3 and out.output.conflicts == 0
    assert not any("approv" in k for k in filed)


def test_filing_twice_is_a_no_op(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx1 = ctx_with(make_ctx, tmp_path, WORLD, dry_run=False)
    first = run(FileInput(), FileSettings(), ctx1)
    ctx2 = ctx_with(make_ctx, tmp_path, WORLD, dry_run=False)
    again = run(FileInput(), FileSettings(), ctx2)
    assert again.output.conflicts == 0 and again.output.by_route == first.output.by_route
    assert ctx2.outbox.written() == ctx1.outbox.written()
    keys1 = [a["idempotency_key"] for a in ctx1.store.get("kpi", "filing_audit")]
    keys2 = [a["idempotency_key"] for a in ctx2.store.get("kpi", "filing_audit")]
    assert keys1 == keys2 and len(set(keys1)) == 4


def test_a_different_payload_under_the_same_id_is_refused(make_ctx: CtxFactory, tmp_path: Path) -> None:
    run(FileInput(), FileSettings(), ctx_with(make_ctx, tmp_path, [pack("D1")], dry_run=False))
    changed = [pack("D1", amount="120000")]
    out = run(FileInput(), FileSettings(), ctx_with(make_ctx, tmp_path, changed, dry_run=False))
    assert out.output.conflicts == 1 and out.output.by_route == {"analyst": 1}
    routes = out.record.decisions
    assert routes[0].outcome == "analyst" and "outbox conflict" in routes[0].reason
    kept = json.loads((tmp_path / "outbox" / "disputes" / "D1.json").read_text(encoding="utf-8"))
    assert kept["disputable_amount_inr"] == "100000"  # never overwritten


def test_limit_comes_from_settings(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = ctx_with(make_ctx, tmp_path, [pack("D1", amount="100000")], dry_run=True)
    out = run(FileInput(), FileSettings(auto_file_limit_inr=Decimal(50000)), ctx)
    assert out.output.by_route == {"analyst": 1}


def test_missing_tables_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    out = run(FileInput(), FileSettings(), make_ctx(tmp_path / "e"))
    assert out.output.complete is False and out.output.deductions == 0 and out.record.errors
