"""Fair comparison of the three matching strategies on the same DATA_DIR (spec 07 RE-R1).

Usage: python -m research.compare DATA_DIR [--provider NAME] [--repeats 3]
       [--out research/comparison_<dir>.json]

Every run uses identical data and settings; only MatchSettings.strategy changes. All runs are dry. The
model strategy needs a provider: without one it is reported as "not measured" (the offline fallback is
the exact path, so reporting it as a model result would be fabricated). Deterministic strategies run once.
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any, Literal

from contract.model import load_model
from contract.scoring import answer_key_present, load_answer_key
from research.metrics import full_metrics
from usecase.env import load_env, resolve_provider
from usecase.pipeline import run_pipeline
from usecase.results import build_results

Strategy = Literal["exact", "fuzzy", "model"]
HEADLINE = (
    "exact_agreement_set_all",
    "agreement_set_with_agreement",
    "finding_and_reason_all",
    "finding_reason_amount_open",
    "disputable_amount_open_within_1pct",
    "correct_auto_filing_open",
    "valid_incorrectly_filed",
    "auto_filings_evidence_exists",
    "auto_filings_evidence_supports",
)


def one_run(
    data_dir: Path, strategy: Strategy, provider: str | None, env: dict[str, str] | None = None
) -> dict[str, Any]:
    # The agent stays offline in every arm so only the matching strategy differs between runs.
    run = run_pipeline(data_dir, dry_run=True, provider=provider, env=env, match_strategy=strategy,
                       agent_budgets={"max_cases": 0})  # fmt: skip
    results = build_results(run)
    return full_metrics(results, load_answer_key(data_dir), data_dir, run)


def variation(runs: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in HEADLINE:
        rates = [r[name]["rate"] for r in runs if r[name]["rate"] is not None]
        if rates:
            out[name] = {"mean": round(statistics.mean(rates), 4), "min": min(rates), "max": max(rates)}
    return out


def compare(
    data_dir: Path, provider: str | None, repeats: int, env: dict[str, str] | None = None
) -> dict[str, Any]:
    report: dict[str, Any] = {"data_dir": str(data_dir), "provider": provider or "none", "strategies": {}}
    deterministic: tuple[Strategy, ...] = ("exact", "fuzzy")
    for strategy in deterministic:
        runs = [one_run(data_dir, strategy, None)]
        report["strategies"][strategy] = {"runs": runs, "repeats": 1, "note": "deterministic: one run"}
    ready = bool(provider) and bool(getattr(load_model(provider, env), "ready", False))
    if ready:
        runs = [one_run(data_dir, "model", provider, env) for _ in range(repeats)]
        report["strategies"]["model"] = {"runs": runs, "repeats": repeats, "variation": variation(runs)}
    else:
        report["strategies"]["model"] = {
            "runs": [],
            "repeats": 0,
            "note": "not measured: no model provider configured (and no go-ahead for paid calls)",
        }
    return report


def table(report: dict[str, Any]) -> str:
    names = list(report["strategies"])
    lines = [
        f"## Matching strategies on `{report['data_dir']}`",
        "",
        "| Metric | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(names),
    ]
    for metric in (*HEADLINE, "runtime_s", "model_calls", "input_tokens", "output_tokens", "cost_usd"):
        cells = []
        for s in names:
            runs = report["strategies"][s]["runs"]
            if not runs:
                cells.append("not measured")
                continue
            v = runs[0][metric]
            if isinstance(v, dict) and v["d"]:
                cells.append(f"{v['n']}/{v['d']} ({100 * v['rate']:.1f}%)")
            else:
                cells.append(str(v))
        lines.append(f"| {metric} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def default_out(data_dir: Path) -> Path:
    """One file per data folder, so comparing seeds 1 to 3 never overwrites an earlier seed."""
    return Path("research") / f"comparison_{data_dir.resolve().name}.json"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="research.compare")
    p.add_argument("data_dir", type=Path)
    p.add_argument("--provider", default=None, help="azure | bedrock | '' (offline); default from .env")
    p.add_argument("--repeats", type=int, default=3, choices=[2, 3])
    p.add_argument(
        "--out", type=Path, default=None, help="default: research/comparison_<data folder name>.json"
    )
    args = p.parse_args(argv)
    if not answer_key_present(args.data_dir):
        print("no _key/answer_key.json: the comparison needs the key (results are still made by make eval)")
        return 2
    env = load_env()
    report = compare(args.data_dir, resolve_provider(args.provider, env), args.repeats, env)
    out = args.out or default_out(args.data_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    out.with_suffix(".md").write_text(table(report), encoding="utf-8")
    print(table(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
