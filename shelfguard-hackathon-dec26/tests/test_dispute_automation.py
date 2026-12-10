"""Spec 06 end to end: the runner over a whole DATA_DIR, results.json in the exact shape, dry run writes
nothing, live runs are idempotent, a failing stage keeps earlier outputs, and the pass-test scoring."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

import usecase.pipeline as pipeline
from research.eval import main as eval_main
from research.eval import outbox_writes, score
from usecase.demo import main as demo_main
from usecase.pipeline import run_pipeline
from usecase.results import RECORD_KEYS, build_results

ENVELOPE = {"statement", "records", "cost_usd", "runtime_s", "model_calls", "complete", "errors"}
FINDINGS = {"valid", "invalid", "partial", "no_agreement", "insufficient_evidence"}


def deduction_ids(data_dir: Path) -> set[str]:
    with (data_dir / "deductions.csv").open(encoding="utf-8-sig", newline="") as fh:
        return {row["deduction_id"] for row in csv.DictReader(fh)}


@pytest.mark.parametrize("fixture", ["s3_small_dir", "judge_style_dir"])
def test_results_have_the_exact_shape_for_every_deduction(
    fixture: str, request: pytest.FixtureRequest, tmp_path: Path
) -> None:
    data_dir: Path = request.getfixturevalue(fixture)
    run = run_pipeline(data_dir, dry_run=True, outbox_dir=tmp_path / "outbox")
    results = build_results(run)
    assert set(results) == ENVELOPE and results["statement"] == 3
    records = results["records"]["deductions"]
    assert {r["deduction_id"] for r in records} == deduction_ids(data_dir)
    for r in records:
        assert tuple(r) == RECORD_KEYS
        assert r["route"] in ("auto_filed", "analyst", "none")
        if r["finding"] is None:  # undecidable (s3_small D0009: amount "abc"): analyst, error listed
            assert r["route"] == "analyst"
            assert any(e.startswith(f"{r['deduction_id']}: no finding") for e in results["errors"])
            continue
        assert r["finding"] in FINDINGS
        assert isinstance(r["disputable_amount"], int | float) and isinstance(r["agreement_ids"], list)
        assert all(set(e) == {"source", "id", "quote"} for e in r["evidence"])
        assert all(e["source"] in ("deductions", "visits", "stores", "agreements") for e in r["evidence"])
        if r["finding"] == "valid":
            assert r["route"] == "none" and r["reason"] == "" and r["disputable_amount"] == 0
        if r["finding"] in ("no_agreement", "insufficient_evidence"):
            assert r["route"] == "analyst"
        if r["route"] == "auto_filed":
            assert r["finding"] in ("invalid", "partial")
            assert 0 < Decimal(str(r["disputable_amount"])) <= Decimal(200000)
    json.dumps(results)  # serialisable as is
    assert results["model_calls"] == 0 and results["cost_usd"] == 0


def test_dry_run_writes_nothing_to_the_outbox(s3_small_dir: Path, tmp_path: Path) -> None:
    run = run_pipeline(s3_small_dir, dry_run=True, outbox_dir=tmp_path / "outbox")
    assert not (tmp_path / "outbox").exists() and outbox_writes(run) == 0
    audit = run.ctx.store.get("kpi", "filing_audit")
    assert audit and all(a["dry_run"] and not a["performed"] for a in audit)
    summary = {r["bucket"]: r["amount_inr"] for r in run.ctx.store.get("kpi", "outcome_summary")}
    assert summary["filed"] == summary["recovered"] == "0"


def test_live_run_is_local_and_idempotent(s3_small_dir: Path, tmp_path: Path) -> None:
    first = run_pipeline(s3_small_dir, dry_run=False, outbox_dir=tmp_path / "outbox")
    written = first.ctx.outbox.written()
    filed = [r for r in build_results(first)["records"]["deductions"] if r["route"] != "none"]
    assert len(written) == len(filed)
    assert all(w.startswith(("disputes/", "analyst_queue/")) for w in written)
    again = run_pipeline(s3_small_dir, dry_run=False, outbox_dir=tmp_path / "outbox")
    assert again.ctx.outbox.written() == written
    assert again.results["file_disputes"].output.conflicts == 0


def test_a_failing_stage_keeps_earlier_outputs(
    s3_small_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(pipeline, "verify", broken)
    results = build_results(run_pipeline(s3_small_dir, dry_run=True, outbox_dir=tmp_path / "outbox"))
    assert results["complete"] is False
    assert any(e.startswith("verify_evidence: RuntimeError") for e in results["errors"])
    records = results["records"]["deductions"]
    assert {r["deduction_id"] for r in records} == deduction_ids(s3_small_dir)
    assert not any(r["route"] == "auto_filed" for r in records)  # no evidence check, no automatic filing


def test_eval_without_a_key_writes_results_and_skips_scoring(
    s3_small_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out, card = tmp_path / "results.json", tmp_path / "scorecard.md"
    assert eval_main([str(s3_small_dir), "--out", str(out), "--scorecard", str(card)]) == 0
    assert len(json.loads(out.read_text(encoding="utf-8"))["records"]["deductions"]) == len(
        deduction_ids(s3_small_dir)
    )
    assert "scoring skipped" in card.read_text(encoding="utf-8")
    assert "Filing a dispute is not a recovery" in card.read_text(encoding="utf-8")
    assert "scoring skipped" in capsys.readouterr().out


def test_demo_prints_a_dry_run_summary(s3_small_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert demo_main([str(s3_small_dir)]) == 0
    text = capsys.readouterr().out
    assert "dry run" in text and "0 performed" in text and "routes:" in text


def rec(did: str, finding: str, amount: int, route: str, ids: list[str], reason: str = "") -> dict[str, Any]:
    evidence = [{"source": "deductions", "id": did, "quote": None}]
    evidence += [{"source": "agreements", "id": a, "quote": None} for a in ids]
    return {"deduction_id": did, "agreement_ids": ids, "finding": finding, "reason": reason,
            "disputable_amount": amount, "route": route, "evidence": evidence}  # fmt: skip


def test_scoring_uses_the_fixed_denominators(tmp_path: Path) -> None:
    data = tmp_path / "d"
    (data / "agreements").mkdir(parents=True)
    (data / "agreements" / "A1.md").write_text("A1", encoding="utf-8")
    (data / "deductions.csv").write_text("deduction_id\nD1\nD2\nD3\nD4\nD5\n", encoding="utf-8")
    key = {"seed": 7, "records": {"deductions": [
        {"deduction_id": "D1", "agreement_ids": ["A1"], "finding": "invalid", "reason": "wrong_stores",
         "disputable_amount": 100000},
        {"deduction_id": "D2", "agreement_ids": ["A1"], "finding": "partial", "reason": "over_fee",
         "disputable_amount": 250000},
        {"deduction_id": "D3", "agreement_ids": ["A1"], "finding": "valid", "reason": "",
         "disputable_amount": 0},
        {"deduction_id": "D4", "agreement_ids": [], "finding": "no_agreement", "reason": "",
         "disputable_amount": 0},
        {"deduction_id": "D5", "agreement_ids": ["A1"], "finding": "invalid", "reason": "duplicate",
         "disputable_amount": 50000},
    ]}}  # fmt: skip
    ours = {"records": {"deductions": [
        rec("D1", "invalid", 100500, "auto_filed", ["A1"], "wrong_stores"),  # within 1%
        rec("D2", "partial", 250000, "analyst", ["A1"], "over_fee"),  # over the limit: analyst is correct
        rec("D3", "valid", 0, "auto_filed", ["A1"]),  # a valid deduction filed: must be counted
        rec("D4", "no_agreement", 0, "analyst", []),
        rec("D5", "invalid", 50000, "analyst", ["A9"], "duplicate"),  # wrong agreement, not filed
    ]}}  # fmt: skip
    s = score(ours, key, data, Decimal(200000))
    assert s["lines"]["agreement_set"] == (3, 4)
    assert s["lines"]["finding_reason_amount"] == (3, 3)
    assert s["lines"]["auto_filing"] == (2, 3)
    assert s["lines"]["valid_auto_filed"] == (1, 1) and s["passed"]["valid_auto_filed"] is False
    assert s["lines"]["auto_filings_with_existing_evidence"] == (2, 2)
    assert s["misses"]["auto_filing"] == ["D5"] and not s["all_passed"]
