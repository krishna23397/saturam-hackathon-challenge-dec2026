"""Data-quality issue record.

Copied into each block that reports issues: blocks never import each other (handbook section 4, rule 3).
"""

from __future__ import annotations

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["error", "warning", "info"]


class QualityIssue(BaseModel):
    """A genuine technical defect or note about the data. Never a business finding."""

    model_config = ConfigDict(extra="forbid")

    issue_id: str
    severity: Severity
    check: str
    source: str
    record_id: str = ""
    field: str = ""
    raw_value: str = ""
    message: str
    affected_deduction_ids: list[str] = Field(default_factory=list)
    status: Literal["open"] = "open"


def issue(
    severity: Severity,
    check: str,
    source: str,
    message: str,
    *,
    record_id: str = "",
    field: str = "",
    raw_value: str = "",
) -> QualityIssue:
    """Build an issue with a deterministic id (same defect, same id, across runs)."""
    key = f"{check}|{source}|{record_id}|{field}|{raw_value}"
    return QualityIssue(
        issue_id=hashlib.sha256(key.encode("utf-8")).hexdigest()[:12],
        severity=severity,
        check=check,
        source=source,
        record_id=record_id,
        field=field,
        raw_value=raw_value[:200],
        message=message,
    )
