"""Task 2.4: the Statement 3 schema config covers every binding column, in the statement's order (S p3)."""

from __future__ import annotations

from blocks.standardize_tables.block import StandardizeSettings
from conftest import load_config_file

BINDING = {
    "retailers": "retailer_id name".split(),
    "stores": "store_id retailer_id region cluster".split(),
    "products": "product_id brand category list_price".split(),
    "deductions": (
        "deduction_id retailer_id invoice_id date period_start period_end amount stores_cited reference_text"
    ).split(),
    "visits": (
        "visit_id store_id date display_present shelf_share_pct promo_price_seen out_of_stock rep_notes"
    ).split(),
    "sales_weekly": "week store_id product_id units price".split(),
}


def _settings() -> StandardizeSettings:
    return StandardizeSettings.model_validate(load_config_file("statement3_schema.yaml"))


def test_schema_is_valid_settings() -> None:
    _settings()


def test_schema_columns_match_the_statement_exactly() -> None:
    settings = _settings()
    assert set(settings.schemas) == set(BINDING)
    for table, columns in BINDING.items():
        assert list(settings.schemas[table].columns) == columns, table


def test_binding_value_rules_are_encoded() -> None:
    s = _settings().schemas
    oos = s["visits"].columns["out_of_stock"]
    assert oos.type == "bool3" and oos.required  # decided 9 Dec: always a boolean
    share = s["visits"].columns["shelf_share_pct"]
    assert share.min == 0 and share.max == 100
    assert s["deductions"].columns["period_start"].month_start
    assert s["deductions"].columns["period_end"].month_end_of == "period_start"
    assert s["deductions"].columns["stores_cited"].type == "list"
    assert s["sales_weekly"].columns["week"].type == "week"
    assert s["sales_weekly"].primary_key == ["week", "store_id", "product_id"]
    assert [c.field for c in s["stores"].unique_owner] == ["cluster"]
    for table in s.values():  # ids are never parsed as numbers
        for name in table.primary_key:
            assert table.columns[name].type in ("str", "week")
