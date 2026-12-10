"""make demo: run the whole chain dry over DATA_DIR and print what ShelfGuard would do.

Usage: python -m usecase.demo DATA_DIR

Nothing is written to the outbox and the answer key is never read. Amounts are INR. "Would file" is an
eligible automatic filing, not money recovered.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from usecase.env import load_env, resolve_provider
from usecase.pipeline import PipelineRun, run_pipeline
from usecase.results import build_results


def _first(records: list[dict[str, Any]], route: str) -> dict[str, Any] | None:
    return next((r for r in records if r["route"] == route), None)


def summary(run: PipelineRun, results: dict[str, Any]) -> list[str]:
    records = results["records"]["deductions"]
    routes: dict[str, int] = {}
    findings: dict[str, int] = {}
    for r in records:
        routes[r["route"]] = routes.get(r["route"], 0) + 1
        findings[str(r["finding"])] = findings.get(str(r["finding"]), 0) + 1
    store = run.ctx.store
    amounts = store.get("kpi", "outcome_summary") if store.has("kpi", "outcome_summary") else []
    agent = run.results.get("investigate_evidence")
    lines = [
        f"ShelfGuard demo (dry run) on {run.ctx.run_id}: {len(records)} deductions, "
        f"runtime {run.runtime_s} s",
        f"  findings: {dict(sorted(findings.items()))}",
        f"  routes:   {dict(sorted(routes.items()))} (limit INR {run.auto_file_limit_inr})",
        "  amounts (INR):",
        *(f"    {a['bucket']:<11} {a['amount_inr']}" for a in amounts),
    ]
    if agent is not None:
        out = agent.output
        lines.append(
            f"  agent: {out.unclear} unclear, {out.investigated} investigated, {out.escalated} escalated, "
            f"stop reasons {out.stop_reasons}, model calls {out.model_calls}"
        )
    for route, label in (("auto_filed", "would file automatically"), ("analyst", "analyst exception")):
        r = _first(records, route)
        if r is not None:
            lines.append(f"  example, {label}:")
            lines.append("    " + json.dumps(r, ensure_ascii=False)[:600])
    lines.append(f"  outbox: {len(run.ctx.outbox.planned)} writes planned, 0 performed (dry run)")
    lines.append(f"  complete={results['complete']}, errors={len(results['errors'])}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="usecase.demo")
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--provider", default=None, help="azure | bedrock | '' (offline); default from .env")
    args = parser.parse_args(argv)
    if not args.data_dir.is_dir():
        print(f"DATA_DIR not found: {args.data_dir}", file=sys.stderr)
        return 2
    env = load_env()
    run = run_pipeline(args.data_dir, dry_run=True, provider=resolve_provider(args.provider, env), env=env)
    print("\n".join(summary(run, build_results(run))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
