"""Score several DATA_DIRs with the same command (spec 07 RE-R4): development seeds, fresh seeds and,
when it arrives, the other team's dataset.

Usage: python -m research.seeds DIR [DIR ...] [--fresh DIR ...] [--out research/seeds.json]
A DIR without `_key/` is run and listed as "no key: not scored".
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from contract.scoring import answer_key_present, load_answer_key
from research.metrics import full_metrics
from usecase.pipeline import run_pipeline
from usecase.results import build_results

OTHER_TEAM = "not measured: the mentor-provided other-team dataset has not been received"


def score_dir(data_dir: Path, kind: str) -> dict[str, Any]:
    run = run_pipeline(data_dir, dry_run=True, outbox_dir=Path("/tmp/seeds_outbox") / data_dir.name)
    results = build_results(run)
    row: dict[str, Any] = {
        "data_dir": str(data_dir),
        "kind": kind,
        "records": len(results["records"]["deductions"]),
        "complete": results["complete"],
        "runtime_s": results["runtime_s"],
    }
    if answer_key_present(data_dir):
        m = full_metrics(results, load_answer_key(data_dir), data_dir, run)
        row.update({"pass_tests": m["pass_tests"], "passed": m["passed"], "misses": m["misses"]})
    else:
        row["score"] = "no key: not scored"
    return row


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="research.seeds")
    p.add_argument("dirs", type=Path, nargs="*")
    p.add_argument("--fresh", type=Path, nargs="*", default=[])
    p.add_argument("--other-team", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("research/seeds.json"))
    args = p.parse_args(argv)
    rows = [score_dir(d, "development") for d in args.dirs] + [score_dir(d, "fresh") for d in args.fresh]
    other: Any = score_dir(args.other_team, "other_team") if args.other_team else OTHER_TEAM
    report = {"runs": rows, "other_team": other}
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for r in rows:
        lines = {k: f"{v['n']}/{v['d']}" for k, v in r.get("pass_tests", {}).items()}
        print(
            r["data_dir"],
            r["kind"],
            r.get("score") or lines,
            "all passed" if all(r.get("passed", {0: 0}).values()) else "",
        )
    print("other team:", other if isinstance(other, str) else "scored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
