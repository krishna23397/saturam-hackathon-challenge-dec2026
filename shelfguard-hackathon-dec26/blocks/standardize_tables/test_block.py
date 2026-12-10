"""standardize_tables behaviour on the Statement 3 schema: types, preserved raw values, checks, quarantine."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.standardize_tables.block import StandardizeInput, StandardizeSettings, run
from conftest import CtxFactory
from contract.block import Context

ConfigLoader = Callable[[str], dict[str, Any]]
MASTER_TABLES = ["retailers", "stores"]


@pytest.fixture()
def settings(load_config: ConfigLoader) -> StandardizeSettings:
    return StandardizeSettings.model_validate(load_config("statement3_schema.yaml"))


def put_raw(ctx: Context, table: str, rows: list[dict[str, str]], key: str | None = None) -> None:
    out: list[dict[str, Any]] = []
    for number, row in enumerate(rows, start=1):
        evidence = row.get(key, "") if key else next(iter(row.values()), "")
        lineage = {
            "_source": f"{table}.csv",
            "_record": number,
            "_row_sha256": "x",
            "_evidence_source": table,
            "_evidence_id": evidence,
        }
        out.append({**row, **lineage})
    ctx.store.put("raw", table, out)


def put_meta(ctx: Context, as_of: str = "2026-11-30") -> None:
    content = {"statement": 3, "seed": 1, "as_of_date": as_of, "params": {"auto_file_limit_inr": 200000}}
    ctx.store.put("raw", "meta", [{"content": content, "_evidence_id": "meta.json"}])


def store(store_id: str, retailer: str, cluster: str) -> dict[str, str]:
    return {"store_id": store_id, "retailer_id": retailer, "region": "South", "cluster": cluster}


def masters(ctx: Context) -> None:
    put_raw(
        ctx,
        "retailers",
        [{"retailer_id": "R001", "name": "MetroBasket"}, {"retailer_id": "R002", "name": "X"}],
    )
    stores = [
        store("S0001", "R001", "R001-BLR-East"),
        store("S0002", "R001", "R001-BLR-East"),
        store("S0006", "R002", "R002-CHN-North"),
    ]
    put_raw(ctx, "stores", stores)


def deduction(did: str, start: str = "2026-07-01", end: str = "2026-07-31", **kw: str) -> dict[str, str]:
    row = {
        "deduction_id": did,
        "retailer_id": "R001",
        "invoice_id": "INV1",
        "date": "2026-08-20",
        "period_start": start,
        "period_end": end,
        "amount": "100000",
        "stores_cited": "S0001|S0002",
        "reference_text": "A001 july",
    }
    row.update(kw)
    return row


def visit(vid: str, **kw: str) -> dict[str, str]:
    row = {
        "visit_id": vid,
        "store_id": "S0001",
        "date": "2026-07-10",
        "display_present": "true",
        "shelf_share_pct": "30",
        "promo_price_seen": "false",
        "out_of_stock": "false",
        "rep_notes": "",
    }
    row.update(kw)
    return row


def checks(issues: list[Any], check: str) -> list[Any]:
    return [i for i in issues if i.check == check]


def test_visit_types_keep_raw_and_empty_is_no_value(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)
    masters(ctx)
    tamil = "  காட்சி   அமைக்கவில்லை "
    visits = [
        visit("V1"),
        visit("V2", display_present="", promo_price_seen="TRUE", rep_notes=tamil),
        visit("V3", display_present="yes", shelf_share_pct="120", out_of_stock=""),
    ]
    put_raw(ctx, "visits", visits)
    result = run(StandardizeInput(tables=[*MASTER_TABLES, "visits"], include_meta=False), settings, ctx)
    v1, v2, v3 = ctx.store.get("clean", "visits")
    assert v1["display_present"] is True and v1["shelf_share_pct"] == Decimal("30")
    assert v1["date"] == date(2026, 7, 10) and v1["month"] == "2026-07"
    assert v2["display_present"] is None and v2["display_present_raw"] == ""  # empty: no value, never False
    assert v2["promo_price_seen"] is True  # TRUE standardised, with an info issue
    assert v2["rep_notes"] == "காட்சி அமைக்கவில்லை" and v2["rep_notes_raw"] == tamil
    assert v3["display_present"] is None and v3["display_present_raw"] == "yes"
    assert v3["shelf_share_pct"] is None and v3["shelf_share_pct_raw"] == "120"
    assert v3["out_of_stock"] is None  # required boolean left empty: error, never counted as False
    issues = result.output.issues
    assert checks(issues, "non_canonical_boolean")[0].severity == "info"
    assert checks(issues, "invalid_boolean")[0].severity == "error"
    assert checks(issues, "out_of_range")[0].field == "shelf_share_pct"
    oos = [i for i in checks(issues, "missing_value") if i.field == "out_of_stock"]
    assert oos and oos[0].severity == "error" and oos[0].record_id == "V3"


def test_business_duplicates_kept_key_defects_quarantined(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)
    masters(ctx)
    rows = [
        deduction("D0001"),
        deduction("D0002", reference_text="NV code july"),  # same agreement and period: business duplicate
        deduction("D0003"),
        deduction("D0003", amount="5"),  # same deduction_id: second copy quarantined
        deduction(" ", amount="7"),  # empty key: quarantined
    ]
    put_raw(ctx, "deductions", rows, key="deduction_id")
    result = run(StandardizeInput(tables=[*MASTER_TABLES, "deductions"], include_meta=False), settings, ctx)
    clean = ctx.store.get("clean", "deductions")
    assert [d["deduction_id"] for d in clean] == ["D0001", "D0002", "D0003"]
    assert clean[2]["amount"] == Decimal("100000")  # the first copy is the one kept
    quarantine = ctx.store.get("clean", "quarantine")
    assert sorted(q["reason"] for q in quarantine) == ["duplicate_primary_key", "empty_primary_key"]
    dup = next(q for q in quarantine if q["reason"] == "duplicate_primary_key")
    assert dup["record"]["amount"] == "5" and dup["kept_record"] == 3
    counts = next(c for c in result.output.tables if c.table == "deductions")
    assert (counts.rows_in, counts.rows_clean, counts.rows_quarantined) == (5, 3, 2)  # nothing silently lost


def test_deduction_formats_and_references(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)
    masters(ctx)
    put_meta(ctx)
    rows = [
        deduction("D0001", start="2026-07-02"),  # not the 1st: error, kept
        deduction("D0002", end="2026-07-30"),  # not the month end: error, kept
        deduction("D0003", amount="abc"),  # not a number: None, error
        deduction("D0004", stores_cited="S0001|S0099"),  # unknown store: warning, kept
        deduction("D0005", stores_cited="S0001|S0006"),  # store of another retailer: warning, kept
        deduction("D0006", stores_cited=" S0002 |"),  # whitespace and empty element: warnings
        deduction("D0007", date="2026-12-15"),  # after as_of_date: warning, kept
    ]
    put_raw(ctx, "deductions", rows, key="deduction_id")
    result = run(StandardizeInput(tables=[*MASTER_TABLES, "deductions"]), settings, ctx)
    clean = {d["deduction_id"]: d for d in ctx.store.get("clean", "deductions")}
    assert len(clean) == 7  # every deduction kept
    issues = result.output.issues
    assert checks(issues, "not_month_start")[0].record_id == "D0001"
    assert checks(issues, "not_month_end")[0].record_id == "D0002"
    assert clean["D0003"]["amount"] is None and clean["D0003"]["amount_raw"] == "abc"
    unknown = checks(issues, "unknown_reference")
    assert [(i.record_id, i.raw_value, i.severity) for i in unknown] == [("D0004", "S0099", "warning")]
    assert checks(issues, "foreign_owner")[0].raw_value == "S0006"
    assert clean["D0006"]["stores_cited"] == ["S0002"] and clean["D0006"]["stores_cited_raw"] == " S0002 |"
    assert {i.check for i in issues if i.record_id == "D0006"} == {"list_whitespace", "empty_list_element"}
    assert checks(issues, "after_as_of_date")[0].record_id == "D0007"
    run_meta = ctx.store.get("clean", "run_meta")[0]
    assert run_meta["as_of_date"] == date(2026, 11, 30)
    assert run_meta["params"]["auto_file_limit_inr"] == 200000


def test_ids_stay_strings_and_whitespace_is_reported(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)
    rows = [{"retailer_id": "007", "name": "A"}, {"retailer_id": " R2", "name": "B"}]
    put_raw(ctx, "retailers", rows, key="retailer_id")
    result = run(StandardizeInput(tables=["retailers"], include_meta=False), settings, ctx)
    clean = ctx.store.get("clean", "retailers")
    assert clean[0]["retailer_id"] == "007"  # never converted to a number
    assert clean[1]["retailer_id"] == "R2" and clean[1]["_evidence_id"] == " R2"  # citation stays verbatim
    assert checks(result.output.issues, "id_whitespace")[0].severity == "warning"


def test_cluster_must_belong_to_one_retailer(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    good = make_ctx(tmp_path / "good")
    masters(good)
    good_result = run(StandardizeInput(tables=MASTER_TABLES, include_meta=False), settings, good)
    assert not checks(good_result.output.issues, "owner_not_unique")
    bad = make_ctx(tmp_path / "bad")
    put_raw(bad, "retailers", [{"retailer_id": "R001", "name": "A"}, {"retailer_id": "R002", "name": "B"}])
    put_raw(bad, "stores", [store("S1", "R001", "SHARED"), store("S2", "R002", "SHARED")])
    result = run(StandardizeInput(tables=MASTER_TABLES, include_meta=False), settings, bad)
    owner = checks(result.output.issues, "owner_not_unique")
    assert owner and owner[0].severity == "error" and owner[0].record_id == "SHARED"


def test_sales_weeks_and_units(tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings) -> None:
    ctx = make_ctx(tmp_path)
    masters(ctx)
    put_raw(
        ctx,
        "products",
        [{"product_id": "P1", "brand": "NutriVale", "category": "snacks", "list_price": "20"}],
    )
    sales = [
        {"week": "2026-08-03", "store_id": "S0001", "product_id": "P1", "units": "12", "price": "20"},
        {"week": "2026-08-05", "store_id": "S0001", "product_id": "P1", "units": "2.5", "price": "20"},
    ]
    put_raw(ctx, "sales_weekly", sales)
    tables = [*MASTER_TABLES, "products", "sales_weekly"]
    result = run(StandardizeInput(tables=tables, include_meta=False), settings, ctx)
    ok, bad = ctx.store.get("clean", "sales_weekly")
    assert ok["week_is_monday"] is True and ok["units"] == Decimal("12")
    assert bad["week_is_monday"] is False and bad["week"] == date(2026, 8, 5)  # kept, flagged
    assert checks(result.output.issues, "week_not_monday")[0].severity == "error"
    assert checks(result.output.issues, "fractional_value")[0].severity == "info"


def test_missing_and_extra_columns(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)
    put_raw(ctx, "products", [{"product_id": "P1", "brand": "NutriVale", "list_price": "5", "colour": "red"}])
    result = run(StandardizeInput(tables=["products"], include_meta=False), settings, ctx)
    missing = checks(result.output.issues, "missing_column")
    assert [(i.field, i.severity) for i in missing] == [("category", "error")]
    assert checks(result.output.issues, "extra_column")[0].severity == "info"
    row = ctx.store.get("clean", "products")[0]
    assert row["category"] is None and "colour" not in row


def test_orphan_amendment_and_document_inventory(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)

    def doc(doc_id: str, kind: str, base: str, number: int | None) -> dict[str, Any]:
        return {
            "doc_id": doc_id,
            "kind": kind,
            "base_id": base,
            "amend_no": number,
            "text": "t",
            "sha256": "h",
        }

    docs = [doc("A001", "base", "A001", None), doc("A001_amend_1", "amendment", "A001", 1)]
    docs.append(doc("A009_amend_1", "amendment", "A009", 1))
    ctx.store.put("raw", "documents", docs)
    result = run(StandardizeInput(tables=[], include_meta=False), settings, ctx)
    orphan = checks(result.output.issues, "orphan_amendment")
    assert [i.record_id for i in orphan] == ["A009_amend_1"] and orphan[0].source == "agreements"
    assert len(ctx.store.get("clean", "agreement_documents")) == 3


def test_meta_problems_are_reported(
    tmp_path: Path, make_ctx: CtxFactory, settings: StandardizeSettings
) -> None:
    ctx = make_ctx(tmp_path)
    ctx.store.put("raw", "meta", [{"content": {"statement": 4, "as_of_date": "30/11/2026", "params": {}}}])
    result = run(StandardizeInput(tables=[]), settings, ctx)
    assert {i.check for i in result.output.issues} >= {"statement_mismatch", "invalid_date", "missing_param"}
