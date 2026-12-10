"""build_graph behaviour: relations equal the clean tables; dangling references are reported."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from blocks.build_graph.block import BuildGraphInput, BuildGraphSettings, run
from conftest import CtxFactory
from contract.block import Context


def ctx_with(make_ctx: CtxFactory, tmp_path: Path) -> Context:
    ctx = make_ctx(tmp_path / "g")
    ctx.store.put("clean", "retailers", [{"retailer_id": "R1", "name": "MetroBasket"}])
    ctx.store.put("clean", "stores", [
        {"store_id": "S1", "retailer_id": "R1", "region": "South", "cluster": "R1-BLR-East"},
        {"store_id": "S2", "retailer_id": "R1", "region": "South", "cluster": "R1-BLR-East"},
        {"store_id": "S3", "retailer_id": "R1", "region": "South", "cluster": "R1-BLR-West"},
    ])  # fmt: skip
    ctx.store.put("clean", "products", [{"product_id": "P1", "brand": "B", "category": "snacks"}])
    ctx.store.put("clean", "effective_terms", [
        {"agreement_id": "A1", "retailer_id": "R1", "store_ids": ["S1", "S2"], "product_ids": ["P1"],
         "mechanic": "display", "cluster": "R1-BLR-East", "start_date": dt.date(2026, 8, 1)},
        {"agreement_id": "A2", "retailer_id": "R1", "store_ids": ["S3", "S9"], "product_ids": ["P1"],
         "mechanic": "price_cut", "cluster": None},
    ])  # fmt: skip
    ctx.store.put(
        "clean", "deductions", [{"deduction_id": "D1", "retailer_id": "R1", "stores_cited": ["S1"]}]
    )
    ctx.store.put("clean", "deduction_matches", [{"deduction_id": "D1", "agreement_ids": ["A1"]}])
    return ctx


def test_relations_follow_the_clean_tables(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = ctx_with(make_ctx, tmp_path)
    result = run(BuildGraphInput(), BuildGraphSettings(), ctx)
    g = ctx.graph
    assert g.neighbors("cluster:R1-BLR-East", "in_cluster", "in") == ["store:S1", "store:S2"]
    assert g.neighbors("agreement:A1", "covers_store") == ["store:S1", "store:S2"]
    assert g.neighbors("store:S1", "covers_store", "in") == ["agreement:A1"]
    assert g.neighbors("deduction:D1", "claims_under") == ["agreement:A1"]
    assert g.neighbors("retailer:R1", "has_store") == ["store:S1", "store:S2", "store:S3"]
    assert result.output.nodes == {
        "agreement": 2, "cluster": 2, "deduction": 1, "product": 1, "retailer": 1, "store": 3,
    }  # fmt: skip
    assert result.output.complete


def test_unknown_references_are_reported_not_invented(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = ctx_with(make_ctx, tmp_path)
    result = run(BuildGraphInput(), BuildGraphSettings(), ctx)
    assert not ctx.graph.has("store:S9")
    assert any(i.check == "dangling_reference" and "store:S9" in i.message for i in result.output.issues)


def test_missing_tables_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    result = run(BuildGraphInput(), BuildGraphSettings(), make_ctx(tmp_path / "e"))
    assert result.output.complete is False and result.output.edges == 0
