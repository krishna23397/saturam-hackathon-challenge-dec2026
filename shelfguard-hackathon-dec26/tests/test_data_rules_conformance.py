"""Task 2.14: one test per spec-02 data rule in .kiro/specs/02-data-engineering/data-rules-conformance.md.

Each test is named test_<ID>_..., so test_every_owned_rule_has_a_test can check the table and this file
stay in step. Sources: handbook section 5 (H) and Statement 3 pages 2-4 (S).
"""

from __future__ import annotations

import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.capture_raw.block import CaptureRawInput, CaptureRawSettings
from blocks.capture_raw.block import run as capture
from conftest import ROOT, CsvWriter, CtxFactory, run_data_layers
from contract.block import Context
from contract.store import KeyAccessError

CONFORMANCE = ROOT / ".kiro" / "specs" / "02-data-engineering" / "data-rules-conformance.md"
SPEC02_BLOCKS = [
    "capture_raw",
    "standardize_tables",
    "interpret_field_notes",
    "store_observations",
    "promotion_kpis",
    "data_quality_report",
]
Chain = tuple[Context, dict[str, Any]]


@pytest.fixture()
def s3(s3_small_dir: Path, s3_small_terms: list[dict[str, Any]], make_ctx: CtxFactory) -> Chain:
    (s3_small_dir / "_key").mkdir()
    (s3_small_dir / "_key" / "answer_key.json").write_text('{"records": {}}', encoding="utf-8")
    ctx = make_ctx(s3_small_dir)
    return ctx, run_data_layers(ctx, s3_small_terms)


@pytest.fixture()
def judge(judge_style_dir: Path, judge_style_terms: list[dict[str, Any]], make_ctx: CtxFactory) -> Chain:
    ctx = make_ctx(judge_style_dir)
    return ctx, run_data_layers(ctx, judge_style_terms)


def rows(ctx: Context, layer: str, table: str) -> list[dict[str, Any]]:
    return ctx.store.get(layer, table)  # type: ignore[arg-type]


def checks(chain: Chain) -> list[Any]:
    return list(chain[1]["data_quality_report"].output.issues)


def by_id(ctx: Context, layer: str, table: str, key: str) -> dict[str, dict[str, Any]]:
    return {str(r[key]): r for r in rows(ctx, layer, table)}


# --- A. Data folder format (H 5.1) ------------------------------------------------------------------
def test_A1_utf8_csv_with_header_bom_and_crlf(judge: Chain) -> None:
    ctx, results = judge
    assert results["capture_raw"].output.complete
    assert ctx.store.table_columns("retailers") == ["name", "retailer_id"]  # BOM stripped, header intact
    assert rows(ctx, "clean", "retailers")[0]["name"] == "Bazaar One"
    assert all(
        not v.endswith("\r") for r in rows(ctx, "raw", "deductions") for v in r.values() if isinstance(v, str)
    )


def test_A2_dates_weeks_and_months(s3: Chain) -> None:
    ctx, _ = s3
    deduction = by_id(ctx, "clean", "deductions", "deduction_id")["D0001"]
    assert deduction["date"] == date(2026, 8, 20) and deduction["month"] == "2026-07"
    assert any(i.check == "week_not_monday" for i in checks(s3))
    assert all(r["week"].weekday() == 0 for r in rows(ctx, "kpi", "weekly_sales_panel"))


def test_A3_pipe_lists_are_split_and_trimmed(s3: Chain) -> None:
    ctx, _ = s3
    d10 = by_id(ctx, "clean", "deductions", "deduction_id")["D0010"]
    assert d10["stores_cited"] == ["S0009"] and d10["stores_cited_raw"] == " S0009 "
    assert any(i.check == "list_whitespace" and i.record_id == "D0010" for i in checks(s3))


