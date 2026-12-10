"""Task 2.12: the spec 02 chain at statement scale (DE-R10.5). Marked slow: run with `make check-slow`."""

from __future__ import annotations

import json
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from conftest import CtxFactory, run_data_layers, write_csv_file

RETAILERS, STORES_PER_RETAILER, PRODUCTS = 8, 50, 150
AGREEMENTS_PER_RETAILER, STORES_PER_AGREEMENT = 15, 3
MONTHS = ["2026-07", "2026-08", "2026-09", "2026-10"]
DEDUCTION_HEADER = (
    "deduction_id retailer_id invoice_id date period_start period_end amount stores_cited reference_text"
).split()
VISIT_HEADER = (
    "visit_id store_id date display_present shelf_share_pct promo_price_seen out_of_stock rep_notes"
).split()
NOTES = ["display irukku", "no end-cap set up", "regular price on shelf", "", "all good", "price illa"]


def month_end(month: str) -> str:
    first_next = (date.fromisoformat(f"{month}-01") + timedelta(days=32)).replace(day=1)
    return (first_next - timedelta(days=1)).isoformat()


def build_terms(folder: Path, stores: list[str]) -> list[dict[str, Any]]:
    terms: list[dict[str, Any]] = []
    (folder / "agreements").mkdir(parents=True, exist_ok=True)
    for r in range(RETAILERS):
        for k in range(AGREEMENTS_PER_RETAILER):
            aid = f"A{r * AGREEMENTS_PER_RETAILER + k:03d}"
            first = r * STORES_PER_RETAILER + k * STORES_PER_AGREEMENT
            mechanic = ("display", "shelf_placement", "price_cut")[k % 3]
            terms.append(
                {
                    "agreement_id": aid,
                    "retailer_id": f"R{r:03d}",
                    "store_ids": stores[first : first + STORES_PER_AGREEMENT],
                    "product_ids": [f"P{(k * 7 + j) % PRODUCTS:04d}" for j in range(2)],
                    "mechanic": mechanic,
                    "start_date": "2026-07-01",
                    "end_date": "2026-09-30",
                    "monthly_fee": "90000",
                    "threshold_pct": "75",
                    "agreed_share_pct": "30" if mechanic == "shelf_placement" else None,
                    "promo_code": f"NV-{r:03d}-26-{k:04d}",
                    "provenance": {},
                }
            )
            (folder / "agreements" / f"{aid}.md").write_text(f"Agreement {aid}\n", encoding="utf-8")
    return terms


def build_scale(folder: Path) -> list[dict[str, Any]]:
    """400 stores, 150 products, 120 agreements, 600 deductions, 5,000 visits, 400,000 weekly sales rows."""
    stores = [f"S{i:04d}" for i in range(RETAILERS * STORES_PER_RETAILER)]
    write_csv_file(
        folder, "retailers", ["retailer_id", "name"], [[f"R{r:03d}", f"Retailer {r}"] for r in range(8)]
    )
    store_rows = [
        [s, f"R{i // 50:03d}", "South", f"R{i // 50:03d}-C{(i % 50) // 10}"] for i, s in enumerate(stores)
    ]
    write_csv_file(folder, "stores", ["store_id", "retailer_id", "region", "cluster"], store_rows)
    product_rows = [[f"P{p:04d}", "NutriVale", "snacks", "20"] for p in range(PRODUCTS)]
    write_csv_file(folder, "products", ["product_id", "brand", "category", "list_price"], product_rows)
    terms = build_terms(folder, stores)

    deduction_rows = []
    for n in range(600):
        term = terms[n % len(terms)]
        month = MONTHS[(n // len(terms)) % 3]
        stores_cited = "|".join(term["store_ids"])
        reference = f"{term['agreement_id']} fee"
        row = [
            f"D{n + 1:04d}",
            term["retailer_id"],
            f"INV{n:06d}",
            "2026-11-15",
            f"{month}-01",
            month_end(month),
        ]
        deduction_rows.append([*row, "80000", stores_cited, reference])
    write_csv_file(folder, "deductions", DEDUCTION_HEADER, deduction_rows)

    visit_rows = []
    for v in range(5000):
        store, month = stores[v % len(stores)], MONTHS[(v // len(stores)) % 4]
        display, price = "true" if v % 3 else "false", "true" if v % 4 else "false"
        oos = "true" if v % 11 == 0 else "false"
        day = f"{month}-{1 + v % 28:02d}"
        visit_rows.append(
            [f"V{v + 1:05d}", store, day, display, str(20 + v % 25), price, oos, NOTES[v % len(NOTES)]]
        )
    write_csv_file(folder, "visits", VISIT_HEADER, visit_rows)

    sales_rows = []
    weeks = [(date(2026, 3, 2) + timedelta(days=7 * w)).isoformat() for w in range(40)]
    for i, store in enumerate(stores):
        assortment = [f"P{(i + j) % PRODUCTS:04d}" for j in range(25)]
        for week in weeks:
            for j, product in enumerate(assortment):
                sales_rows.append([week, store, product, str(5 + (i + j) % 20), "20"])
    write_csv_file(folder, "sales_weekly", ["week", "store_id", "product_id", "units", "price"], sales_rows)
    meta = {"statement": 3, "seed": 0, "as_of_date": "2026-12-31", "params": {"auto_file_limit_inr": 200000}}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return terms


@pytest.mark.slow
def test_chain_at_statement_scale_runs_under_60_seconds(tmp_path: Path, make_ctx: CtxFactory) -> None:
    terms = build_scale(tmp_path / "scale")
    ctx = make_ctx(tmp_path / "scale")
    started = time.perf_counter()
    results = run_data_layers(ctx, terms)
    elapsed = time.perf_counter() - started
    print(f"\nspec 02 chain at scale: {elapsed:.1f} s")
    assert len(ctx.store.get("clean", "sales_weekly")) == 400_000
    assert len(ctx.store.get("clean", "deductions")) == 600 and len(ctx.store.get("clean", "visits")) == 5000
    assert (
        results["promotion_kpis"].output.agreements == 120 and results["promotion_kpis"].output.overlaps == 0
    )
    assert results["data_quality_report"].output.by_severity["error"] == 0
    assert elapsed < 60.0
