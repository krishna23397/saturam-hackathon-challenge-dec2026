"""DataStore behaviour: raw reads, run-scoped layers, and refusal of the answer key (R3.3)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from contract.store import DataStore, KeyAccessError, StorePathError


@pytest.fixture()
def data_dir(tmp_path: Path) -> Path:
    (tmp_path / "deductions.csv").write_text("deduction_id,amount\nD001,100\nD002,\n", encoding="utf-8")
    (tmp_path / "agreements").mkdir()
    (tmp_path / "agreements" / "A001.md").write_text("Monthly fee INR 100000", encoding="utf-8")
    (tmp_path / "agreements" / "A001_amend_1.md").write_text("Fee changed", encoding="utf-8")
    (tmp_path / "meta.json").write_text(json.dumps({"statement": 3, "params": {}}), encoding="utf-8")
    (tmp_path / "_key").mkdir()
    (tmp_path / "_key" / "answer_key.json").write_text("{}", encoding="utf-8")
    return tmp_path


def test_reads_table_keeping_empty_cells(data_dir: Path) -> None:
    rows = DataStore(data_dir).read_table("deductions")
    assert rows == [{"deduction_id": "D001", "amount": "100"}, {"deduction_id": "D002", "amount": ""}]


def test_lists_and_reads_documents(data_dir: Path) -> None:
    store = DataStore(data_dir)
    assert store.list_documents("agreements") == ["A001", "A001_amend_1"]
    assert "100000" in store.read_document("agreements", "A001")
    assert store.access_log == ["agreements/A001.md"]


def test_reads_meta(data_dir: Path) -> None:
    assert DataStore(data_dir).read_meta()["statement"] == 3


@pytest.mark.parametrize(
    "call",
    [
        lambda s: s.read_table("_key/answer_key"),
        lambda s: s.read_document("_key", "answer_key"),
        lambda s: s.list_documents("_key"),
        lambda s: s.read_document("agreements/../_key", "answer_key"),
        lambda s: s.read_table("_KEY/answer_key"),
    ],
)
def test_refuses_answer_key(data_dir: Path, call: Callable[[DataStore], object]) -> None:
    store = DataStore(data_dir)
    with pytest.raises(KeyAccessError):
        call(store)


def test_refuses_paths_outside_data_dir(data_dir: Path) -> None:
    with pytest.raises(StorePathError):
        DataStore(data_dir / "agreements").read_table("../deductions")


def test_layers_are_run_scoped_and_copied(data_dir: Path) -> None:
    store = DataStore(data_dir)
    rows = [{"deduction_id": "D001"}]
    store.put("clean", "deductions", rows)
    rows[0]["deduction_id"] = "changed"
    assert store.get("clean", "deductions") == [{"deduction_id": "D001"}]
    assert store.has("clean", "deductions") and not store.has("kpi", "deductions")
    with pytest.raises(KeyError):
        store.get("kpi", "compliance")
    assert not DataStore(data_dir).has("clean", "deductions")
