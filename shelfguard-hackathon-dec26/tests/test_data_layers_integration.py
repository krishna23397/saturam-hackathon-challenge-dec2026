"""Task 2.11: the spec 02 chain on both fixtures, never using the answer key (DE-R9, DE-R10.3, DE-R11.2)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from conftest import DATA_TABLES, CtxFactory, run_data_layers

ALLOWED_TOP_LEVEL = {f"{t}.csv" for t in DATA_TABLES} | {"meta.json"}


def binding_only(access_log: list[str]) -> bool:
    return all(entry in ALLOWED_TOP_LEVEL or entry.startswith("agreements/") for entry in access_log)


def test_s3_small_chain_builds_every_layer(
    s3_small_dir: Path, s3_small_terms: list[dict[str, Any]], make_ctx: CtxFactory
) -> None:
    key = s3_small_dir / "_key"
    key.mkdir()
    (key / "answer_key.json").write_text('{"secret": true}', encoding="utf-8")
    ctx = make_ctx(s3_small_dir)
    started = time.perf_counter()
    results = run_data_layers(ctx, s3_small_terms)
    elapsed = time.perf_counter() - started

    assert all(results[b].output.complete for b in ("capture_raw", "standardize_tables", "promotion_kpis"))
    for table in DATA_TABLES:
        assert ctx.store.has("raw", table) and ctx.store.has("clean", table)
    kpi_tables = [
        "store_month_observations",
        "weekly_sales_panel",
        "promo_coverage",
        "promo_store_compliance",
        "promo_compliance",
        "promo_weekly_sales",
        "promo_sales_summary",
        "data_quality_issues",
    ]
    for table in kpi_tables:
        assert ctx.store.has("kpi", table), table

    # Record accounting: 12 raw deduction rows = 11 clean + 1 quarantined (the repeated D0010 id)
    assert len(ctx.store.get("raw", "deductions")) == 12
    clean_ids = [d["deduction_id"] for d in ctx.store.get("clean", "deductions")]
    assert len(clean_ids) == 11 and {"D0001", "D0002"} <= set(clean_ids)  # business duplicate kept
    assert [q["reason"] for q in ctx.store.get("clean", "quarantine")] == ["duplicate_primary_key"]

    # Planted technical defects reach the report and are linked to deductions
    report = results["data_quality_report"].output
    checks = set(report.by_check)
    planted = {
        "unknown_reference",
        "foreign_owner",
        "not_month_start",
        "invalid_number",
        "invalid_boolean",
        "non_canonical_boolean",
        "out_of_range",
        "missing_value",
        "week_not_monday",
        "duplicate_primary_key",
        "list_whitespace",
    }
    assert planted <= checks, planted - checks
    assert {"D0006", "D0009", "D0010"} <= set(report.deductions_with_errors)

    # Notes override applied one way; KPIs built for every agreement; no overlap in this fixture
    assert results["interpret_field_notes"].output.overrides["display_effective"] >= 2
    assert results["interpret_field_notes"].output.overrides["price_effective"] >= 1
    assert results["promotion_kpis"].output.agreements == 4 and results["promotion_kpis"].output.overlaps == 0

    # Isolation: the answer key and anything outside the prescribed files were never read
    assert binding_only(ctx.store.access_log) and not any("_key" in e for e in ctx.store.access_log)
    assert all(w.kind == "store" for r in results.values() for w in r.record.writes)
    assert ctx.outbox.planned == [] and ctx.outbox.written() == []
    assert elapsed < 5.0


def test_judge_style_chain_runs_on_binding_files_only(
    judge_style_dir: Path, judge_style_terms: list[dict[str, Any]], make_ctx: CtxFactory
) -> None:
    ctx = make_ctx(judge_style_dir)
    results = run_data_layers(ctx, judge_style_terms)
    report = results["data_quality_report"].output
    assert results["capture_raw"].output.complete and results["standardize_tables"].output.complete
    assert report.by_severity["error"] == 0, [i for i in report.issues if i.severity == "error"]
    assert report.by_check.get("extra_column") == 2  # region_code and notes2: kept in raw, ignored in clean

    stores = ctx.store.get("clean", "stores")
    assert {s["store_id"] for s in stores} == {"ST-17", "ST-18", "ST-21", "ST-22"}
    assert "region_code" not in stores[0] and "region_code" in ctx.store.get("raw", "stores")[0]
    assert ctx.store.get("clean", "retailers")[0]["name"] == "Bazaar One"  # BOM did not corrupt the header
    assert [d["_evidence_id"] for d in ctx.store.get("clean", "deductions")] == ["DED-9", "DED-10", "DED-11"]
    assert ctx.store.get("clean", "agreement_documents")[0]["doc_id"] == "AG-0042"

    coverage = ctx.store.get("kpi", "promo_coverage")
    assert [(c["month"], c["coverage_num"], c["coverage_den"]) for c in coverage] == [("2026-09", 2, 2)]
    st17 = next(r for r in ctx.store.get("kpi", "promo_store_compliance") if r["store_id"] == "ST-17")
    assert (st17["visits"], st17["successes"], st17["store_complies"]) == (2, 1, False)  # "display not put"
    assert binding_only(ctx.store.access_log)
