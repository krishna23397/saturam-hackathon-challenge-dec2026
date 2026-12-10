"""Scoring helpers. Only `research/eval.py` may call `load_answer_key`; blocks never do."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ANSWER_KEY = Path("_key") / "answer_key.json"


def answer_key_present(data_dir: str | Path) -> bool:
    return (Path(data_dir) / ANSWER_KEY).is_file()


def load_answer_key(data_dir: str | Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((Path(data_dir) / ANSWER_KEY).read_text(encoding="utf-8"))
    return data


def record_id(record: Mapping[str, Any], id_fields: Sequence[str]) -> tuple[str, ...]:
    return tuple(str(record[f]) for f in id_fields)


def index_by(
    records: Iterable[Mapping[str, Any]], id_fields: Sequence[str]
) -> dict[tuple[str, ...], dict[str, Any]]:
    index: dict[tuple[str, ...], dict[str, Any]] = {}
    for rec in records:
        key = record_id(rec, id_fields)
        if key in index:
            raise ValueError(f"duplicate record id: {key}")
        index[key] = dict(rec)
    return index


def same_set(a: Iterable[Any], b: Iterable[Any]) -> bool:
    """List fields are compared as sets (handbook section 5.3)."""
    return {str(x) for x in a} == {str(x) for x in b}


def _decimal(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def within_pct(actual: Any, expected: Any, pct: float = 1.0) -> bool:
    """True when `actual` is within `pct` percent of `expected`. An expected 0 requires exactly 0."""
    a, e = _decimal(actual), _decimal(expected)
    if a is None or e is None:
        return False
    if e == 0:
        return a == 0
    return abs(a - e) <= abs(e) * Decimal(str(pct)) / Decimal(100)


def ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0
