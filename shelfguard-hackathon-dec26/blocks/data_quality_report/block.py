"""data_quality_report: merge every block's data-quality issues and link them to affected deductions.

Affected deductions are derived structurally, never by a business finding:
- an issue on a deduction affects that deduction;
- an issue on a store affects deductions citing that store;
- an issue on a visit affects deductions citing the visit's store for the visit's month;
- an issue on an agreement document (or its terms) affects deductions whose reference text names it.

The report is data: the runner writes it to a file. Business situations (duplicates, wrong stores, low
coverage) are not data-quality issues and never appear here unless a technical defect was found.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from pydantic import Field, ValidationError, field_validator

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context

from .quality import QualityIssue, issue

NAME = "data_quality_report"


class DataQualityInput(BlockInput):
    issue_tables: list[str]
    deductions_table: str = "deductions"
    visits_table: str = "visits"
    quarantine_table: str = "quarantine"
    output_table: str = "data_quality_issues"


class DataQualitySettings(BlockSettings):
    deduction_sources: list[str] = Field(default_factory=lambda: ["deductions"])
    store_sources: list[str] = Field(default_factory=lambda: ["stores"])
    visit_sources: list[str] = Field(default_factory=lambda: ["visits", "visits_interpreted"])
    document_sources: list[str] = Field(
        default_factory=lambda: ["agreements", "documents", "effective_terms"]
    )
    amendment_pattern: str = r"^(?P<base>.+)_amend_(?P<n>\d+)$"
    stores_field: str = "stores_cited"
    month_field: str = "month"
    reference_field: str = "reference_text_raw"
    visit_store_field: str = "store_id"
    visit_month_field: str = "month"

    @field_validator("amendment_pattern")
    @classmethod
    def _has_base(cls, value: str) -> str:
        if "base" not in re.compile(value).groupindex:
            raise ValueError("amendment_pattern needs a named group 'base'")
        return value


class DataQualityOutput(BlockOutput):
    total_issues: int
    by_severity: dict[str, int]
    by_check: dict[str, int]
    by_source: dict[str, int]
    quarantined: int
    deductions_with_errors: list[str]
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


class _Linker:
    """Finds the deductions an issue touches, from clean deductions and visits only."""

    def __init__(
        self, deductions: list[dict[str, Any]], visits: list[dict[str, Any]], s: DataQualitySettings
    ) -> None:
        self.settings = s
        self.deductions = deductions
        self.visit_place = {
            str(v.get("_evidence_id", "")): (
                str(v.get(s.visit_store_field) or ""),
                str(v.get(s.visit_month_field) or ""),
            )
            for v in visits
        }
        self.amendment = re.compile(s.amendment_pattern)

    @staticmethod
    def _id(row: dict[str, Any]) -> str:
        return str(row.get("_evidence_id") or row.get("deduction_id") or "")

    def _citing(self, store: str, month: str | None) -> list[str]:
        found = []
        for row in self.deductions:
            cited = row.get(self.settings.stores_field) or []
            if store in cited and (month is None or row.get(self.settings.month_field) == month):
                found.append(self._id(row))
        return found

    def _naming(self, document_id: str) -> list[str]:
        match = self.amendment.match(document_id)
        base = match.group("base") if match else document_id
        token = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(base)}(?![A-Za-z0-9_])", re.IGNORECASE)
        return [
            self._id(r)
            for r in self.deductions
            if token.search(str(r.get(self.settings.reference_field) or ""))
        ]

    def affected(self, item: QualityIssue) -> list[str]:
        rid = item.record_id
        if not rid:
            return []
        s = self.settings
        if item.source in s.deduction_sources:
            return [rid]
        if item.source in s.store_sources:
            return self._citing(rid.strip(), None)
        if item.source in s.visit_sources:
            store, month = self.visit_place.get(rid, ("", ""))
            return self._citing(store, month) if store and month else []
        if item.source in s.document_sources:
            return self._naming(rid.strip())
        return []


def run(inp: DataQualityInput, settings: DataQualitySettings, ctx: Context) -> BlockResult[DataQualityOutput]:
    """Merge issue tables, de-duplicate by issue id, link affected deductions and summarise."""
    record = ctx.new_record(NAME)
    own: list[QualityIssue] = []
    complete = True
    collected: list[QualityIssue] = []
    for table in inp.issue_tables:
        if not ctx.store.has("kpi", table):
            complete = False
            own.append(
                issue("warning", "missing_source", table, f"kpi.{table} was not built; its issues are absent")
            )
            continue
        record.read(f"kpi.{table}")
        for row in ctx.store.get("kpi", table):
            try:
                collected.append(QualityIssue.model_validate(row))
            except ValidationError:
                own.append(
                    issue("error", "invalid_issue_row", table, "an issue row does not match the issue model")
                )

    deductions = (
        ctx.store.get("clean", inp.deductions_table) if ctx.store.has("clean", inp.deductions_table) else []
    )
    visits = ctx.store.get("clean", inp.visits_table) if ctx.store.has("clean", inp.visits_table) else []
    linker = _Linker(deductions, visits, settings)

    merged: dict[str, QualityIssue] = {}
    for item in collected + own:
        linked = sorted(set(item.affected_deduction_ids) | set(linker.affected(item)))
        if item.issue_id in merged:
            previous = merged[item.issue_id]
            union = sorted(set(previous.affected_deduction_ids) | set(linked))
            merged[item.issue_id] = previous.model_copy(update={"affected_deduction_ids": union})
        else:
            merged[item.issue_id] = item.model_copy(update={"affected_deduction_ids": linked})
    issues = sorted(
        merged.values(),
        key=lambda i: ({"error": 0, "warning": 1, "info": 2}[i.severity], i.source, i.check, i.record_id),
    )

    quarantined = (
        len(ctx.store.get("clean", inp.quarantine_table))
        if ctx.store.has("clean", inp.quarantine_table)
        else 0
    )
    with_errors = sorted({d for i in issues if i.severity == "error" for d in i.affected_deduction_ids})
    ctx.store.put("kpi", inp.output_table, [i.model_dump() for i in issues])
    record.wrote(f"kpi.{inp.output_table}", "store", performed=True)
    by_severity = {s: sum(1 for i in issues if i.severity == s) for s in ("error", "warning", "info")}
    record.decide("data_quality", "complete" if complete else "incomplete", f"{by_severity}")
    output = DataQualityOutput(
        total_issues=len(issues),
        by_severity=by_severity,
        by_check=dict(sorted(Counter(i.check for i in issues).items())),
        by_source=dict(sorted(Counter(i.source for i in issues).items())),
        quarantined=quarantined,
        deductions_with_errors=with_errors,
        complete=complete,
        issues=issues,
    )
    return BlockResult(output, record)
