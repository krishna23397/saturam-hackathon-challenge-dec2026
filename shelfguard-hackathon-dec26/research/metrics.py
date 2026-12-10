"""All research metrics in one place (spec 07 D7-1). Pass-test lines come from `research.eval.score`;
this adds the extra groups RE-R1 asks for, with explicit numerators and denominators."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from contract.scoring import within_pct
from research.eval import agent_summary, score
from usecase.pipeline import PipelineRun


def frac(n: int, d: int) -> dict[str, Any]:
    return {"n": n, "d": d, "rate": round(n / d, 4) if d else None}


def full_metrics(
    results: dict[str, Any], key: dict[str, Any], data_dir: Path, run: PipelineRun
) -> dict[str, Any]:
    s = score(results, key, data_dir, run.auto_file_limit_inr)
    ours: dict[str, dict[str, Any]] = {str(r["deduction_id"]): r for r in results["records"]["deductions"]}
    truth = {str(r["deduction_id"]): r for r in key["records"]["deductions"]}
    blank: dict[str, Any] = {"agreement_ids": [], "finding": None, "reason": "", "disputable_amount": None}

    def got(did: str) -> dict[str, Any]:
        return ours.get(did, blank)

    exact_all = sum(set(got(d)["agreement_ids"]) == set(r["agreement_ids"]) for d, r in truth.items())
    finding_reason = sum(
        (got(d)["finding"], got(d)["reason"]) == (r["finding"], r["reason"]) for d, r in truth.items()
    )
    open_ids = [d for d, r in truth.items() if r["finding"] in ("invalid", "partial")]

    def amount_ok(did: str) -> bool:
        return within_pct(got(did)["disputable_amount"], truth[did]["disputable_amount"])

    amount_open = sum(amount_ok(d) for d in open_ids)
    amount_all = sum(amount_ok(d) for d in truth)
    store = run.ctx.store
    checks = store.get("clean", "evidence_checks") if store.has("clean", "evidence_checks") else []
    by_check = {str(c["deduction_id"]): c for c in checks}
    filed = [d for d, r in ours.items() if r["route"] == "auto_filed"]
    supported = sum(bool(by_check.get(d, {}).get("supported")) for d in filed)
    exist_n, exist_d = s["lines"]["auto_filings_with_existing_evidence"]
    records = [r.record for r in run.results.values()]
    eligible_amount = sum(
        (Decimal(str(truth[d]["disputable_amount"])) for d in open_ids
         if Decimal(str(truth[d]["disputable_amount"])) <= run.auto_file_limit_inr),
        Decimal(0),
    )  # fmt: skip
    return {
        "pass_tests": {k: frac(*v) for k, v in s["lines"].items()},
        "passed": s["passed"],
        "exact_agreement_set_all": frac(exact_all, len(truth)),
        "agreement_set_with_agreement": frac(*s["lines"]["agreement_set"]),
        "finding_and_reason_all": frac(finding_reason, len(truth)),
        "finding_reason_amount_open": frac(*s["lines"]["finding_reason_amount"]),
        "disputable_amount_open_within_1pct": frac(amount_open, len(open_ids)),
        "disputable_amount_all_within_1pct": frac(amount_all, len(truth)),
        "correct_auto_filing_open": frac(*s["lines"]["auto_filing"]),
        "valid_incorrectly_filed": frac(*s["lines"]["valid_auto_filed"]),
        "auto_filings_evidence_exists": frac(exist_n, exist_d),
        "auto_filings_evidence_supports": frac(supported, len(filed)),
        "expected_eligible_amount_inr": str(eligible_amount),
        "runtime_s": results["runtime_s"],
        "model_calls": sum(r.model_calls for r in records),
        "input_tokens": sum(r.input_tokens for r in records),
        "output_tokens": sum(r.output_tokens for r in records),
        "cost_usd": "unknown (prices not verified)" if any(r.model_calls for r in records) else 0.0,
        "routes": s["routes"],
        "misses": s["misses"],
        "timings_s": dict(run.timings),
        "agent": agent_summary(run),
    }
