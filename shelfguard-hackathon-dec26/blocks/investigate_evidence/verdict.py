"""The agent's structured verdict and the code that verifies it before the run accepts it (AG-R4, AG-R6.3).

Untrusted output: parsed as JSON, validated with pydantic, then checked against the data. Every cited id
must exist, every quote must be an exact substring of the cited record, and a confirm must cite every
matched agreement and the deduction (S p4 evidence ids). The agent can only confirm or escalate.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Citation(_Model):
    source: Literal["deductions", "agreements", "visits", "stores", "sales_weekly"]
    id: str
    quote: str | None = None


class NoteReading(_Model):
    visit_id: str
    reading: Literal["negative_display", "negative_price", "not_negative"]
    quote: str  # copied exactly from the note


class Verdict(_Model):
    deduction_id: str
    verdict: Literal["confirm", "escalate"]
    reason: str = Field(min_length=3, max_length=600)
    note_readings: list[NoteReading] = Field(default_factory=list)
    evidence: list[Citation] = Field(default_factory=list)


def parse(text: str | None) -> tuple[Verdict | None, list[str]]:
    body = (text or "").strip()
    if body.startswith("```"):
        body = body.strip("`")
        body = body[body.find("{") :] if "{" in body else body
    try:
        data: Any = json.loads(body)
    except json.JSONDecodeError as exc:
        return None, [f"final answer is not JSON: {exc.msg}"]
    try:
        return Verdict.model_validate(data), []
    except ValidationError as exc:
        return None, [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]


def verify(
    v: Verdict,
    *,
    deduction_id: str,
    agreement_ids: list[str],
    records: Mapping[str, Mapping[str, str]],
) -> list[str]:
    """`records[source][id]` is the searchable text of each record (for quote checks)."""
    problems: list[str] = []
    if v.deduction_id != deduction_id:
        problems.append(f"verdict is for {v.deduction_id}, expected {deduction_id}")
    for c in v.evidence:
        text = records.get(c.source, {}).get(c.id)
        if text is None:
            problems.append(f"cited {c.source}/{c.id} does not exist")
        elif c.quote and c.quote not in text:
            problems.append(f"quote for {c.source}/{c.id} is not in the record")
    for r in v.note_readings:
        note = records.get("visits", {}).get(r.visit_id)
        if note is None:
            problems.append(f"note reading for unknown visit {r.visit_id}")
        elif r.quote not in note:
            problems.append(f"note quote for {r.visit_id} is not in the note")
    if v.verdict == "confirm":
        cited = {(c.source, c.id) for c in v.evidence}
        if ("deductions", deduction_id) not in cited:
            problems.append("a confirm must cite the deduction")
        missing = [a for a in agreement_ids if ("agreements", a) not in cited]
        if missing:
            problems.append(f"a confirm must cite every matched agreement: missing {missing}")
    return problems
