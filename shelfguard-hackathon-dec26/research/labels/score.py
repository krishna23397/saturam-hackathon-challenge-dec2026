"""Score human labels against the generator's answer key and against ShelfGuard's results.

Usage: python -m research.labels.score LABELS_CSV DATA_DIR [--results research/results.json]

Only rows with a finding, a labeller name and a timestamp count as human labels; incomplete rows are
reported, not guessed. A file containing the marker `generated` in a comment line is refused: labels must
come from people. Disagreements between humans and the generator are listed for the mentor, with the
contradictory notes the labellers flagged.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

from contract.scoring import answer_key_present, load_answer_key, same_set, within_pct

FINDINGS = {"valid", "invalid", "partial", "no_agreement", "insufficient_evidence"}
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}")


class NotHumanLabels(ValueError):
    """The file is not a set of human labels (generated marker, or no labeller and timestamp)."""


def read_labels(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    text = path.read_text(encoding="utf-8-sig")
    if any(line.startswith("#") and "generated" in line.lower() for line in text.splitlines()):
        raise NotHumanLabels(f"{path} is marked as generated; only human labels are accepted")
    rows = list(csv.DictReader(line for line in text.splitlines() if not line.startswith("#")))
    good: list[dict[str, str]] = []
    problems: list[str] = []
    for r in rows:
        did = r.get("deduction_id", "")
        if not (r.get("finding") or "").strip():
            continue  # not labelled yet
        if not (r.get("labeller") or "").strip() or not STAMP.match((r.get("labelled_at") or "").strip()):
            problems.append(f"{did}: missing labeller name or labelled_at timestamp; row ignored")
            continue
        if r["finding"].strip() not in FINDINGS:
            problems.append(f"{did}: unknown finding {r['finding']!r}; row ignored")
            continue
        good.append({k: (v or "").strip() for k, v in r.items()})
    return good, problems


def _ids(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value]
    return [v.strip() for v in str(value or "").split("|") if v.strip()]


def compare(labels: list[dict[str, str]], other: dict[str, dict[str, Any]], name: str) -> dict[str, Any]:
    agree_set = agree_finding = agree_all = 0
    disagreements: list[dict[str, Any]] = []
    for h in labels:
        o = other.get(h["deduction_id"])
        if o is None:
            disagreements.append({"deduction_id": h["deduction_id"], "issue": f"missing in {name}"})
            continue
        s = same_set(_ids(h["agreement_ids"]), _ids(o["agreement_ids"]))
        f = (h["finding"], h["reason"]) == (o["finding"], o["reason"] or "")
        a = within_pct(h["disputable_amount"] or 0, o["disputable_amount"])
        agree_set += s
        agree_finding += f
        agree_all += s and f and a
        if not (s and f and a):
            disagreements.append({
                "deduction_id": h["deduction_id"],
                "human": {k: h[k] for k in ("agreement_ids", "finding", "reason", "disputable_amount")},
                name: {k: o[k] for k in ("agreement_ids", "finding", "reason", "disputable_amount")},
                "human_comment": h.get("comment", ""),
            })  # fmt: skip
    n = len(labels)
    return {
        "labelled": n,
        "agreement_set": f"{agree_set}/{n}",
        "finding_and_reason": f"{agree_finding}/{n}",
        "all_fields": f"{agree_all}/{n}",
        "disagreements": disagreements,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="research.labels.score")
    p.add_argument("labels", type=Path)
    p.add_argument("data_dir", type=Path)
    p.add_argument("--results", type=Path, default=Path("research/results.json"))
    args = p.parse_args(argv)
    labels, problems = read_labels(args.labels)
    report: dict[str, Any] = {
        "labels_file": str(args.labels),
        "human_labels": len(labels),
        "problems": problems,
    }
    if not labels:
        report["status"] = "hand labels: not collected"
    else:
        if answer_key_present(args.data_dir):
            key = {str(r["deduction_id"]): r for r in load_answer_key(args.data_dir)["records"]["deductions"]}
            report["vs_generator"] = compare(labels, key, "generator")
        if args.results.is_file():
            ours = {
                r["deduction_id"]: r
                for r in json.loads(args.results.read_text("utf-8"))["records"]["deductions"]
            }
            report["vs_shelfguard"] = compare(labels, ours, "shelfguard")
        report["contradictory_notes"] = [
            {"deduction_id": h["deduction_id"], "visits": h.get("contradictory_visit_ids", "")}
            for h in labels
            if h.get("contradictory_note", "").lower() == "yes"
        ]
    out = args.labels.with_name("label_report.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{report['human_labels']} human labels, {len(problems)} problems -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
