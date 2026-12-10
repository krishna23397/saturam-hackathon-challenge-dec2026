"""track_outcomes behaviour: the buckets stay apart, a dry run files nothing, recovery comes only from
outcome events on disputes that were actually filed, and the summary says filed is not recovered."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from blocks.track_outcomes.block import OutcomeInput, OutcomeSettings, run
from conftest import CtxFactory
from contract.block import Context

PACKS = [
    {
        "deduction_id": "D1",
        "finding": "invalid",
        "amount_claimed_inr": "100000",
        "disputable_amount_inr": "100000",
    },
    {
        "deduction_id": "D2",
        "finding": "partial",
        "amount_claimed_inr": "300000",
        "disputable_amount_inr": "250000",
    },
    {"deduction_id": "D3", "finding": "valid", "amount_claimed_inr": "50000", "disputable_amount_inr": "0"},
]
ROUTES = [
    {"deduction_id": "D1", "route": "auto_filed"},
    {"deduction_id": "D2", "route": "analyst"},
    {"deduction_id": "D3", "route": "none"},
]


def ctx_with(
    make_ctx: CtxFactory, tmp_path: Path, performed: bool, events: list[dict[str, Any]] | None = None
) -> Context:
    ctx = make_ctx(tmp_path / "o")
    ctx.store.put("clean", "evidence_packs", PACKS)
    ctx.store.put("clean", "dispute_routes", ROUTES)
    ctx.store.put("kpi", "filing_audit", [
        {"deduction_id": r["deduction_id"], "performed": performed and r["route"] != "none"} for r in ROUTES
    ])  # fmt: skip
    if events is not None:
        ctx.store.put("clean", "dispute_outcomes", events)
    return ctx


def test_dry_run_plans_but_files_and_recovers_nothing(make_ctx: CtxFactory, tmp_path: Path) -> None:
    out = run(OutcomeInput(), OutcomeSettings(), ctx_with(make_ctx, tmp_path, performed=False))
    a = out.output.amounts_inr
    assert a["claimed"] == Decimal(450000) and a["disputable"] == Decimal(350000)
    assert a["eligible"] == Decimal(100000)
    assert a["filed"] == a["disputed"] == a["settled"] == a["recovered"] == Decimal(0)
    assert out.output.by_status == {"eligible_planned": 1, "none": 1, "queued_for_analyst": 1}


def test_filed_is_not_recovered(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = ctx_with(make_ctx, tmp_path, performed=True)
    out = run(OutcomeInput(), OutcomeSettings(), ctx)
    assert out.output.amounts_inr["filed"] == Decimal(100000)
    assert out.output.amounts_inr["recovered"] == Decimal(0)
    assert "Filed is not recovered" in out.output.note
    ledger = {r["deduction_id"]: r for r in ctx.store.get("kpi", "dispute_ledger")}
    assert ledger["D1"]["status"] == "filed" and ledger["D1"]["recovered_inr"] == "0"
    summary = {r["bucket"]: r["amount_inr"] for r in ctx.store.get("kpi", "outcome_summary")}
    assert summary["recovered"] == "0" and "not recovered" in summary["note"]


def test_recovery_only_from_events_on_filed_disputes(make_ctx: CtxFactory, tmp_path: Path) -> None:
    events = [
        {"deduction_id": "D1", "status": "recovered", "amount_inr": "60000"},
        {"deduction_id": "D3", "status": "recovered", "amount_inr": "50000"},  # never filed: ignored
        {"deduction_id": "D1", "status": "refunded?", "amount_inr": "1"},  # unknown status: ignored
    ]
    ctx = ctx_with(make_ctx, tmp_path, performed=True, events=events)
    out = run(OutcomeInput(), OutcomeSettings(), ctx)
    assert out.output.amounts_inr["recovered"] == Decimal(60000)
    assert (out.output.outcome_events, out.output.ignored_events) == (1, 2)
    assert out.output.by_status["recovered"] == 1 and len(out.record.errors) == 2


def test_missing_tables_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    out = run(OutcomeInput(), OutcomeSettings(), make_ctx(tmp_path / "e"))
    assert out.output.complete is False and out.output.deductions == 0
