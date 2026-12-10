"""Shared pytest fixtures (spec 02 tasks 2.0 and 2.2).

- `make_ctx`: a Context over a DATA_DIR with the fake model, an empty graph and a dry-run outbox.
- `write_csv`: writes a CSV exactly as given (optional BOM and CRLF), for judge-style inputs.
- `load_config`: loads a YAML file from usecase/config/.
- `s3_small_dir` / `judge_style_dir`: small deterministic DATA_DIR fixtures with planted defects.
- `s3_small_terms` / `judge_style_terms`: effective agreement terms for those fixtures (the interface
  produced by spec 03; hand-written here so spec 02 can be tested on its own).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml

from contract.block import Context
from contract.graph import Graph
from contract.model import FakeModel
from contract.outbox import Outbox
from contract.store import DataStore

# Tests never make paid model calls: an empty MODEL_PROVIDER beats any provider configured in .env files.
os.environ["MODEL_PROVIDER"] = ""

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "usecase" / "config"

CtxFactory = Callable[..., Context]
CsvWriter = Callable[..., Path]


def build_context(data_dir: Path, dry_run: bool = True, outbox_dir: Path | None = None) -> Context:
    outbox = Outbox(outbox_dir or (data_dir.parent / "outbox"), dry_run=dry_run)
    return Context(
        store=DataStore(data_dir), graph=Graph(), model=FakeModel([]), outbox=outbox, dry_run=dry_run
    )


def write_csv_file(
    folder: Path,
    name: str,
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    bom: bool = False,
    crlf: bool = False,
) -> Path:
    """Write a CSV by hand (values are written as-is; quote values containing commas or quotes)."""

    def cell(value: str) -> str:
        if any(ch in value for ch in [",", '"', "\n"]):
            return '"' + value.replace('"', '""') + '"'
        return value

    newline = "\r\n" if crlf else "\n"
    lines = [",".join(cell(h) for h in header)] + [",".join(cell(v) for v in row) for row in rows]
    text = newline.join(lines) + newline
    path = folder / f"{name}.csv"
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes((("\ufeff" if bom else "") + text).encode("utf-8"))
    return path


def load_config_file(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((CONFIG_DIR / name).read_text(encoding="utf-8"))
    return data


def layer_settings(block: str) -> dict[str, Any]:
    """Settings for one data-layer block from statement3_data_layers.yaml (lexicon file inlined)."""
    section = dict(load_config_file("statement3_data_layers.yaml")[block])
    lexicon_file = section.pop("lexicon_file", None)
    if lexicon_file:
        section["lexicon"] = load_config_file(str(lexicon_file))
    return section


@pytest.fixture()
def make_ctx() -> CtxFactory:
    return build_context


@pytest.fixture()
def write_csv() -> CsvWriter:
    return write_csv_file


@pytest.fixture()
def load_config() -> Callable[[str], dict[str, Any]]:
    return load_config_file


# ---------------------------------------------------------------------------------------------------
# s3_small: Statement 3 style, with planted technical defects and business cases
# ---------------------------------------------------------------------------------------------------
S3_STORES = {
    "S0001": ("R001", "South", "R001-BLR-East"),
    "S0002": ("R001", "South", "R001-BLR-East"),
    "S0003": ("R001", "South", "R001-BLR-East"),
    "S0004": ("R001", "South", "R001-BLR-West"),
    "S0005": ("R001", "South", "R001-BLR-West"),
    "S0006": ("R002", "South", "R002-CHN-North"),
    "S0007": ("R002", "South", "R002-CHN-North"),
    "S0008": ("R002", "South", "R002-CHN-South"),
    "S0009": ("R002", "South", "R002-CHN-South"),
    "S0010": ("R003", "South", "R003-MDU-Central"),
    "S0011": ("R003", "South", "R003-MDU-Central"),
    "S0012": ("R003", "South", "R003-MDU-Central"),
}
S3_MONTHS = ["2026-07", "2026-08", "2026-09", "2026-10"]

# Deductions: business duplicates and wrong-looking stores are KEPT; only key defects are quarantined.
S3_DEDUCTIONS = [
    # id, retailer, invoice, date, start, end, amount, stores, reference
    ["D0001", "R001", "INV-R001-000101", "2026-08-20", "2026-07-01", "2026-07-31", "100000", "S0001|S0002",
     "NV-R001-26-0001 display July"],
    ["D0002", "R001", "INV-R001-000102", "2026-08-25", "2026-07-01", "2026-07-31", "100000", "S0001|S0002",
     "A001 july display fee"],  # business duplicate of D0001: must be kept
    ["D0003", "R001", "INV-R001-000103", "2026-09-10", "2026-08-01", "2026-08-31", "50000", "S0004",
     "price promo aug"],
    ["D0004", "R001", "INV-R001-000104", "2026-09-12", "2026-08-01", "2026-08-31", "90000", "S0001|S0099",
     "A001"],  # unknown cited store: warning, kept
    ["D0005", "R001", "INV-R001-000105", "2026-09-15", "2026-08-01", "2026-08-31", "80000", "S0001|S0006",
     "A001 aug"],  # cited store of another retailer: warning, kept
    ["D0006", "R002", "INV-R002-000201", "2026-08-30", "2026-07-02", "2026-07-31", "40000", "S0006",
     "A003"],  # period_start not the 1st: error, kept
    ["D0007", "R002", "INV-R002-000202", "2026-09-20", "2026-08-01", "2026-08-31", "60000", "S0007|S0008",
     "shelf space aug NV-R002-26-0003"],
    ["D0008", "R003", "INV-R003-000301", "2026-10-15", "2026-09-01", "2026-09-30", "70000", "S0010",
     "display sept"],
    ["D0009", "R003", "INV-R003-000302", "2026-11-12", "2026-10-01", "2026-10-31", "abc", "S0011",
     "A004 oct"],  # amount not a number: error, None, kept
    ["D0010", "R002", "INV-R002-000203", "2026-09-21", "2026-08-01", "2026-08-31", "30000", " S0009 ",
     "A003"],  # whitespace in list element: warning
    ["D0010", "R002", "INV-R002-000204", "2026-09-22", "2026-08-01", "2026-08-31", "30000", "S0009",
     "A003 again"],  # same deduction_id twice: second copy quarantined
    ["D0011", "R001", "INV-R001-000106", "2026-10-05", "2026-09-01", "2026-09-30", "120000", "S0001|S0002|S0003",
     "cluster east display"],
]  # fmt: skip

S3_NOTES = [
    "display irukku",
    "no end-cap set up",  # statement example: negative display
    "regular price on shelf",  # statement example: negative price
    "காட்சி அமைக்கவில்லை",  # Tamil: display not installed
    "display partly done",  # ambiguous
    "",
    "price illa",
    "all good",
]


def _visit_rows() -> list[list[str]]:
    rows: list[list[str]] = []
    number = 0
    for s_index, store in enumerate(sorted(S3_STORES)):
        for m_index, month in enumerate(S3_MONTHS):
            visits = 1 + (s_index + m_index) % 2
            for v in range(visits):
                number += 1
                day = 5 + 10 * v + s_index % 3
                note = S3_NOTES[(number + v) % len(S3_NOTES)]
                display = "true" if (number % 3) else "false"
                share = str(20 + (number * 7) % 30)
                price = "true" if (number % 4) else "false"
                oos = "true" if number % 9 == 0 else "false"
                rows.append([f"V{number:05d}", store, f"{month}-{day:02d}", display, share, price, oos, note])
    # Planted value defects (kept as visits; bad values become None with an issue)
    rows[2][3] = ""  # empty display: no value, never False
    rows[3][3] = "yes"  # invalid boolean token: error, None
    rows[4][5] = "TRUE"  # non-canonical boolean: info, True
    rows[5][6] = ""  # out_of_stock empty: error (decided: always boolean)
    rows[6][4] = "120"  # shelf share out of range: error, None
    rows[7][3], rows[7][7] = "true", "no end-cap set up"  # contradiction on a True checkbox
    rows[8][3], rows[8][7] = "true", "காட்சி அமைக்கவில்லை"  # Tamil contradiction on True
    rows[9][5], rows[9][7] = "true", "regular price on shelf"  # price contradiction on True
    rows[10][3], rows[10][7] = "false", "display irukku"  # positive note never turns False into True
    return rows


def _sales_rows() -> list[list[str]]:
    rows: list[list[str]] = []
    start = date(2026, 6, 1)  # a Monday
    for week_index in range(22):
        week = start + timedelta(days=7 * week_index)
        for s_index, store in enumerate(sorted(S3_STORES)):
            for product in ("P0001", "P0002"):
                units = 20 + (week_index * 3 + s_index * 5) % 17
                rows.append([week.isoformat(), store, product, str(units), "45.00"])
    rows.append(["2026-07-08", "S0001", "P0001", "12", "45.00"])  # a Wednesday: error, excluded from KPIs
    return rows


S3_AGREEMENTS = {
    "A001": "Promotion agreement A001\nRetailer: R001\nStores: cluster R001-BLR-East\nMechanic: display\n"
    "Dates: 2026-07-01 to 2026-09-30\nMonthly fee: INR 100000\nCompliance threshold: 80%\nPromo code: NV-R001-26-0001\n",
    "A001_amend_1": "Amendment 1 to A001\nMonthly fee: INR 120000\n",
    "A002": "Promotion agreement A002\nRetailer: R001\nStores: S0004, S0005\nMechanic: price_cut\n"
    "Dates: 2026-08-01 to 2026-10-31\nMonthly fee: INR 60000\nCompliance threshold: 75%\nPromo code: NV-R001-26-0002\n",
    "A003": "Promotion agreement A003\nRetailer: R002\nStores: S0006, S0007, S0008, S0009\nMechanic: shelf_placement\n"
    "Dates: 2026-07-01 to 2026-08-31\nMonthly fee: INR 50000\nCompliance threshold: 70%\nAgreed shelf share: 30%\n"
    "Promo code: NV-R002-26-0003\n",
    "A004": "Promotion agreement A004\nRetailer: R003\nStores: cluster R003-MDU-Central\nMechanic: display\n"
    "Dates: 2026-09-01 to 2026-10-31\nMonthly fee: INR 70000\nCompliance threshold: 80%\nPromo code: NV-R003-26-0004\n",
}


def build_s3_small(folder: Path) -> Path:
    write_csv_file(folder, "retailers", ["retailer_id", "name"],
                   [["R001", "MetroBasket"], ["R002", "FreshKart"], ["R003", "DailyMart"]])  # fmt: skip
    write_csv_file(
        folder,
        "stores",
        ["store_id", "retailer_id", "region", "cluster"],
        [[s, r, reg, c] for s, (r, reg, c) in sorted(S3_STORES.items())],
    )
    write_csv_file(
        folder,
        "products",
        ["product_id", "brand", "category", "list_price"],
        [[f"P{i:04d}", "NutriVale", cat, price] for i, (cat, price) in
         enumerate([("biscuits", "45.00"), ("beverages", "120.00"), ("snacks", "20.00"),
                    ("breakfast cereal", "210.00"), ("dairy", "60.00"), ("personal care", "95.00")], start=1)],
    )  # fmt: skip
    write_csv_file(
        folder,
        "deductions",
        ["deduction_id", "retailer_id", "invoice_id", "date", "period_start", "period_end", "amount",
         "stores_cited", "reference_text"],
        S3_DEDUCTIONS,
    )  # fmt: skip
    write_csv_file(
        folder,
        "visits",
        ["visit_id", "store_id", "date", "display_present", "shelf_share_pct", "promo_price_seen", "out_of_stock",
         "rep_notes"],
        _visit_rows(),
    )  # fmt: skip
    write_csv_file(
        folder, "sales_weekly", ["week", "store_id", "product_id", "units", "price"], _sales_rows()
    )
    (folder / "agreements").mkdir(exist_ok=True)
    for doc_id, text in S3_AGREEMENTS.items():
        (folder / "agreements" / f"{doc_id}.md").write_text(text, encoding="utf-8")
    meta = {"statement": 3, "seed": 0, "as_of_date": "2026-11-30", "params": {"auto_file_limit_inr": 200000}}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder


def _term(
    agreement_id: str,
    retailer: str,
    stores: list[str],
    products: list[str],
    mechanic: str,
    start: str,
    end: str,
    fee: str,
    threshold: str,
    share: str | None,
    code: str,
    provenance: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "agreement_id": agreement_id,
        "retailer_id": retailer,
        "store_ids": stores,
        "product_ids": products,
        "mechanic": mechanic,
        "start_date": start,
        "end_date": end,
        "monthly_fee": fee,
        "threshold_pct": threshold,
        "agreed_share_pct": share,
        "promo_code": code,
        "provenance": provenance or {},
    }


S3_TERMS = [
    _term("A001", "R001", ["S0001", "S0002", "S0003"], ["P0001"], "display", "2026-07-01", "2026-09-30",
          "120000", "80", None, "NV-R001-26-0001", {"monthly_fee": "A001_amend_1"}),
    _term("A002", "R001", ["S0004", "S0005"], ["P0002"], "price_cut", "2026-08-01", "2026-10-31",
          "60000", "75", None, "NV-R001-26-0002"),
    _term("A003", "R002", ["S0006", "S0007", "S0008", "S0009"], ["P0001", "P0002"], "shelf_placement",
          "2026-07-01", "2026-08-31", "50000", "70", "30", "NV-R002-26-0003"),
    _term("A004", "R003", ["S0010", "S0011", "S0012"], ["P0001"], "display", "2026-09-01", "2026-10-31",
          "70000", "80", None, "NV-R003-26-0004"),
]  # fmt: skip


@pytest.fixture()
def s3_small_dir(tmp_path: Path) -> Path:
    return build_s3_small(tmp_path / "s3_small")


@pytest.fixture()
def s3_small_terms() -> list[dict[str, Any]]:
    return [dict(t) for t in S3_TERMS]


# ---------------------------------------------------------------------------------------------------
# judge_style: another team's conventions (different id style, extra columns, BOM, CRLF, other order)
# ---------------------------------------------------------------------------------------------------
def build_judge_style(folder: Path) -> Path:
    w = {"bom": True, "crlf": True}
    write_csv_file(
        folder, "retailers", ["name", "retailer_id"], [["Bazaar One", "RT-1"], ["Kirana Hub", "RT-2"]], **w
    )
    write_csv_file(
        folder,
        "stores",
        ["store_id", "retailer_id", "region", "cluster", "region_code"],
        [["ST-17", "RT-1", "North", "RT1-DEL-A", "N1"], ["ST-18", "RT-1", "North", "RT1-DEL-A", "N1"],
         ["ST-21", "RT-2", "West", "RT2-PUN-B", "W2"], ["ST-22", "RT-2", "West", "RT2-PUN-B", "W2"]],
        **w,
    )  # fmt: skip
    write_csv_file(
        folder,
        "products",
        ["product_id", "brand", "category", "list_price"],
        [["SKU-1", "NutriVale", "snacks", "25"], ["SKU-2", "NutriVale", "dairy", "55.5"]],
        **w,
    )
    write_csv_file(
        folder,
        "deductions",
        ["deduction_id", "retailer_id", "invoice_id", "date", "period_start", "period_end", "amount",
         "stores_cited", "reference_text", "notes2"],
        [["DED-9", "RT-1", "INV9", "2026-10-03", "2026-09-01", "2026-09-30", "45000", "ST-17|ST-18",
          "AG-0042 sep", "x"],
         ["DED-10", "RT-1", "INV10", "2026-10-04", "2026-09-01", "2026-09-30", "45000", "ST-17|ST-18",
          "promo AG-0042", "y"],
         ["DED-11", "RT-2", "INV11", "2026-10-05", "2026-09-01", "2026-09-30", "15000", "ST-21", "", ""]],
        **w,
    )  # fmt: skip
    write_csv_file(
        folder,
        "visits",
        ["visit_id", "store_id", "date", "display_present", "shelf_share_pct", "promo_price_seen", "out_of_stock",
         "rep_notes"],
        [["VIS-1", "ST-17", "2026-09-04", "true", "", "", "false", "display not put"],
         ["VIS-2", "ST-17", "2026-09-18", "true", "", "", "false", "ok"],
         ["VIS-3", "ST-18", "2026-09-10", "false", "", "", "true", "stock illa"],
         ["VIS-4", "ST-21", "2026-09-11", "", "35", "", "false", ""]],
        **w,
    )  # fmt: skip
    write_csv_file(
        folder,
        "sales_weekly",
        ["week", "store_id", "product_id", "units", "price"],
        [[(date(2026, 8, 3) + timedelta(days=7 * i)).isoformat(), s, "SKU-1", str(10 + i), "25"]
         for i in range(10) for s in ("ST-17", "ST-18")],
        **w,
    )  # fmt: skip
    (folder / "agreements").mkdir(exist_ok=True)
    (folder / "agreements" / "AG-0042.md").write_bytes(
        "\ufeffAgreement AG-0042\r\nRetailer RT-1, stores ST-17 and ST-18, display.\r\n".encode()
    )
    meta = {"statement": 3, "seed": 99, "as_of_date": "2026-10-31", "params": {"auto_file_limit_inr": 200000}}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return folder


JUDGE_TERMS = [
    _term("AG-0042", "RT-1", ["ST-17", "ST-18"], ["SKU-1"], "display", "2026-09-01", "2026-09-30",
          "50000", "50", None, "PC-42"),
]  # fmt: skip


@pytest.fixture()
def judge_style_dir(tmp_path: Path) -> Path:
    return build_judge_style(tmp_path / "judge_style")


@pytest.fixture()
def judge_style_terms() -> list[dict[str, Any]]:
    return [dict(t) for t in JUDGE_TERMS]


# ---------------------------------------------------------------------------------------------------
# The spec 02 chain: raw -> clean -> KPI -> data-quality report (used by integration, conformance and
# performance tests). Effective terms are put in place of spec 03's output.
# ---------------------------------------------------------------------------------------------------
DATA_TABLES = ["retailers", "stores", "products", "deductions", "visits", "sales_weekly"]
ISSUE_TABLES = [
    "issues_capture_raw",
    "issues_standardize_tables",
    "issues_interpret_field_notes",
    "issues_store_observations",
    "issues_promotion_kpis",
]


def run_data_layers(ctx: Context, terms: list[dict[str, Any]]) -> dict[str, Any]:
    """Run the six data-layer blocks in order with the Statement 3 configs. Returns each BlockResult."""
    from blocks.capture_raw.block import CaptureRawInput, CaptureRawSettings
    from blocks.capture_raw.block import run as capture
    from blocks.data_quality_report.block import DataQualityInput, DataQualitySettings
    from blocks.data_quality_report.block import run as report
    from blocks.interpret_field_notes.block import InterpretInput, InterpretSettings
    from blocks.interpret_field_notes.block import run as interpret
    from blocks.promotion_kpis.block import PromotionKpisInput, PromotionKpisSettings
    from blocks.promotion_kpis.block import run as kpis
    from blocks.standardize_tables.block import StandardizeInput, StandardizeSettings
    from blocks.standardize_tables.block import run as standardize
    from blocks.store_observations.block import StoreObservationsInput, StoreObservationsSettings
    from blocks.store_observations.block import run as observe

    results: dict[str, Any] = {}
    capture_settings = CaptureRawSettings.model_validate(layer_settings("capture_raw"))
    capture_input = CaptureRawInput(tables=DATA_TABLES, document_folders=["agreements"])
    results["capture_raw"] = capture(capture_input, capture_settings, ctx)
    schema = StandardizeSettings.model_validate(load_config_file("statement3_schema.yaml"))
    results["standardize_tables"] = standardize(StandardizeInput(tables=DATA_TABLES), schema, ctx)
    notes = InterpretSettings.model_validate(layer_settings("interpret_field_notes"))
    results["interpret_field_notes"] = interpret(InterpretInput(), notes, ctx)
    observations = StoreObservationsSettings.model_validate(layer_settings("store_observations"))
    results["store_observations"] = observe(StoreObservationsInput(), observations, ctx)
    ctx.store.put("clean", "effective_terms", terms)  # stands in for spec 03 (extract + resolve amendments)
    promo = PromotionKpisSettings.model_validate(layer_settings("promotion_kpis"))
    results["promotion_kpis"] = kpis(PromotionKpisInput(), promo, ctx)
    results["data_quality_report"] = report(
        DataQualityInput(issue_tables=ISSUE_TABLES), DataQualitySettings(), ctx
    )
    return results
