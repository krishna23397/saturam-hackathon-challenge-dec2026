"""Task 2.6: the notes lexicon validates itself (spec 02 DE-R5.2, conformance E6)."""

from __future__ import annotations

import pytest

from blocks.interpret_field_notes.block import InterpretSettings, NoteReader
from conftest import layer_settings

SETTINGS = InterpretSettings.model_validate(layer_settings("interpret_field_notes"))
READER = NoteReader(SETTINGS.lexicon)
NEGATIVE = {"negative_display", "negative_price"}


@pytest.mark.parametrize("entry", SETTINGS.lexicon.entries, ids=lambda e: f"{e.signal}:{e.pattern}")
def test_every_example_matches_its_own_signal(entry: object) -> None:
    from blocks.interpret_field_notes.block import LexiconEntry

    assert isinstance(entry, LexiconEntry)
    assert entry.signal in {e.signal for e in READER.matches(entry.example)}


@pytest.mark.parametrize("note", SETTINGS.lexicon.positive_examples)
def test_positive_examples_never_trigger_a_negative(note: str) -> None:
    assert not ({e.signal for e in READER.matches(note)} & NEGATIVE)


@pytest.mark.parametrize(
    ("note", "signal"),
    [("no end-cap set up", "negative_display"), ("regular price on shelf", "negative_price")],
)
def test_statement_examples_are_negative(note: str, signal: str) -> None:
    """Statement 3 p2 names these two examples explicitly."""
    assert signal in {e.signal for e in READER.matches(note)}


def test_all_four_languages_are_covered() -> None:
    for signal in NEGATIVE:
        langs = {e.lang for e in SETTINGS.lexicon.entries if e.signal == signal}
        assert {"en", "broken", "mixed", "ta"} <= langs, signal


def test_override_rules_cover_display_and_price_only() -> None:
    assert {r.checkbox_field for r in SETTINGS.override_rules} == {"display_present", "promo_price_seen"}
