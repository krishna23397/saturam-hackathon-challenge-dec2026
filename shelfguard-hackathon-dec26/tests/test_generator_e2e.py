"""End-to-end generator tests (spec 01 tasks 1.10-1.12, 1.15; spec 02 task 2.13). Run by `make check-slow`.

- `make data` output passes the independent validator in full mode, and in binding mode with the raw
  folder and `_key/` removed (the judges' view);
- the same seed gives byte-identical files, and another seed gives different documents and answers;
- every validator check catches a corruption made for it (DF-R18.3);
- the spec 02 data-layer chain runs on generated data with zero error-severity issues (DF-R19.1).
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conftest import CtxFactory, run_data_layers
from data import validate
from data.generate import main as generate
from data.oracle_io import effective_terms, load_documents, read_csv

pytestmark = pytest.mark.slow
BINDING_ENTRIES = sorted(
    [
        "_key",
        "agreements",
        "deductions.csv",
        "meta.json",
        "products.csv",
        "retailers.csv",
        "sales_weekly.csv",
        "stores.csv",
        "visits.csv",
    ]
)
Corruption = Callable[[Path], None]


def checksums(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file() and p.name != "validation.json"  # holds timings, which vary run to run
    }


@pytest.fixture(scope="module")
def seed1(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("gen") / "seed1"
    assert generate(["--seed", "1", "--out", str(out)]) == 0
    return out


def test_generated_folder_has_only_binding_files(seed1: Path) -> None:
    assert sorted(p.name for p in seed1.iterdir()) == BINDING_ENTRIES
    meta = json.loads((seed1 / "meta.json").read_text(encoding="utf-8"))
    assert meta["params"] == {"auto_file_limit_inr": 200000} and meta["seed"] == 1


def test_full_validation_passes(seed1: Path) -> None:
    report = validate.run(seed1, seed1.with_name("seed1_raw"), "full")
    failed = [c for c in report["checks"] if c["status"] != "pass"]
    assert not failed, failed


def test_binding_validation_passes_without_raw_and_key(seed1: Path, tmp_path: Path) -> None:
    judge = tmp_path / "judge"
    shutil.copytree(seed1, judge, copy_function=os.link, ignore=shutil.ignore_patterns("_key"))
    report = validate.run(judge, None, "binding")
    assert not report["failed_mandatory"] and not report["failed_preferred"], report


def test_same_seed_is_byte_identical_and_other_seeds_differ(seed1: Path, tmp_path: Path) -> None:
    again = tmp_path / "again"
    # A separate process with another hash seed: set iteration order must never reach the random draws.
    env = {**os.environ, "PYTHONHASHSEED": "12345"}
    cmd = [sys.executable, "-m", "data.generate", "--seed", "1", "--out", str(again)]
    subprocess.run(cmd, check=True, env=env, cwd=Path(__file__).parents[1], capture_output=True)
    assert checksums(again) == checksums(seed1)
    assert checksums(again.with_name("again_raw")) == checksums(seed1.with_name("seed1_raw"))
    other = tmp_path / "seed2"
    assert generate(["--seed", "2", "--out", str(other)]) == 0
    a, b = checksums(seed1), checksums(other)
    assert a["agreements/A001.md"] != b["agreements/A001.md"]
    assert a["_key/answer_key.json"] != b["_key/answer_key.json"]


# ---------------------------------------------------------------- corruption tests (DF-R18.3)


def _replace(path: Path, text: str) -> None:
    path.unlink()  # break the hard link to the shared fixture before writing
    path.write_text(text, encoding="utf-8")


def _rewrite(folder: Path, table: str, change: Callable[[list[dict[str, str]]], None]) -> None:
    path = folder / f"{table}.csv"
    rows = read_csv(path)
    header = list(rows[0])
    change(rows)
    path.unlink()
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _set(table: str, column: str, value: str) -> Corruption:
    def corrupt(folder: Path) -> None:
        def change(rows: list[dict[str, str]]) -> None:
            rows[0][column] = value

        _rewrite(folder, table, change)

    return corrupt


def _stray(folder: Path) -> None:
    (folder / "notes.txt").write_text("stray", encoding="utf-8")


def _bad_meta(folder: Path) -> None:
    meta = {"statement": 3, "seed": 1, "as_of_date": "2026-10-31", "params": {"auto_file_limit_inr": 1}}
    _replace(folder / "meta.json", json.dumps(meta))


def _drop_deduction(folder: Path) -> None:
    def change(rows: list[dict[str, str]]) -> None:
        rows.pop()

    _rewrite(folder, "deductions", change)


def _drop_sales_row(folder: Path) -> None:
    def change(rows: list[dict[str, str]]) -> None:
        rows.pop(5)

    _rewrite(folder, "sales_weekly", change)


def _ambiguous_on_true(folder: Path) -> None:
    def change(rows: list[dict[str, str]]) -> None:
        row = next(r for r in rows if r["display_present"] == "true")
        row["rep_notes"] = "display partly done"

    _rewrite(folder, "visits", change)


def _unparseable_agreement(folder: Path) -> None:
    path = folder / "agreements" / "A001.md"
    text = path.read_text(encoding="utf-8")
    _replace(path, "\n".join(line for line in text.splitlines() if "NV-" not in line) + "\n")


def _label_drift(folder: Path) -> None:
    path = folder / "_key" / "answer_key.json"
    key: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    record = next(r for r in key["records"]["deductions"] if r["finding"] == "valid")
    record["finding"], record["reason"], record["disputable_amount"] = "invalid", "wrong_stores", 1000
    _replace(path, json.dumps(key))


def _weekly_units_off(folder: Path) -> None:
    raw = folder.with_name(folder.name + "_raw")
    with (raw / "pos_daily.csv").open(encoding="utf-8") as handle:
        first = next(csv.DictReader(handle))
    day = dt.date.fromisoformat(first["date"])
    target = ((day - dt.timedelta(days=day.weekday())).isoformat(), first["store_id"], first["product_id"])

    def change(rows: list[dict[str, str]]) -> None:
        row = next(r for r in rows if (r["week"], r["store_id"], r["product_id"]) == target)
        row["units"] = str(int(row["units"]) + 7)

    _rewrite(folder, "sales_weekly", change)


CORRUPTIONS: dict[str, tuple[Corruption, str]] = {
    "stray_file": (_stray, "files"),
    "bad_meta_limit": (_bad_meta, "format_and_meta"),
    "empty_out_of_stock": (_set("visits", "out_of_stock", ""), "values"),
    "non_monday_week": (_set("sales_weekly", "week", "2026-01-06"), "values"),
    "too_few_deductions": (_drop_deduction, "sizes"),
    "unknown_store_cited": (_set("deductions", "stores_cited", "S9999"), "relationships"),
    "visit_after_as_of": (_set("visits", "date", "2030-01-15"), "chronology"),
    "unparseable_agreement": (_unparseable_agreement, "documents_parse"),
    "label_drift": (_label_drift, "findings_match_answer_key"),
    "ambiguous_note_on_true": (_ambiguous_on_true, "notes"),
    "leaking_reference": (_set("deductions", "reference_text", "duplicate claim"), "leakage"),
    "missing_sales_row": (_drop_sales_row, "sales_grain"),
    "weekly_units_off": (_weekly_units_off, "sales_daily_to_weekly"),
}


@pytest.mark.parametrize("name", sorted(CORRUPTIONS))
def test_every_check_catches_its_corruption(name: str, seed1: Path, tmp_path: Path) -> None:
    corrupt, check = CORRUPTIONS[name]
    folder, raw = tmp_path / "seed1", tmp_path / "seed1_raw"
    shutil.copytree(seed1, folder, copy_function=os.link)
    shutil.copytree(seed1.with_name("seed1_raw"), raw, copy_function=os.link)
    corrupt(folder)
    report = validate.run(folder, raw, "full", only={check})
    status = {c["name"]: c["status"] for c in report["checks"]}
    assert status[check] == "fail", f"{name} not caught by {check}"


# ---------------------------------------------------------------- spec 02 chain on generated data (task 2.13)


def spec03_terms(folder: Path) -> list[dict[str, Any]]:
    """Effective terms in the interface spec 03 will produce (stand-in built from the documents)."""
    clusters: dict[str, list[str]] = {}
    for row in read_csv(folder / "stores.csv"):
        clusters.setdefault(row["cluster"], []).append(row["store_id"])
    terms = effective_terms(load_documents(folder), clusters)
    return [
        {
            "agreement_id": t.agreement_id,
            "retailer_id": t.retailer_id,
            "store_ids": sorted(t.store_ids),
            "product_ids": list(t.product_ids),
            "mechanic": t.mechanic,
            "start_date": t.start.isoformat(),
            "end_date": t.end.isoformat(),
            "monthly_fee": str(t.monthly_fee),
            "threshold_pct": str(t.threshold_pct),
            "agreed_share_pct": None if t.agreed_share_pct is None else str(t.agreed_share_pct),
            "promo_code": t.promo_code,
            "provenance": t.provenance,
        }
        for t in sorted(terms.values(), key=lambda t: t.agreement_id)
    ]


def test_spec02_chain_on_generated_data_has_no_errors(
    seed1: Path, tmp_path: Path, make_ctx: CtxFactory
) -> None:
    judge = tmp_path / "judge"
    shutil.copytree(seed1, judge, copy_function=os.link, ignore=shutil.ignore_patterns("_key"))
    ctx = make_ctx(judge)
    results = run_data_layers(ctx, spec03_terms(judge))
    report = results["data_quality_report"].output
    errors = [i for i in report.issues if i.severity == "error"]
    assert report.by_severity.get("error", 0) == 0, errors[:10]
    kpis = results["promotion_kpis"].output
    assert kpis.overlaps == 0 and kpis.agreements >= 120 and kpis.complete
    assert len(ctx.store.get("clean", "deductions")) == 600  # no business duplicate silently removed
    assert ctx.store.get("clean", "quarantine") == []
