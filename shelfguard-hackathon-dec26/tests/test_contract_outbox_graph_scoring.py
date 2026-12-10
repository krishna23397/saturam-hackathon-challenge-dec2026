"""Outbox (dry run, idempotency), graph queries, run record and scoring helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from contract.graph import Graph
from contract.outbox import Outbox, OutboxConflict
from contract.records import RunRecord
from contract.scoring import answer_key_present, index_by, ratio, same_set, within_pct


def test_dry_run_plans_but_writes_nothing(tmp_path: Path) -> None:
    box = Outbox(tmp_path / "outbox", dry_run=True)
    assert box.write("disputes", "D001", {"amount": 100}) is None
    assert box.planned == ["disputes/D001.json"]
    assert not (tmp_path / "outbox").exists() and box.written() == []


def test_live_write_is_idempotent_and_refuses_conflicts(tmp_path: Path) -> None:
    box = Outbox(tmp_path / "outbox", dry_run=False)
    first = box.write("disputes", "D001", {"amount": 100})
    assert first is not None and first.is_file()
    assert box.write("disputes", "D001", {"amount": 100}) == first
    with pytest.raises(OutboxConflict):
        box.write("disputes", "D001", {"amount": 999})
    assert box.written() == ["disputes/D001.json"]


@pytest.mark.parametrize("name", ["../escape", "a/b", "", ".hidden"])
def test_outbox_rejects_unsafe_names(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError):
        Outbox(tmp_path, dry_run=False).write("disputes", name, {})


def test_graph_relations_and_kind_conflict() -> None:
    g = Graph()
    g.add_node("R001", "retailer", name="MetroBasket")
    g.add_node("S001", "store", cluster="R001-BLR-East")
    g.add_node("S002", "store")
    g.add_edge("R001", "has_store", "S002")
    g.add_edge("R001", "has_store", "S001")
    assert g.neighbors("R001", "has_store") == ["S001", "S002"]
    assert g.neighbors("S001", "has_store", direction="in") == ["R001"]
    assert [n.id for n in g.nodes("store")] == ["S001", "S002"] and len(g) == 3
    with pytest.raises(ValueError):
        g.add_node("S001", "retailer")
    with pytest.raises(KeyError):
        g.add_edge("R001", "has_store", "S999")


def test_run_record_accumulates() -> None:
    rec = RunRecord(block="b")
    rec.read("deductions.csv")
    rec.read("deductions.csv")
    rec.wrote("disputes/D001.json", "outbox", performed=False)
    rec.model_call(10, 5, 0.02)
    rec.decide("D001", "invalid", "duplicate")
    assert rec.reads == ["deductions.csv"] and rec.writes[0].performed is False
    assert (rec.model_calls, rec.input_tokens, rec.output_tokens) == (1, 10, 5)


def test_scoring_helpers(tmp_path: Path) -> None:
    assert same_set(["A1", "A2"], ["A2", "A1"]) and not same_set(["A1"], [])
    assert within_pct(101, 100) and not within_pct(102, 100)
    assert within_pct(0, 0) and not within_pct(1, 0) and not within_pct("x", 1)
    assert ratio(1, 0) == 0.0 and ratio(1, 4) == 0.25
    assert index_by([{"deduction_id": "D1"}], ["deduction_id"]) == {("D1",): {"deduction_id": "D1"}}
    with pytest.raises(ValueError):
        index_by([{"deduction_id": "D1"}, {"deduction_id": "D1"}], ["deduction_id"])
    assert not answer_key_present(tmp_path)
