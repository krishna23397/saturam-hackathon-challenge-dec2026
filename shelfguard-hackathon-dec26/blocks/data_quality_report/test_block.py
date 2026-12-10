"""data_quality_report behaviour: merging, structural linking of affected deductions, counts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from blocks.data_quality_report.block import DataQualityInput, DataQualitySettings, run
from blocks.data_quality_report.quality import issue
from conftest import CtxFactory
from contract.block import Context

SETTINGS = DataQualitySettings()


def deduction(did: str, stores: list[str], month: str = "2026-08", ref: str = "") -> dict[str, Any]:
    return {
        "_evidence_id": did,
        "deduction_id": did,
        "stores_cited": stores,
        "month": month,
        "reference_text_raw": ref,
    }


def setup(ctx: Context, issues: dict[str, list[dict[str, Any]]]) -> None:
    for table, rows in issues.items():
        ctx.store.put("kpi", table, rows)
    ctx.store.put("clean", "deductions", [
        deduction("D1", ["S1", "S2"], ref="A001 aug display"),
        deduction("D2", ["S2"], month="2026-09", ref="NV code"),
        deduction("D3", ["S3"], ref="a001_extra?"),
    ])  # fmt: skip
    ctx.store.put("clean", "visits", [{"_evidence_id": "V1", "store_id": "S2", "month": "2026-09"}])
    ctx.store.put("clean", "quarantine", [{"table": "deductions", "reason": "duplicate_primary_key"}])


def test_affected_deductions_are_linked_structurally(tmp_path: Path, make_ctx: CtxFactory) -> None:
    ctx = make_ctx(tmp_path)
    rows = [
        issue(
            "error", "invalid_number", "deductions", "amount bad", record_id="D3", field="amount"
        ).model_dump(),
        issue(
            "error", "invalid_boolean", "visits", "bad token", record_id="V1", field="out_of_stock"
        ).model_dump(),
        issue("warning", "id_whitespace", "stores", "spaces", record_id="S1", field="store_id").model_dump(),
        issue("error", "orphan_amendment", "agreements", "no base", record_id="A001_amend_2").model_dump(),
        issue("info", "extra_column", "stores", "extra", field="region_code").model_dump(),
    ]
    setup(ctx, {"issues_a": rows})
    result = run(DataQualityInput(issue_tables=["issues_a"]), SETTINGS, ctx)
    linked = {i.check: i.affected_deduction_ids for i in result.output.issues}
    assert linked["invalid_number"] == ["D3"]
    assert linked["invalid_boolean"] == ["D2"]  # visit V1 is S2 in 2026-09: only D2 cites S2 that month
    assert linked["id_whitespace"] == ["D1"]
    assert linked["orphan_amendment"] == ["D1"]  # D1 names A001; "a001_extra" is not the same token
    assert linked["extra_column"] == []
    assert result.output.deductions_with_errors == ["D1", "D2", "D3"]


def test_duplicates_are_merged_and_counts_summarised(tmp_path: Path, make_ctx: CtxFactory) -> None:
    ctx = make_ctx(tmp_path)
    same = issue(
        "warning", "unknown_reference", "deductions", "S9 unknown", record_id="D1", raw_value="S9"
    ).model_dump()
    other = issue(
        "info", "fractional_value", "sales_weekly", "2.5 units", record_id="2026-08-03|S1|P1"
    ).model_dump()
    setup(ctx, {"issues_a": [same], "issues_b": [dict(same), other]})
    result = run(DataQualityInput(issue_tables=["issues_a", "issues_b"]), SETTINGS, ctx)
    assert result.output.total_issues == 2
    assert result.output.by_severity == {"error": 0, "warning": 1, "info": 1}
    assert result.output.by_source == {"deductions": 1, "sales_weekly": 1}
    assert result.output.quarantined == 1 and result.output.complete
    stored = ctx.store.get("kpi", "data_quality_issues")
    assert [r["severity"] for r in stored] == ["warning", "info"]  # errors first, then warnings, then info


def test_missing_and_malformed_issue_tables(tmp_path: Path, make_ctx: CtxFactory) -> None:
    ctx = make_ctx(tmp_path)
    setup(ctx, {"issues_bad": [{"severity": "error"}]})
    result = run(DataQualityInput(issue_tables=["issues_bad", "issues_missing"]), SETTINGS, ctx)
    checks = {i.check for i in result.output.issues}
    assert checks == {"invalid_issue_row", "missing_source"} and not result.output.complete


def test_report_never_contains_findings(tmp_path: Path, make_ctx: CtxFactory) -> None:
    ctx = make_ctx(tmp_path)
    setup(
        ctx, {"issues_a": [issue("error", "invalid_date", "deductions", "bad", record_id="D1").model_dump()]}
    )
    run(DataQualityInput(issue_tables=["issues_a"]), SETTINGS, ctx)
    row = ctx.store.get("kpi", "data_quality_issues")[0]
    assert not {"finding", "reason", "route", "disputable_amount"} & set(row)
