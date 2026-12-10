"""interpret_field_notes behaviour: one-way override, preserved originals, ambiguity, multilingual notes."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.interpret_field_notes.block import InterpretInput, InterpretSettings, NoteReader, run
from conftest import CtxFactory, layer_settings
from contract.block import Context


@pytest.fixture()
def settings() -> InterpretSettings:
    return InterpretSettings.model_validate(layer_settings("interpret_field_notes"))


def visit(
    vid: str, note: str | None, display: bool | None = True, price: bool | None = True
) -> dict[str, Any]:
    return {
        "visit_id": vid,
        "store_id": "S0001",
        "month": "2026-08",
        "display_present": display,
        "promo_price_seen": price,
        "shelf_share_pct": Decimal("12"),
        "out_of_stock": False,
        "rep_notes": None if note is None else " ".join(note.split()),
        "rep_notes_raw": "" if note is None else note,
        "_evidence_id": vid,
    }


def interpret(
    ctx: Context, settings: InterpretSettings, rows: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    ctx.store.put("clean", "visits", rows)
    run(InterpretInput(), settings, ctx)
    return {r["visit_id"]: r for r in ctx.store.get("clean", "visits_interpreted")}


def test_negative_note_turns_true_checkbox_false_and_keeps_original(
    tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings
) -> None:
    out = interpret(make_ctx(tmp_path), settings, [visit("V1", "No end-cap set up today", price=False)])["V1"]
    assert out["display_present"] is True  # original checkbox preserved
    assert out["display_effective"] is False and out["notes_contradict_display"] is True
    assert out["price_effective"] is False and out["notes_contradict_price"] is False  # was already false
    assert out["note_matched_terms"] == ["no end-cap set up"]
    assert out["rep_notes_raw"] == "No end-cap set up today"


@pytest.mark.parametrize("checkbox", [False, None])
def test_override_never_turns_false_or_empty_into_true(
    tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings, checkbox: bool | None
) -> None:
    out = interpret(make_ctx(tmp_path), settings, [visit("V1", "display irukku", display=checkbox)])["V1"]
    assert out["display_effective"] is checkbox and out["notes_contradict_display"] is False


def test_shelf_share_and_stock_are_never_overridden(
    tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings
) -> None:
    out = interpret(make_ctx(tmp_path), settings, [visit("V1", "stock illa, display illa")])["V1"]
    assert out["shelf_share_pct"] == Decimal("12") and out["out_of_stock"] is False
    assert out["display_effective"] is False and "stock" in out["note_signals"]


@pytest.mark.parametrize(
    ("note", "field", "language"),
    [
        ("காட்சி அமைக்கவில்லை", "display_effective", "ta"),
        ("display illa sir", "display_effective", "mixed"),
        ("display not put", "display_effective", "en"),
        ("Regular price on shelf", "price_effective", "en"),
        ("வழக்கமான விலை தான்", "price_effective", "ta"),
        ("offer price illa", "price_effective", "mixed"),
        ("normal price only", "price_effective", "en"),
        ("டிஸ்ப்ளே இல்லை but stock ok", "display_effective", "mixed"),
    ],
)
def test_multilingual_negative_notes(
    tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings, note: str, field: str, language: str
) -> None:
    out = interpret(make_ctx(tmp_path), settings, [visit("V1", note)])["V1"]
    assert out[field] is False
    assert out["note_language"] == language


def test_ambiguous_notes_never_override_and_are_flagged(
    tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings
) -> None:
    rows = [visit("V1", "display partly done"), visit("V2", "display irukku but display illa near billing")]
    out = interpret(make_ctx(tmp_path), settings, rows)
    for vid in ("V1", "V2"):
        assert out[vid]["display_effective"] is True and out[vid]["note_needs_review"] is True
        assert "ambiguous" in out[vid]["note_signals"]


def test_longer_negative_phrase_is_not_also_read_as_positive(settings: InterpretSettings) -> None:
    matched = NoteReader(settings.lexicon).matches("no end-cap set up")
    assert {e.signal for e in matched} == {"negative_display"}


def test_empty_and_unmatched_notes(tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings) -> None:
    out = interpret(
        make_ctx(tmp_path), settings, [visit("V1", None), visit("V2", "met the owner, spoke about stock")]
    )
    assert out["V1"]["note_signals"] == ["none"] and out["V1"]["display_effective"] is True
    assert out["V2"]["note_signals"] == ["unmatched"] and out["V2"]["display_effective"] is True


def test_summary_counts_and_missing_input(
    tmp_path: Path, make_ctx: CtxFactory, settings: InterpretSettings
) -> None:
    ctx = make_ctx(tmp_path)
    ctx.store.put(
        "clean", "visits", [visit("V1", "no display"), visit("V2", "price illa"), visit("V3", "all good")]
    )
    result = run(InterpretInput(), settings, ctx)
    assert result.output.overrides == {"display_effective": 1, "price_effective": 1}
    assert result.output.visits == 3 and result.output.lexicon_version == settings.lexicon.version
    empty = run(InterpretInput(visits_table="missing"), settings, make_ctx(tmp_path / "x"))
    assert empty.output.visits == 0 and empty.output.issues[0].check == "missing_source"
