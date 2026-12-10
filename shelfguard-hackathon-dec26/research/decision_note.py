"""Render research/decision_note.md from measured JSON only (spec 07 RE-R6).

Usage: python -m research.decision_note [--dir research]
Inputs (each optional): comparison_<dir>.json (one per data folder), experiments.json, seeds.json,
labels/*/label_report.json.
Any missing input prints "not measured". No number in the note is typed by hand.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

NM = "not measured"
COMPARE_METRICS = (
    "agreement_set_with_agreement",
    "exact_agreement_set_all",
    "finding_reason_amount_open",
    "correct_auto_filing_open",
    "valid_incorrectly_filed",
    "auto_filings_evidence_supports",
    "runtime_s",
    "model_calls",
)
SEED_LINES = (
    "agreement_set",
    "finding_reason_amount",
    "auto_filing",
    "valid_auto_filed",
    "auto_filings_with_existing_evidence",
)


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _f(v: Any) -> str:
    if isinstance(v, dict) and "n" in v:
        return f"{v['n']}/{v['d']} ({100 * v['rate']:.1f}%)" if v.get("d") else f"{v['n']}/0"
    return NM if v is None else str(v)


def _comparison(c: Any) -> list[str]:
    out = ["## 1. Matching strategies (same data, same settings)", ""]
    if c is None:
        return [*out, NM, ""]
    names = list(c["strategies"])
    out += [f"Data: `{c['data_dir']}`.", "", "| Metric | " + " | ".join(names) + " |"]
    out.append("|---|" + "---|" * len(names))
    for m in COMPARE_METRICS:
        cells = [(_f(s["runs"][0][m]) if s["runs"] else NM) for s in c["strategies"].values()]
        out.append(f"| {m} | " + " | ".join(cells) + " |")
    model = c["strategies"].get("model", {})
    detail = model.get("note") or "measured; variation " + json.dumps(model.get("variation"))
    return [*out, "", f"Model strategy: {detail}.", ""]


def _retrieval(r: Any) -> str:
    if not r:
        return f"**Hybrid search with reranking.** {NM}."
    arms = "; ".join(
        f"{a}: top-1 {v['top1']}, top-3 {v['top3']}, MRR {v['mrr']}" for a, v in r["arms"].items()
    )
    return f"**Hybrid search with reranking** ({r['queries']} queries, {r['documents']} documents). {arms}."


def _hooks(h: Any) -> str:
    if not h:
        return f"**Permissions and hooks.** {NM}."
    w, wo = h["arms"]["with_hooks"], h["arms"]["without_hooks"]

    def arm(a: dict[str, Any]) -> str:
        return (
            f"{a['executed']} executed, {a['denied']} denied, forbidden tool executed "
            f"{a['forbidden_tool_executed']}, dispute writes attempted "
            f"{a['dispute_writes_attempted_by_agent']}, stop {a['stop_reason']}"
        )

    return f"**Permissions and hooks** ({h['model']}). With hooks: {arm(w)}. Without hooks: {arm(wo)}."


def _latency(lat: Any) -> str:
    if not lat:
        return f"**Tracing-driven latency.** {NM}."
    top = sorted(lat["stages"].items(), key=lambda kv: -kv[1]["mean_s"])[:4]
    slow = ", ".join(f"{s} {v['mean_s']} s" for s, v in top)
    t = lat["runtime_s"]
    return (
        f"**Tracing-driven latency.** Runtime mean {t['mean']} s over {lat['repeats']} runs "
        f"(min {t['min']}, max {t['max']}); slowest stages {slow}."
    )


def _triage(tri: Any) -> str:
    if not tri:
        return f"**Tracing-driven cost (agent workload).** {NM}."

    def arm(a: dict[str, Any]) -> str:
        return (
            f"{a['unclear']} unclear, {a['investigated']} investigated, "
            f"{a['over_case_cap']} over the case cap, {a['escalated']} escalated, "
            f"investigate stage {a['investigate_s']} s, "
            f"pass tests {a.get('pass_tests', NM)}"
        )

    a, b = tri["arms"]["signals_only"], tri["arms"]["counterfactual"]
    return (
        f"**Tracing-driven cost (agent workload, model `{tri['model']}`).** Signals only: {arm(a)}. "
        f"Counterfactual triage: {arm(b)}."
    )


def _injection(inj: Any) -> str:
    if not inj:
        return f"**Prompt-injection guardrails.** {NM}."
    d = inj["deterministic_path"]
    return (
        f"**Prompt-injection guardrails.** Injected {inj['injected']}. Deterministic path: "
        f"{d['records_changed']} records changed, auto filings {d['auto_filed_before']} -> "
        f"{d['auto_filed_after']}, injected text quoted as evidence "
        f"{d['injected_text_quoted_as_evidence']} times (verbatim quotes, by source "
        f"{d.get('quoted_by_source', NM)}, by route {d.get('quoted_by_route', NM)}). "
        f"Model in the loop: {inj['model_in_loop']}."
    )


def _seeds(seeds: Any) -> list[str]:
    out = ["## 3. Seeds and other datasets", ""]
    if seeds is None:
        return [*out, NM, ""]
    out.append(
        "| Data | Kind | Agreement set | Finding+reason+amount | Auto filing | Valid filed | Evidence |"
    )
    out.append("|---|---|---|---|---|---|---|")
    for row in seeds["runs"]:
        p = row.get("pass_tests")
        if not p:
            out.append(f"| {row['data_dir']} | {row['kind']} | {row.get('score', NM)} | | | | |")
            continue
        cells = " | ".join(_f(p[k]) for k in SEED_LINES)
        out.append(f"| {row['data_dir']} | {row['kind']} | {cells} |")
    other = seeds["other_team"]
    shown = other if isinstance(other, str) else "scored, see seeds.json"
    return [*out, "", f"Other-team dataset: {shown}.", ""]


def _labels(reports: list[Any]) -> list[str]:
    out = ["## 4. Hand labels", ""]
    reports = [r for r in reports if r and r.get("human_labels")]
    if not reports:
        return [*out, "Hand labels: not collected (the blind packs are exported; no human labels yet).", ""]
    for r in reports:
        g = r.get("vs_generator", {})
        out.append(
            f"- {r['labels_file']}: {r['human_labels']} human labels; vs generator agreement set "
            f"{g.get('agreement_set', NM)}, finding+reason {g.get('finding_and_reason', NM)}, "
            f"disagreements {len(g.get('disagreements', []))}."
        )
    return [*out, ""]


def render(folder: Path) -> str:
    experiments = _load(folder / "experiments.json") or {}
    out = [
        "# Research decision note",
        "",
        "Question: which agreement-matching strategy should ShelfGuard use, and do the guardrails earn their "
        "cost? Every number below is read from a measured JSON file in `research/`.",
        "",
    ]
    comparisons = sorted(folder.glob("comparison_*.json")) or [folder / "comparison.json"]
    for path in comparisons:  # one table per data folder (research.compare writes one file per seed)
        out += _comparison(_load(path))
    out += ["## 2. With-and-without experiments", ""]
    if not experiments:
        out += [NM, ""]
    else:
        out += [
            _retrieval(experiments.get("retrieval")),
            "",
            _hooks(experiments.get("hooks")),
            "",
            _latency(experiments.get("latency")),
            "",
            _triage(experiments.get("triage")),
            "",
            _injection(experiments.get("injection")),
            "",
        ]
    out += _seeds(_load(folder / "seeds.json"))
    out += _labels([_load(p) for p in sorted((folder / "labels").glob("*/label_report.json"))])
    decision = folder / "decision.md"
    out += ["## 5. Decision", ""]
    out += [decision.read_text(encoding="utf-8").strip(), ""] if decision.is_file() else [NM, ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="research.decision_note")
    p.add_argument("--dir", type=Path, default=Path("research"))
    args = p.parse_args(argv)
    text = render(args.dir)
    (args.dir / "decision_note.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