def test_A4_empty_boolean_is_no_value_never_false(s3: Chain) -> None:
    ctx, _ = s3
    visits = rows(ctx, "clean", "visits")
    empties = [v for v in visits if v["display_present_raw"] == ""]
    assert empties and all(v["display_present"] is None for v in empties)
    no_value = sum(1 for v in visits if v["display_present"] is None)  # empty cells and invalid tokens
    obs = rows(ctx, "kpi", "store_month_observations")
    assert sum(o["display_raw_empty"] for o in obs) == no_value
    assert sum(o["display_raw_false"] for o in obs) == sum(1 for v in visits if v["display_present"] is False)


def test_A5_out_of_stock_empty_is_an_error_and_not_counted(s3: Chain) -> None:
    ctx, _ = s3
    empty = [v for v in rows(ctx, "clean", "visits") if v["out_of_stock_raw"] == ""]
    assert len(empty) == 1 and empty[0]["out_of_stock"] is None
    oos = [i for i in checks(s3) if i.check == "missing_value" and i.field == "out_of_stock"]
    assert oos and oos[0].severity == "error"
    counted = sum(o["out_of_stock_true"] for o in rows(ctx, "kpi", "store_month_observations"))
    assert counted == sum(1 for v in rows(ctx, "clean", "visits") if v["out_of_stock"] is True)


def test_A6_agreement_documents_and_amendment_names(s3: Chain) -> None:
    ctx, _ = s3
    docs = by_id(ctx, "clean", "agreement_documents", "doc_id")
    assert set(docs) == {"A001", "A001_amend_1", "A002", "A003", "A004"}
    assert (docs["A001_amend_1"]["kind"], docs["A001_amend_1"]["base_id"]) == ("amendment", "A001")


def test_A7_amendment_numbers_sort_numerically(tmp_path: Path, make_ctx: CtxFactory) -> None:
    (tmp_path / "agreements").mkdir()
    for doc_id in ("A1", "A1_amend_9", "A1_amend_10"):
        (tmp_path / "agreements" / f"{doc_id}.md").write_text(doc_id, encoding="utf-8")
    ctx = make_ctx(tmp_path)
    capture(
        CaptureRawInput(tables=[], document_folders=["agreements"], include_meta=False),
        CaptureRawSettings(),
        ctx,
    )
    numbers = sorted(d["amend_no"] for d in ctx.store.get("raw", "documents") if d["amend_no"] is not None)
    assert numbers == [9, 10] and max(numbers) == 10  # text order would wrongly put "10" before "9"


def test_A8_meta_is_typed_and_readable(s3: Chain) -> None:
    meta = rows(s3[0], "clean", "run_meta")[0]
    assert meta["statement"] == 3 and meta["as_of_date"] == date(2026, 11, 30)
    assert meta["params"]["auto_file_limit_inr"] == 200000


def test_A9_answer_key_is_never_read(s3: Chain) -> None:
    ctx, _ = s3
    assert not any("_key" in entry for entry in ctx.store.access_log)
    with pytest.raises(KeyAccessError):
        ctx.store.read_document("_key", "answer_key")


def test_A10_only_prescribed_files_are_read(s3: Chain) -> None:
    allowed = {
        f"{t}.csv" for t in ("retailers", "stores", "products", "deductions", "visits", "sales_weekly")
    }
    for entry in s3[0].store.access_log:
        assert entry in allowed | {"meta.json"} or entry.startswith("agreements/"), entry


# --- B. Evidence and ids (H 5.3, S p4) --------------------------------------------------------------
def test_B1_evidence_ids_are_verbatim_from_the_file(s3: Chain) -> None:
    ctx, _ = s3
    raw_ids = {r["_evidence_id"] for r in rows(ctx, "raw", "visits")}
    assert all(r["_evidence_id"] == r["visit_id_raw"] for r in rows(ctx, "clean", "visits"))
    cited = {v for r in rows(ctx, "kpi", "promo_store_compliance") for v in r["visit_ids"]}
    assert cited and cited <= raw_ids


def test_B2_sales_composite_id(s3: Chain) -> None:
    row = rows(s3[0], "kpi", "weekly_sales_panel")[0]
    assert row["_evidence_id"] == f"{row['week'].isoformat()}|{row['store_id']}|{row['product_id']}"


