"""`make data SEED=n OUT=dir`: build, export, cross-check and validate one data folder (spec 01, DF-R1).

1. Build the world from named seeded streams (MDM, TPM, plan, field, ERP, POS). No model or network call.
2. Export DATA_DIR and the raw folder into temporary folders.
3. Compute the answer key with the oracle from the exported files only, and compare it with the plan's
   intent for every deduction. Any difference aborts: the generator never silently relabels (DF-R12.2).
4. Run the independent validator in full mode (strict). Any failure aborts.
5. Move the folders into place. A failed run never leaves a folder that looks complete.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from data import validate
from data.config import load_config
from data.export import World, export_data_dir, export_raw, write_json
from data.oracle_io import answer_key
from data.world.disputes import dispute_events, labelling_sample
from data.world.erp import build_erp
from data.world.field import build_field
from data.world.mdm import build_mdm
from data.world.plan import build_plan
from data.world.pos import build_pos
from data.world.rng import PlanError, Streams
from data.world.tpm import build_tpm, build_window


def build_world(seed: int, attempt: int, config: Path | None = None) -> World:
    cfg = load_config(config)
    streams = Streams(seed, attempt)
    window = build_window(cfg, streams)
    mdm = build_mdm(cfg, streams)
    tpm = build_tpm(cfg, streams, mdm, window)
    plan = build_plan(cfg, streams, mdm, tpm, window)
    field = build_field(cfg, streams, mdm, tpm, window, plan)
    erp = build_erp(cfg, streams, mdm, tpm, window, plan)
    pos = build_pos(cfg, streams, mdm, tpm, window, plan, field)
    return World(seed, attempt, streams, window, mdm, tpm, plan, field, pos, erp)


def compare_with_intent(world: World, key: dict[str, Any]) -> list[str]:
    records = {r["deduction_id"]: r for r in key["records"]["deductions"]}
    problems: list[str] = []
    for row in world.erp.rows:
        x = row.intent
        got = records.get(row.deduction_id)
        want = (sorted(x.agreement_ids), *x.expected, int(x.disputable))
        have = (
            (sorted(got["agreement_ids"]), got["finding"], got["reason"], int(got["disputable_amount"]))
            if got
            else None
        )
        if have != want:
            label = x.group + (f" [{', '.join(x.boundaries)}]" if x.boundaries else "")
            problems.append(f"{row.deduction_id} planned {label} {want}, oracle says {have}")
    return problems


def _remove(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a Statement 3 data folder")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--raw-out", type=Path, default=None)
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    out: Path = args.out
    raw: Path = args.raw_out or out.with_name(out.name + "_raw")
    started = time.perf_counter()

    world: World | None = None
    for attempt in range(cfg.max_attempts):
        try:
            world = build_world(args.seed, attempt, args.config)
            break
        except PlanError as exc:
            print(f"seed {args.seed} attempt {attempt}: {exc}; retrying", file=sys.stderr)
    if world is None:
        print(f"seed {args.seed}: no attempt satisfied the plan", file=sys.stderr)
        return 2
    built = time.perf_counter()

    tmp, tmp_raw = out.with_name(f".{out.name}.tmp"), raw.with_name(f".{raw.name}.tmp")
    _remove(tmp)
    _remove(tmp_raw)
    out.parent.mkdir(parents=True, exist_ok=True)
    export_data_dir(world, tmp)
    export_raw(world, tmp_raw)

    key = answer_key(tmp, args.seed)
    problems = compare_with_intent(world, key)
    if problems:
        print(f"oracle disagrees with the plan on {len(problems)} deduction(s):", file=sys.stderr)
        for line in problems[:40]:
            print("  " + line, file=sys.stderr)
        _remove(tmp)
        return 1
    (tmp / "_key").mkdir()
    write_json(tmp / "_key" / "answer_key.json", key)
    dates = {row.deduction_id: row.date for row in world.erp.rows}
    write_json(tmp_raw / "labelling_sample.json", labelling_sample(key, world.streams.get("labelling")))
    if cfg.dispute_events:
        events = dispute_events(key, dates, world.window.as_of, world.streams.get("disputes"))
        write_json(tmp_raw / "dispute_events.json", events)
    exported = time.perf_counter()

    report = validate.run(tmp, tmp_raw, "full")
    validated = time.perf_counter()
    report["timing_s"] = {
        "build": round(built - started, 2),
        "export_and_oracle": round(exported - built, 2),
        "validate": round(validated - exported, 2),
        "total": round(validated - started, 2),
    }
    report["attempt"] = world.attempt
    write_json(tmp_raw / "validation.json", report)
    failed = report["failed_mandatory"] + report["failed_preferred"]
    if failed:
        print(f"validation failed: {failed}", file=sys.stderr)
        for check in report["checks"]:
            if check["status"] == "fail":
                for example in check["examples"][:8]:
                    print(f"  {check['name']}: {example}", file=sys.stderr)
        _remove(tmp)
        failed_raw = raw.with_name(f"{raw.name}.failed")
        _remove(failed_raw)
        tmp_raw.rename(failed_raw)
        print(f"diagnostics kept in {failed_raw}", file=sys.stderr)
        return 1

    _remove(out)
    _remove(raw)
    tmp.rename(out)
    tmp_raw.rename(raw)
    counts = finding_counts(key)
    print(
        json.dumps(
            {
                "seed": args.seed,
                "out": str(out),
                "raw": str(raw),
                "attempt": world.attempt,
                "findings": counts,
                "timing_s": report["timing_s"],
            },
            indent=2,
        )
    )
    return 0


def finding_counts(key: dict[str, Any]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in key["records"]["deductions"]:
        label = f"{r['finding']}/{r['reason']}" if r["reason"] else r["finding"]
        counts[label] = counts.get(label, 0) + 1
    return dict(sorted(counts.items()))


if __name__ == "__main__":
    sys.exit(main())
