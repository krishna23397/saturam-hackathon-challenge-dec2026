"""capture_raw behaviour: verbatim copy, lineage, verbatim evidence ids, missing sources, ragged rows."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from blocks.capture_raw.block import CaptureRawInput, CaptureRawSettings, run
from conftest import CsvWriter, CtxFactory
from contract.store import LayerWriteError

SETTINGS = CaptureRawSettings(id_columns={"sales_weekly": ["week", "store_id", "product_id"]})


def test_rows_are_verbatim_with_lineage_and_evidence_ids(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    note = "  காட்சி அமைக்கவில்லை , display illa "
    write_csv(tmp_path, "visits", ["visit_id", "rep_notes", "display_present"], [[" V001", note, ""]])
    write_csv(
        tmp_path,
        "sales_weekly",
        ["week", "store_id", "product_id", "units"],
        [["2026-08-03", "S1", "P1", "5"]],
    )
    ctx = make_ctx(tmp_path)
    result = run(CaptureRawInput(tables=["visits", "sales_weekly"], include_meta=False), SETTINGS, ctx)

    visit = ctx.store.get("raw", "visits")[0]
    assert visit["rep_notes"] == note and visit["display_present"] == "" and visit["visit_id"] == " V001"
    assert visit["_evidence_id"] == " V001"  # verbatim, so a citation always matches the file
    assert (visit["_source"], visit["_record"], visit["_evidence_source"]) == ("visits.csv", 1, "visits")
    assert len(visit["_row_sha256"]) == 64
    assert ctx.store.get("raw", "sales_weekly")[0]["_evidence_id"] == "2026-08-03|S1|P1"
    assert result.output.complete and result.output.issues == []
    assert {w.target for w in result.record.writes} >= {"raw.visits", "raw.sales_weekly"}


def test_documents_with_integer_amendment_numbers(tmp_path: Path, make_ctx: CtxFactory) -> None:
    folder = tmp_path / "agreements"
    folder.mkdir()
    for doc_id in ("A001", "A001_amend_2", "A001_amend_10"):
        (folder / f"{doc_id}.md").write_text(f"text of {doc_id}\n", encoding="utf-8")
    ctx = make_ctx(tmp_path)
    result = run(
        CaptureRawInput(tables=[], document_folders=["agreements"], include_meta=False), SETTINGS, ctx
    )

    docs = {d["doc_id"]: d for d in ctx.store.get("raw", "documents")}
    assert docs["A001"]["kind"] == "base" and docs["A001"]["amend_no"] is None
    assert docs["A001_amend_10"]["amend_no"] == 10 and docs["A001_amend_10"]["base_id"] == "A001"
    assert sorted(d["amend_no"] for d in docs.values() if d["amend_no"]) == [2, 10]
    assert docs["A001_amend_2"]["text"] == "text of A001_amend_2\n"
    assert docs["A001"]["_evidence_source"] == "agreements" and docs["A001"]["_evidence_id"] == "A001"
    assert (result.output.documents, result.output.amendments) == (3, 2)


def test_missing_sources_become_issues_and_the_run_continues(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    write_csv(tmp_path, "stores", ["store_id"], [["S1"]])
    ctx = make_ctx(tmp_path)
    inp = CaptureRawInput(tables=["stores", "visits"], document_folders=["agreements"], include_meta=True)
    result = run(inp, SETTINGS, ctx)

    assert not result.output.complete
    missing = sorted(i.source for i in result.output.issues if i.check == "missing_source")
    assert missing == ["agreements", "meta", "visits"]
    assert all(i.severity == "error" for i in result.output.issues)
    assert ctx.store.get("raw", "stores")[0]["store_id"] == "S1"
    assert not ctx.store.has("raw", "visits")
    assert ctx.store.get("kpi", "issues_capture_raw")[0]["check"] == "missing_source"


def test_ragged_row_keeps_every_value(tmp_path: Path, make_ctx: CtxFactory) -> None:
    (tmp_path / "deductions.csv").write_text("deduction_id,amount\nD1,10,extra1,extra2\n", encoding="utf-8")
    ctx = make_ctx(tmp_path)
    result = run(CaptureRawInput(tables=["deductions"], include_meta=False), SETTINGS, ctx)
    row = ctx.store.get("raw", "deductions")[0]
    assert row["_extra_values"] == "extra1|extra2" and row["amount"] == "10"
    assert [i.check for i in result.output.issues] == ["ragged_row"]


def test_inventory_reports_columns_including_extras(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    write_csv(
        tmp_path,
        "stores",
        ["store_id", "retailer_id", "region_code"],
        [["S1", "R1", "N1"]],
        bom=True,
        crlf=True,
    )
    (tmp_path / "meta.json").write_text(json.dumps({"statement": 3}), encoding="utf-8")
    ctx = make_ctx(tmp_path)
    result = run(CaptureRawInput(tables=["stores"]), SETTINGS, ctx)
    stores = next(s for s in result.output.sources if s.name == "stores")
    assert stores.columns == ["store_id", "retailer_id", "region_code"] and stores.records == 1
    assert ctx.store.get("raw", "meta")[0]["content"] == {"statement": 3}


def test_raw_layer_cannot_be_captured_twice(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    write_csv(tmp_path, "stores", ["store_id"], [["S1"]])
    ctx = make_ctx(tmp_path)
    run(CaptureRawInput(tables=["stores"], include_meta=False), SETTINGS, ctx)
    with pytest.raises(LayerWriteError):
        run(CaptureRawInput(tables=["stores"], include_meta=False), SETTINGS, ctx)


def test_invalid_amendment_pattern_is_rejected() -> None:
    with pytest.raises(ValueError):
        CaptureRawSettings(amendment_pattern=r"^(.+)_amend_(\d+)$")


def test_dry_run_and_live_run_capture_the_same(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    write_csv(tmp_path, "stores", ["store_id"], [["S1"]])
    dry = make_ctx(tmp_path, dry_run=True)
    live = make_ctx(tmp_path, dry_run=False)
    inp = CaptureRawInput(tables=["stores"], include_meta=False)
    run(inp, SETTINGS, dry)
    run(inp, SETTINGS, live)
    assert dry.store.get("raw", "stores") == live.store.get("raw", "stores")
    assert live.outbox.written() == [] and dry.outbox.planned == []