def test_B3_agreement_id_is_the_file_name(s3: Chain) -> None:
    files = {p.stem for p in (s3[0].store.root / "agreements").glob("*.md")}
    assert set(by_id(s3[0], "clean", "agreement_documents", "doc_id")) == files


def test_B4_quotable_text_is_kept_verbatim(s3: Chain) -> None:
    ctx, _ = s3
    raw = {r["_record"]: r["rep_notes"] for r in rows(ctx, "raw", "visits")}
    assert all(v["rep_notes_raw"] == raw[v["_record"]] for v in rows(ctx, "clean", "visits_interpreted"))
    deductions = {r["_record"]: r["reference_text"] for r in rows(ctx, "raw", "deductions")}
    assert all(d["reference_text_raw"] == deductions[d["_record"]] for d in rows(ctx, "clean", "deductions"))


def test_B5_noncomplying_store_visits_are_citable(s3: Chain) -> None:
    ctx, _ = s3
    visits = by_id(ctx, "clean", "visits", "_evidence_id")
    failing = [r for r in rows(ctx, "kpi", "promo_store_compliance") if r["store_complies"] is False]
    assert failing
    for row in failing:
        assert row["noncomplying_visit_ids"]
        for vid in row["noncomplying_visit_ids"]:
            assert visits[vid]["month"] == row["month"] and visits[vid]["store_id"] == row["store_id"]


def test_B6_ids_stay_strings(judge: Chain) -> None:
    ctx, _ = judge
    for table, key in (("deductions", "deduction_id"), ("stores", "store_id"), ("visits", "visit_id")):
        assert all(isinstance(r[key], str) for r in rows(ctx, "clean", table))
    assert by_id(ctx, "clean", "deductions", "deduction_id")["DED-9"]["deduction_id"] == "DED-9"


