"""make eval: run every stage dry, write research/results.json, score it when _key/ is present.

Usage: python -m research.eval DATA_DIR [--out research/results.json] [--scorecard research/scorecard.md]

Scoring follows the Statement 3 p4 pass tests with their fixed denominators (never eligible-only):
1. exact agreement set on deductions that have an agreement (585 of 600 on statement data);
2. correct finding + reason + amount within 1% on the invalid/partial deductions (120);
3. correct auto filing over all invalid/partial deductions (expected: auto_filed at or under the limit,
   analyst over it);
4. valid deductions auto-filed (must be 0);
5. every auto filing cites existing supporting evidence. Ids are checked against the files in DATA_DIR,
   read here independently of the blocks.
Only this module reads the answer key (contract.scoring); the run itself cannot (the data store refuses).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

from contract.scoring import answer_key_present, load_answer_key, ratio, same_set, within_pct
from usecase.env import load_env, resolve_provider
from usecase.pipeline import PipelineRun, run_pipeline
from usecase.results import build_results

ID_COLUMNS = {"deductions": "deduction_id", "visits": "visit_id", "stores": "store_id"}
MINIMUMS = {"agreement_set": 0.90, "finding_reason_amount": 0.85, "auto_filing": 0.60}


def source_ids(data_dir: Path) -> dict[str, set[str]]:
    """Ids that exist in the prescribed files, read straight from DATA_DIR (not from the run)."""
    ids: dict[str, set[str]] = {}
    for source, column in ID_COLUMNS.items():
        path = data_dir / f"{source}.csv"
        if path.is_file():
            with path.open(encoding="utf-8-sig", newline="") as fh:
                ids[source] = {row[column] for row in csv.DictReader(fh) if row.get(column)}
        else:
            ids[source] = set()
    ids["agreements"] = {p.stem for p in (data_dir / "agreements").glob("*.md")}
    return ids


def score(results: dict[str, Any], key: dict[str, Any], data_dir: Path, limit: Decimal) -> dict[str, Any]:
    ours: dict[str, dict[str, Any]] = {str(r["deduction_id"]): r for r in results["records"]["deductions"]}
    expected = {str(r["deduction_id"]): r for r in key["records"]["deductions"]}
    missing = sorted(set(expected) - set(ours))
    with_agreement = [d for d, r in expected.items() if r["agreement_ids"]]
    open_cases = [d for d, r in expected.items() if r["finding"] in ("invalid", "partial")]
    valid = [d for d, r in expected.items() if r["finding"] == "valid"]

    def got(did: str) -> dict[str, Any]:
        return ours.get(did, {"agreement_ids": [], "finding": None, "reason": "", "route": "analyst"})

    agreement_ok = [
        d for d in with_agreement if same_set(got(d)["agreement_ids"], expected[d]["agreement_ids"])
    ]
    fra_ok = [
        d for d in open_cases
        if got(d)["finding"] == expected[d]["finding"] and got(d)["reason"] == expected[d]["reason"]
        and within_pct(got(d).get("disputable_amount"), expected[d]["disputable_amount"], 1.0)
    ]  # fmt: skip

    def expected_route(did: str) -> str:
        return "auto_filed" if Decimal(str(expected[did]["disputable_amount"])) <= limit else "analyst"

    filing_ok = [d for d in open_cases if got(d)["route"] == expected_route(d)]
    valid_filed = [d for d in valid if got(d)["route"] == "auto_filed"]
    exists = source_ids(data_dir)
    filed = [r for r in ours.values() if r["route"] == "auto_filed"]

    def unsupported_filing(r: dict[str, Any]) -> bool:
        cited = {(str(e["source"]), str(e["id"])) for e in r["evidence"]}
        if not cited or any(i not in exists.get(s, set()) for s, i in cited):
            return True
        return any(("agreements", a) not in cited for a in r["agreement_ids"])

    unsupported = sorted(r["deduction_id"] for r in filed if unsupported_filing(r))
    routes: dict[str, int] = {}
    for r in ours.values():
        routes[r["route"]] = routes.get(r["route"], 0) + 1
    lines = {
        "agreement_set": (len(agreement_ok), len(with_agreement)),
        "finding_reason_amount": (len(fra_ok), len(open_cases)),
        "auto_filing": (len(filing_ok), len(open_cases)),
        "valid_auto_filed": (len(valid_filed), len(valid)),
        "auto_filings_with_existing_evidence": (len(filed) - len(unsupported), len(filed)),
    }
    passed = {
        "agreement_set": ratio(*lines["agreement_set"]) >= MINIMUMS["agreement_set"],
        "finding_reason_amount": ratio(*lines["finding_reason_amount"]) >= MINIMUMS["finding_reason_amount"],
        "auto_filing": ratio(*lines["auto_filing"]) >= MINIMUMS["auto_filing"],
        "valid_auto_filed": len(valid_filed) == 0,
        "auto_filings_with_existing_evidence": not unsupported,
    }
    return {
        "seed": key.get("seed"),
        "records_expected": len(expected),
        "records_written": len(ours),
        "missing_records": missing,
        "lines": lines,
        "passed": passed,
        "all_passed": all(passed.values()) and not missing,
        "routes": dict(sorted(routes.items())),
        "misses": {
            "agreement_set": sorted(set(with_agreement) - set(agreement_ok)),
            "finding_reason_amount": sorted(set(open_cases) - set(fra_ok)),
            "auto_filing": sorted(set(open_cases) - set(filing_ok)),
            "valid_auto_filed": sorted(valid_filed),
            "unsupported_auto_filings": unsupported,
        },
    }


def _cost_line(run: PipelineRun) -> str:
    config = getattr(run.ctx.model, "config", None)
    if run.model_calls == 0:
        return "Cost: 0 (no model calls were made)."
    if config is not None and config.prices_verified:
        return f"Cost: USD {run.cost_usd} (from configured prices per 1M tokens)."
    return "Cost: unknown (model prices not configured in .env; tokens are measured)."


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * ratio(n, d):.1f}%)" if d else f"{n}/0 (n/a)"


def agent_summary(run: PipelineRun) -> dict[str, Any]:
    """Run summary of the agent stage (spec 05 AG-R9.1), built from kpi.agent_trace: one row per case."""
    store = run.ctx.store
    traces: list[dict[str, Any]] = store.get("kpi", "agent_trace") if store.has("kpi", "agent_trace") else []
    stage = run.results.get("investigate_evidence")
    stops: dict[str, int] = {}
    for t in traces:
        stops[str(t.get("stop_reason"))] = stops.get(str(t.get("stop_reason")), 0) + 1
    latencies = sorted(float(t.get("latency_s") or 0.0) for t in traces)
    costs = [t.get("cost_usd") for t in traces]
    return {
        "cases_investigated": len(traces),
        "model_calls": stage.record.model_calls if stage else 0,
        "input_tokens": sum(int(t.get("input_tokens") or 0) for t in traces),
        "output_tokens": sum(int(t.get("output_tokens") or 0) for t in traces),
        "latency_s_total": round(sum(latencies), 3),
        "latency_s_max": latencies[-1] if latencies else 0.0,
        "tool_calls": sum(len(t.get("tool_calls") or []) for t in traces),
        "tool_failures": sum(len(t.get("tool_failures") or []) for t in traces),
        "denied_calls": sum(len(t.get("denied") or []) for t in traces),
        "repairs": sum(int(t.get("repairs") or 0) for t in traces),
        "stop_reasons": dict(sorted(stops.items())),
        # None in any case means prices were not verified, so the total is unknown, never a guess.
        "cost_usd": "unknown"
        if any(c is None for c in costs)
        else round(sum(float(c) for c in costs if c is not None), 6),
    }


def buckets(run: PipelineRun) -> dict[str, str]:
    store = run.ctx.store
    rows = store.get("kpi", "outcome_summary") if store.has("kpi", "outcome_summary") else []
    return {str(r["bucket"]): str(r["amount_inr"]) for r in rows}


def scorecard(data_dir: Path, results: dict[str, Any], s: dict[str, Any] | None, run: PipelineRun) -> str:
    out = [
        "# ShelfGuard scorecard",
        "",
        f"DATA_DIR `{data_dir}`, seed {s['seed'] if s else 'unknown'}, dry run, "
        f"model `{run.ctx.model.name}`.",
        f"Measured: runtime {results['runtime_s']} s, model calls {results['model_calls']}, "
        f"complete {results['complete']}, errors {len(results['errors'])}.",
        f"Tokens: {sum(r.record.input_tokens for r in run.results.values())} in, "
        f"{sum(r.record.output_tokens for r in run.results.values())} out.",
        _cost_line(run),
        "",
    ]
    if s is None:
        out += ["No `_key/answer_key.json` in DATA_DIR: results written, scoring skipped.", ""]
    else:
        names = {
            "agreement_set": "Exact agreement set (deductions with an agreement), minimum 90%",
            "finding_reason_amount": "Finding + reason + amount within 1% (invalid/partial), minimum 85%",
            "auto_filing": "Correct auto filing (all invalid/partial), minimum 60%",
            "valid_auto_filed": "Valid deductions auto-filed, must be 0",
            "auto_filings_with_existing_evidence": "Auto filings citing existing evidence, must be 100%",
        }
        out += ["| Pass test | Measured | Pass |", "|---|---|---|"]
        for line, label in names.items():
            n, d = s["lines"][line]
            shown = f"{n} of {d}" if line == "valid_auto_filed" else _pct(n, d)
            out.append(f"| {label} | {shown} | {'yes' if s['passed'][line] else 'NO'} |")
        out += ["", f"Records {s['records_written']} of {s['records_expected']}; routes {s['routes']}.", ""]
        for name, ids in s["misses"].items():
            if ids:
                more = " ..." if len(ids) > 20 else ""
                out.append(f"- misses `{name}` ({len(ids)}): {', '.join(ids[:20])}{more}")
        out.append("")
    a = agent_summary(run)
    out += ["## Tracing", "", "| Stage | Seconds |", "|---|---|"]
    out += [f"| {name} | {secs} |" for name, secs in run.timings.items()]
    out += [
        "",
        f"Agent: {a['cases_investigated']} cases, {a['model_calls']} model calls, "
        f"{a['input_tokens']} in / {a['output_tokens']} out tokens, latency {a['latency_s_total']} s "
        f"(max {a['latency_s_max']} s per case), {a['tool_calls']} tool calls, "
        f"{a['tool_failures']} tool failures, {a['denied_calls']} denied, {a['repairs']} repairs, "
        f"cost {a['cost_usd'] if a['cases_investigated'] else 0}.",
        f"Stop reasons: {a['stop_reasons'] or 'none (no case reached the agent)'}.",
        "",
    ]
    out += ["## Amounts (INR, dry run)", "", "| Bucket | Amount |", "|---|---|"]
    for bucket, amount in buckets(run).items():
        if bucket != "note":
            out.append(f"| {bucket} | {amount} |")
    out += [
        "",
        "Eligible is what would be filed automatically. In a dry run nothing is filed, so filed, disputed,",
        "settled and recovered are 0. Filing a dispute is not a recovery.",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="research.eval")
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--out", type=Path, default=Path("research/results.json"))
    parser.add_argument("--scorecard", type=Path, default=Path("research/scorecard.md"))
    parser.add_argument("--provider", default=None, help="azure | bedrock | '' (offline); default from .env")
    parser.add_argument(
        "--max-agent-cases", type=int, default=None, help="cap on cases the agent investigates"
    )
    args = parser.parse_args(argv)
    if not args.data_dir.is_dir():
        print(f"DATA_DIR not found: {args.data_dir}", file=sys.stderr)
        return 2
    env = load_env()
    provider = resolve_provider(args.provider, env)
    budgets = {"max_cases": args.max_agent_cases} if args.max_agent_cases is not None else None
    run = run_pipeline(args.data_dir, dry_run=True, provider=provider, env=env, agent_budgets=budgets)
    print(f"model: {run.ctx.model.name}")
    results = build_results(run)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s = None
    if answer_key_present(args.data_dir):
        s = score(results, load_answer_key(args.data_dir), args.data_dir, run.auto_file_limit_inr)
    args.scorecard.write_text(scorecard(args.data_dir, results, s, run), encoding="utf-8")
    count = len(results["records"]["deductions"])
    print(f"results: {count} records -> {args.out}; complete={results['complete']}")
    if s is not None:
        for line, (n, d) in s["lines"].items():
            print(f"  {line}: {n}/{d} pass={s['passed'][line]}")
    else:
        print("  no _key/answer_key.json: scoring skipped")
    print(f"  outbox writes performed: {outbox_writes(run)} (dry run)")
    return 0


def outbox_writes(run: PipelineRun) -> int:
    """Outbox writes actually performed during the run (0 in a dry run)."""
    return sum(
        w.performed for r in run.results.values() for w in r.record.writes if w.target.startswith("outbox:")
    )


if __name__ == "__main__":
    raise SystemExit(main())
