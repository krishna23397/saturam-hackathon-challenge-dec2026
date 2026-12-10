"""Contract extension D2-1 (spec 02): write-once raw layer, headers, BOM/CRLF tolerance, ragged rows."""

from __future__ import annotations

from pathlib import Path

import pytest

from contract.store import DataStore, KeyAccessError, LayerWriteError


def test_raw_layer_is_write_once_but_clean_and_kpi_can_be_rebuilt(tmp_path: Path) -> None:
    store = DataStore(tmp_path)
    store.put("raw", "deductions", [{"deduction_id": "D1"}])
    with pytest.raises(LayerWriteError):
        store.put("raw", "deductions", [{"deduction_id": "changed"}])
    assert store.get("raw", "deductions") == [{"deduction_id": "D1"}]
    store.put("clean", "deductions", [{"deduction_id": "D1"}])
    store.put("clean", "deductions", [{"deduction_id": "D1", "month": "2026-08"}])
    assert store.tables("raw") == ["deductions"] and store.tables("clean") == ["deductions"]
    assert store.tables("kpi") == []


def test_bom_and_crlf_are_tolerated(tmp_path: Path) -> None:
    (tmp_path / "stores.csv").write_bytes("\ufeffstore_id,retailer_id\r\nS1,R1\r\n".encode())
    store = DataStore(tmp_path)
    assert store.table_columns("stores") == ["store_id", "retailer_id"]
    assert store.read_table("stores") == [{"store_id": "S1", "retailer_id": "R1"}]


def test_header_of_empty_table(tmp_path: Path) -> None:
    (tmp_path / "visits.csv").write_text("visit_id,store_id\n", encoding="utf-8")
    store = DataStore(tmp_path)
    assert store.table_columns("visits") == ["visit_id", "store_id"]
    assert store.read_table("visits") == []


def test_ragged_rows_keep_every_value(tmp_path: Path) -> None:
    (tmp_path / "t.csv").write_text("a,b\n1,2,3,4\n5\n", encoding="utf-8")
    rows = DataStore(tmp_path).read_table("t")
    assert rows[0] == {"a": "1", "b": "2", "": "3|4"}
    assert rows[1] == {"a": "5", "b": ""}


def test_unicode_text_is_verbatim(tmp_path: Path) -> None:
    note = "காட்சி அமைக்கவில்லை, display illa  "
    (tmp_path / "visits.csv").write_text(f'visit_id,rep_notes\nV1,"{note}"\n', encoding="utf-8")
    assert DataStore(tmp_path).read_table("visits")[0]["rep_notes"] == note


def test_header_reader_refuses_answer_key(tmp_path: Path) -> None:
    (tmp_path / "_key").mkdir()
    (tmp_path / "_key" / "answer_key.csv").write_text("x\n", encoding="utf-8")
    with pytest.raises(KeyAccessError):
        DataStore(tmp_path).table_columns("_key/answer_key")
