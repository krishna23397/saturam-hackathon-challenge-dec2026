"""interpret_field_notes: read free-text field notes against a lexicon and apply the one-way override.

Binding rule (Statement 3, p2): when the notes say the display or price was not there, the notes win
over the checkbox. This works one way only: notes can turn a TRUE checkbox into false, never the
reverse, and shelf share (and stock) are never overridden.

The original checkbox stays untouched; the effective value is written to a separate field, together
with the matched lexicon terms (for quoting) and a review flag for ambiguous notes.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any, Literal

from pydantic import Field, field_validator

from contract.block import BlockInput, BlockModel, BlockOutput, BlockResult, BlockSettings, Context

from .quality import QualityIssue, issue

NAME = "interpret_field_notes"


class LexiconEntry(BlockModel):
    signal: str
    lang: str
    pattern: str
    kind: Literal["phrase", "regex"] = "phrase"
    example: str

    @field_validator("pattern")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("pattern must not be blank")
        return value


class NotesLexicon(BlockModel):
    version: str
    entries: list[LexiconEntry]
    positive_examples: list[str] = Field(default_factory=list)


class OverrideRule(BlockModel):
    checkbox_field: str
    effective_field: str
    negative_signal: str
    positive_signal: str
    contradiction_field: str


class InterpretSettings(BlockSettings):
    lexicon: NotesLexicon
    override_rules: list[OverrideRule]
    ambiguous_signal: str = "ambiguous"
    native_script_ranges: list[tuple[int, int]] = Field(default_factory=list)
    native_lang: str = "native"
    romanized_lang: str = "mixed"


class InterpretInput(BlockInput):
    visits_table: str = "visits"
    output_table: str = "visits_interpreted"
    notes_field: str = "rep_notes"
    id_field: str = "visit_id"
    issues_table: str = "issues_interpret_field_notes"


class InterpretOutput(BlockOutput):
    visits: int
    overrides: dict[str, int]
    needs_review: int
    signals: dict[str, int]
    lexicon_version: str
    issues: list[QualityIssue] = Field(default_factory=list)


def normalize(text: str) -> str:
    """NFC, case-folded, whitespace collapsed. Used for matching only; the original is kept."""
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


class NoteReader:
    """Lexicon matcher. A longer match swallows any shorter match inside it, so
    "no end-cap set up" (negative) is not also read as "end-cap set up" (positive)."""

    def __init__(self, lexicon: NotesLexicon) -> None:
        self._compiled: list[tuple[re.Pattern[str], LexiconEntry]] = []
        for entry in lexicon.entries:
            phrase = normalize(entry.pattern)
            if entry.kind == "regex":
                regex = re.compile(entry.pattern, re.IGNORECASE)
            elif phrase.isascii():
                regex = re.compile(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])")
            else:  # non-Latin scripts: plain substring (word boundaries are unreliable for combining marks)
                regex = re.compile(re.escape(phrase))
            self._compiled.append((regex, entry))

    def matches(self, note: str) -> list[LexiconEntry]:
        text = normalize(note)
        found: list[tuple[int, int, LexiconEntry]] = []
        for regex, entry in self._compiled:
            found += [(m.start(), m.end(), entry) for m in regex.finditer(text)]
        # Keep only the longest match over any span: "no end-cap set up" swallows both "no end-cap"
        # (same signal, cleaner quote) and "end-cap set up" (positive, which would be wrong).
        kept = [
            a
            for a in found
            if not any(b[0] <= a[0] and a[1] <= b[1] and (b[1] - b[0]) > (a[1] - a[0]) for b in found)
        ]
        unique: dict[tuple[str, str], LexiconEntry] = {}
        for _, _, entry in kept:
            unique[(entry.signal, entry.pattern)] = entry
        return list(unique.values())


def _language(note: str, matched: list[LexiconEntry], settings: InterpretSettings) -> str:
    if not note.strip():
        return "unknown"
    native = any(lo <= ord(ch) <= hi for ch in note for lo, hi in settings.native_script_ranges)
    latin = any(ch.isascii() and ch.isalpha() for ch in note)
    if native:
        return "mixed" if latin else settings.native_lang
    if any(e.lang == settings.romanized_lang for e in matched):
        return "mixed"
    return "en" if latin else "unknown"


def interpret_row(
    row: dict[str, Any], note: str | None, reader: NoteReader, settings: InterpretSettings
) -> dict[str, Any]:
    out = dict(row)
    matched = reader.matches(note) if note else []
    signals = sorted({e.signal for e in matched})
    explicit_ambiguous = settings.ambiguous_signal in signals
    review = explicit_ambiguous
    for rule in settings.override_rules:
        negative = rule.negative_signal in signals
        positive = rule.positive_signal in signals
        conflicting = negative and positive
        review = review or conflicting
        checkbox = row.get(rule.checkbox_field)
        flip = checkbox is True and negative and not conflicting and not explicit_ambiguous
        out[rule.effective_field] = False if flip else checkbox  # one way only: never False/None -> True
        out[rule.contradiction_field] = flip
    if review and settings.ambiguous_signal not in signals:
        signals.append(settings.ambiguous_signal)
    if not note or not note.strip():
        signals = ["none"]
    elif not matched:
        signals = ["unmatched"]
    out["note_signals"] = signals
    out["note_matched_terms"] = sorted({e.pattern for e in matched})
    out["note_language"] = _language(note or "", matched, settings)
    out["note_needs_review"] = review
    return out


def run(inp: InterpretInput, settings: InterpretSettings, ctx: Context) -> BlockResult[InterpretOutput]:
    """Add effective checkbox values and note signals to every visit; originals are preserved."""
    record = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    if not ctx.store.has("clean", inp.visits_table):
        issues.append(
            issue("error", "missing_source", inp.visits_table, f"clean.{inp.visits_table} not built")
        )
        ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
        empty = InterpretOutput(
            visits=0,
            overrides={},
            needs_review=0,
            signals={},
            lexicon_version=settings.lexicon.version,
            issues=issues,
        )
        return BlockResult(empty, record)
    visits = ctx.store.get("clean", inp.visits_table)
    record.read(f"clean.{inp.visits_table}")
    reader = NoteReader(settings.lexicon)
    out_rows: list[dict[str, Any]] = []
    signal_counts: Counter[str] = Counter()
    for row in visits:
        raw_note = row.get(f"{inp.notes_field}_raw", row.get(inp.notes_field))
        note = raw_note if isinstance(raw_note, str) else None
        result = interpret_row(row, note, reader, settings)
        signal_counts.update(result["note_signals"])
        out_rows.append(result)
    ctx.store.put("clean", inp.output_table, out_rows)
    record.wrote(f"clean.{inp.output_table}", "store", performed=True)
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    overrides = {
        rule.effective_field: sum(1 for v in out_rows if v[rule.contradiction_field])
        for rule in settings.override_rules
    }
    review = sum(1 for v in out_rows if v["note_needs_review"])
    record.decide("notes", "interpreted", f"overrides={overrides} review={review}")
    output = InterpretOutput(
        visits=len(out_rows),
        overrides=overrides,
        needs_review=review,
        signals=dict(sorted(signal_counts.items())),
        lexicon_version=settings.lexicon.version,
        issues=issues,
    )
    return BlockResult(output, record)
