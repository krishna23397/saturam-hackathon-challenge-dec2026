"""Export a blind labelling set: 100 deductions sampled without looking at any label.

Usage: python -m research.labels.export DATA_DIR [--n 100] [--seed 7] [--out research/labels/set_<dir>]

Reads only the prescribed input files (deductions, stores, visits CSVs and agreements/*.md). It never
opens `_key/`, our results or any run output, so the packs carry no finding, reason, amount, route or tag.
Each pack shows the deduction row, the retailer's agreement files, the retailer's stores and the visits to
those stores in the claimed period, with the original values and notes.
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

LABEL_COLUMNS = [
    "deduction_id",
    "agreement_ids",
    "finding",
    "reason",
    "disputable_amount",
    "contradictory_note",
    "contradictory_visit_ids",
    "labeller",
    "labelled_at",
    "comment",
]
INSTRUCTIONS = """# Labelling instructions (read before you start)

Label each deduction yourself from its pack, using the Statement 3 rules (page 2). Do not run ShelfGuard
and do not open `_key/` or `research/results.json` while labelling.

- agreement_ids: pipe-separated agreement file names without .md (empty for no agreement)
- finding: valid | invalid | partial | no_agreement | insufficient_evidence
- reason: duplicate | outside_dates | wrong_stores | below_compliance | over_fee (empty otherwise)
- disputable_amount: INR, 0 for valid / no_agreement / insufficient_evidence
- contradictory_note: yes if a rep note contradicts its checkbox; list the visit ids
- labeller: your name; labelled_at: date and time (YYYY-MM-DD HH:MM). Rows without both are rejected.
"""


def _rows(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def sample_ids(data_dir: Path, n: int, seed: int) -> list[str]:
    """A seeded uniform sample of deduction ids from deductions.csv (labels are never read)."""
    ids = sorted({r["deduction_id"] for r in _rows(data_dir / "deductions.csv") if r.get("deduction_id")})
    return sorted(random.Random(seed).sample(ids, min(n, len(ids))))


def _table(rows: list[dict[str, str]]) -> list[str]:
    if not rows:
        return ["(none)"]
    cols = list(rows[0])
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(r.get(c, "")).replace("|", "\\|") for c in cols) + " |" for r in rows]
    return out


def export(data_dir: Path, out: Path, n: int, seed: int) -> list[str]:
    deductions = {r["deduction_id"]: r for r in _rows(data_dir / "deductions.csv")}
    stores = _rows(data_dir / "stores.csv")
    visits = _rows(data_dir / "visits.csv")
    texts = [
        (p.stem, p.read_text(encoding="utf-8-sig")) for p in sorted((data_dir / "agreements").glob("*.md"))
    ]
    ids = sample_ids(data_dir, n, seed)
    (out / "packs").mkdir(parents=True, exist_ok=True)
    for did in ids:
        d = deductions[did]
        retailer = d.get("retailer_id", "")
        own = sorted(s["store_id"] for s in stores if s.get("retailer_id") == retailer)
        start, end = d.get("period_start", ""), d.get("period_end", "")
        in_period = [v for v in visits if v.get("store_id") in own and start <= v.get("date", "") <= end]
        mine = [(stem, t) for stem, t in texts if retailer and retailer in t]
        lines = [f"# Deduction {did}", "", "## Deduction row (as in deductions.csv)", "", *_table([d]), ""]
        lines += [f"## Stores of retailer {retailer}", "", ", ".join(own) or "(none)", ""]
        lines += [
            f"## Visits to those stores, {start} to {end} ({len(in_period)})",
            "",
            *_table(in_period),
            "",
        ]
        lines += [f"## Agreement and amendment files mentioning {retailer} ({len(mine)})", ""]
        for stem, text in mine:
            lines += [f"### {stem}", "", "```text", text.rstrip(), "```", ""]
        (out / "packs" / f"{did}.md").write_text("\n".join(lines), encoding="utf-8")
    with (out / "labels.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(LABEL_COLUMNS)
        for did in ids:
            writer.writerow([did] + [""] * (len(LABEL_COLUMNS) - 1))
    (out / "INSTRUCTIONS.md").write_text(INSTRUCTIONS, encoding="utf-8")
    return ids


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="research.labels.export")
    p.add_argument("data_dir", type=Path)
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    out = args.out or Path("research/labels") / f"set_{args.data_dir.name}"
    ids = export(args.data_dir, out, args.n, args.seed)
    print(f"exported {len(ids)} blind packs to {out} (fill {out / 'labels.csv'} by hand)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