def test_B7_id_whitespace_is_reported_and_citation_stays_verbatim(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    write_csv(tmp_path, "retailers", ["retailer_id", "name"], [[" R002", "B"]])
    ctx = make_ctx(tmp_path)
    results = run_data_layers(ctx, [])
    row = rows(ctx, "clean", "retailers")[0]
    assert row["retailer_id"] == "R002" and row["_evidence_id"] == " R002"
    assert any(i.check == "id_whitespace" for i in results["data_quality_report"].output.issues)


# --- C. Matching inputs (S p2) ------------------------------------------------------------------------
def test_C3_agreement_stores_belong_to_its_retailer_inputs(s3: Chain) -> None:
    ctx, _ = s3
    store_owner = {s["store_id"]: s["retailer_id"] for s in rows(ctx, "clean", "stores")}
    foreign = [i for i in checks(s3) if i.check == "foreign_owner"]
    assert [(i.record_id, i.raw_value) for i in foreign] == [("D0005", "S0006")]
    assert store_owner["S0006"] == "R002"


def test_C4_cluster_unique_across_retailers(
    tmp_path: Path, make_ctx: CtxFactory, write_csv: CsvWriter
) -> None:
    write_csv(tmp_path, "retailers", ["retailer_id", "name"], [["R1", "A"], ["R2", "B"]])
    write_csv(tmp_path, "stores", ["store_id", "retailer_id", "region", "cluster"],
              [["S1", "R1", "South", "SHARED"], ["S2", "R2", "South", "SHARED"]])  # fmt: skip
    results = run_data_layers(make_ctx(tmp_path), [])
    clash = [i for i in results["data_quality_report"].output.issues if i.check == "owner_not_unique"]
    assert clash and clash[0].severity == "error"


# --- D. Periods, fees and money (S p2) ----------------------------------------------------------------
def test_D1_one_calendar_month_periods(s3: Chain) -> None:
    ctx, _ = s3
    d6 = by_id(ctx, "clean", "deductions", "deduction_id")["D0006"]
    assert d6["period_start"] == date(2026, 7, 2)  # kept, not dropped
    assert any(i.check == "not_month_start" and i.record_id == "D0006" for i in checks(s3))


def test_D4_money_is_exact_decimal(s3: Chain) -> None:
    amounts = [d["amount"] for d in rows(s3[0], "clean", "deductions") if d["amount"] is not None]
    assert amounts and all(isinstance(a, Decimal) for a in amounts)


# --- E. Compliance inputs (S p2) ----------------------------------------------------------------------
def test_E1_only_visits_in_that_month_to_the_agreements_stores(s3: Chain) -> None:
    ctx, _ = s3
    visits = by_id(ctx, "clean", "visits", "_evidence_id")
    terms = {t["agreement_id"]: set(t["store_ids"]) for t in rows(ctx, "clean", "effective_terms")}
    for row in rows(ctx, "kpi", "promo_store_compliance"):
        assert row["store_id"] in terms[row["agreement_id"]]
        assert all(visits[v]["month"] == row["month"] for v in row["visit_ids"])


def test_E2_coverage_is_an_exact_fraction_over_contracted_stores(s3: Chain) -> None:
    ctx, _ = s3
    terms = {t["agreement_id"]: len(set(t["store_ids"])) for t in rows(ctx, "clean", "effective_terms")}
    for row in rows(ctx, "kpi", "promo_coverage"):
        assert isinstance(row["coverage_num"], int) and row["coverage_den"] == terms[row["agreement_id"]]


def test_E3_exactly_half_is_not_more_than_half(s3: Chain) -> None:
    for row in rows(s3[0], "kpi", "promo_store_compliance"):
        n, ok, oos = row["visits"], row["successes"], row["oos_true"]
        assert row["store_complies"] == (ok * 2 > n and oos * 2 <= n)


def test_E4_mechanic_definitions(s3: Chain) -> None:
    ctx, _ = s3
    visits = by_id(ctx, "clean", "visits_interpreted", "_evidence_id")
    for row in rows(ctx, "kpi", "promo_store_compliance"):
        items = [visits[v] for v in row["visit_ids"]]
        if row["agreement_id"] == "A003":  # shelf_placement, agreed share 30 %
            expected = sum(
                1 for v in items if v["shelf_share_pct"] is not None and v["shelf_share_pct"] >= 30
            )
        elif row["agreement_id"] == "A002":  # price_cut
            expected = sum(1 for v in items if v["price_effective"] is True)
        else:  # display
            expected = sum(1 for v in items if v["display_effective"] is True)
        assert row["successes"] == expected, row


def test_E5_notes_override_one_way_only(s3: Chain) -> None:
    ctx, _ = s3
    clean = by_id(ctx, "clean", "visits", "_evidence_id")
    for v in rows(ctx, "clean", "visits_interpreted"):
        if v["display_present"] is not True:
            assert v["display_effective"] == v["display_present"]
        if v["promo_price_seen"] is not True:
            assert v["price_effective"] == v["promo_price_seen"]
        original = clean[v["_evidence_id"]]
        assert (
            v["shelf_share_pct"] == original["shelf_share_pct"]
            and v["out_of_stock"] == original["out_of_stock"]
        )
        assert v["display_present"] == original["display_present"]  # original checkbox preserved


def test_E6_statement_note_examples_override(s3: Chain) -> None:
    visits = rows(s3[0], "clean", "visits_interpreted")
    endcap = [v for v in visits if v["rep_notes_raw"] == "no end-cap set up" and v["display_present"] is True]
    price = [
        v for v in visits if v["rep_notes_raw"] == "regular price on shelf" and v["promo_price_seen"] is True
    ]
    assert endcap and all(v["display_effective"] is False for v in endcap)
    assert price and all(v["price_effective"] is False for v in price)


def test_E7_compliance_rate_is_complying_over_visited(s3: Chain) -> None:
    ctx, _ = s3
    stores = rows(ctx, "kpi", "promo_store_compliance")
    for row in rows(ctx, "kpi", "promo_compliance"):
        mine = [s for s in stores if (s["agreement_id"], s["month"]) == (row["agreement_id"], row["month"])]
        if mine:
            assert (row["rate_num"], row["rate_den"]) == (
                sum(1 for s in mine if s["store_complies"]),
                len(mine),
            )
        else:
            assert row["rate_num"] is None and row["rate_den"] is None


def test_E8_overlapping_agreements_are_reported(
    s3_small_dir: Path, s3_small_terms: list[dict[str, Any]], make_ctx: CtxFactory
) -> None:
    clash = dict(s3_small_terms[0], agreement_id="AX")
    results = run_data_layers(make_ctx(s3_small_dir), [*s3_small_terms, clash])
    overlaps = [
        i for i in results["data_quality_report"].output.issues if i.check == "overlapping_agreements"
    ]
    assert overlaps and all(i.severity == "error" for i in overlaps)


def test_E9_sales_lift_is_supporting_only(s3: Chain) -> None:
    for row in rows(s3[0], "kpi", "promo_sales_summary"):
        assert row["note"].startswith("supporting evidence only")


# --- F. Robustness and judging (H 5.2-6) --------------------------------------------------------------
def test_F1_only_binding_columns_reach_clean(judge: Chain) -> None:
    ctx, _ = judge
    assert "notes2" not in rows(ctx, "clean", "deductions")[0]
    assert "notes2" in rows(ctx, "raw", "deductions")[0]


def test_F2_runs_on_another_teams_files(judge: Chain) -> None:
    _, results = judge
    assert results["standardize_tables"].output.complete
    assert results["data_quality_report"].output.by_severity["error"] == 0


def test_F3_a_missing_file_does_not_stop_the_run(s3_small_dir: Path, make_ctx: CtxFactory) -> None:
    (s3_small_dir / "visits.csv").unlink()
    results = run_data_layers(make_ctx(s3_small_dir), [])
    assert not results["capture_raw"].output.complete and not results["standardize_tables"].output.complete
    assert results["data_quality_report"].output.total_issues > 0  # reported, not raised


def test_F4_every_deduction_is_accounted_for(s3: Chain) -> None:
    ctx, _ = s3
    raw = len(rows(ctx, "raw", "deductions"))
    clean = rows(ctx, "clean", "deductions")
    quarantined = [q for q in rows(ctx, "clean", "quarantine") if q["table"] == "deductions"]
    assert raw == len(clean) + len(quarantined)
    assert {"D0001", "D0002"} <= {d["deduction_id"] for d in clean}  # business duplicates never removed


def test_F5_filing_limit_comes_from_meta(s3: Chain) -> None:
    assert rows(s3[0], "clean", "run_meta")[0]["params"]["auto_file_limit_inr"] == 200000


def test_F6_data_layers_invent_no_business_rules() -> None:
    comparison = re.compile(r"(threshold|coverage)\w*\s*[<>]|[<>]=?\s*\w*(threshold|coverage)")
    # ("reason" is excluded: quarantine rows carry a technical reason such as duplicate_primary_key)
    decision_key = re.compile(r"[\"'](finding|route|disputable_amount|auto_filed)[\"']\s*:")
    for block in SPEC02_BLOCKS:
        source = (ROOT / "blocks" / block / "block.py").read_text(encoding="utf-8")
        code = "\n".join(line.split("#", 1)[0] for line in source.splitlines())
        assert not comparison.search(code), block
        assert not decision_key.search(code), block


# --- The table and this file stay in step -----------------------------------------------------------
def test_every_owned_rule_has_a_test() -> None:
    owned = []
    for line in CONFORMANCE.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and re.fullmatch(r"[A-F]\d+", cells[0]) and re.match(r"(OK|FIXED)", cells[-1]):
            owned.append(cells[0])
    names = {name.split("_")[1] for name in dir(sys.modules[__name__]) if re.match(r"test_[A-F]\d+_", name)}
    missing = sorted(set(owned) - names)
    assert owned and not missing, f"conformance rows without a test: {missing}"
