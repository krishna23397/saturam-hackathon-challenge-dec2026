"""standardize_tables: schema-driven typing and validation, raw layer -> clean layer.

Rules (spec 02):
- Raw values are never overwritten: every column `x` sits beside `x_raw` (verbatim).
- An empty cell is None (no value), never False or 0. Bad values become None with an issue.
- Ids stay strings. Joins use the trimmed value; citations use `_evidence_id` (verbatim).
- Only key defects (empty or repeated primary key) are quarantined. Business situations such as
  duplicate deductions or unknown cited stores are kept and, at most, reported.
- No business rule is applied here: no findings, thresholds or coverage comparisons.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from contract.block import BlockInput, BlockModel, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

from .quality import QualityIssue, Severity, issue

NAME = "standardize_tables"
LINEAGE = ("_source", "_record", "_row_sha256", "_evidence_source", "_evidence_id")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
ColumnType = Literal["str", "text", "date", "week", "decimal", "int_or_decimal", "bool3", "list"]


class ColumnSpec(BlockModel):
    type: ColumnType = "str"
    required: bool = False
    required_severity: Severity = "error"
    ref: str | None = None  # "table.column"
    ref_severity: Severity = "error"
    min: Decimal | None = None
    max: Decimal | None = None
    enum: list[str] | None = None
    month_start: bool = False
    month_end_of: str | None = None  # this date must be the last day of that column's month
    id_like: bool = False  # surrounding whitespace is reported (joins trim, citations stay verbatim)


class UniqueOwnerCheck(BlockModel):
    field: str
    owner: str
    severity: Severity = "error"


class ListOwnerCheck(BlockModel):
    list_field: str
    owner_field: str
    ref_table: str
    ref_key: str
    ref_owner: str
    severity: Severity = "warning"


class TableSchema(BlockModel):
    primary_key: list[str]
    columns: dict[str, ColumnSpec]
    derived_month: dict[str, str] = Field(default_factory=dict)
    unique_owner: list[UniqueOwnerCheck] = Field(default_factory=list)
    list_owner: list[ListOwnerCheck] = Field(default_factory=list)
    not_after_as_of: list[str] = Field(default_factory=list)


class MetaChecks(BlockModel):
    statement: int | None = None
    required_params: list[str] = Field(default_factory=list)
    numeric_params: list[str] = Field(default_factory=list)


class StandardizeSettings(BlockSettings):
    schemas: dict[str, TableSchema]
    list_separator: str = "|"
    true_token: str = "true"
    false_token: str = "false"
    meta: MetaChecks = Field(default_factory=MetaChecks)
    documents_table: str | None = "documents"
    documents_source: str = "agreements"


class StandardizeInput(BlockInput):
    tables: list[str]
    include_meta: bool = True
    meta_table: str = "meta"
    issues_table: str = "issues_standardize_tables"
    quarantine_table: str = "quarantine"


class TableCounts(BlockModel):
    table: str
    present: bool
    rows_in: int = 0
    rows_clean: int = 0
    rows_quarantined: int = 0


class StandardizeOutput(BlockOutput):
    tables: list[TableCounts]
    issue_counts: dict[str, int]
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


# ---------------------------------------------------------------------------------------------------
# Value conversion
# ---------------------------------------------------------------------------------------------------
def _parse_date(text: str) -> date | None:
    if not DATE_RE.match(text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _month_end(day: date) -> date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


class _Converter:
    def __init__(self, table: str, settings: StandardizeSettings, issues: list[QualityIssue]) -> None:
        self.table = table
        self.settings = settings
        self.issues = issues

    def note(self, severity: Severity, check: str, message: str, rid: str, col: str, raw: str = "") -> None:
        self.issues.append(
            issue(severity, check, self.table, message, record_id=rid, field=col, raw_value=raw)
        )

    def convert(self, col: str, spec: ColumnSpec, raw: str | None, rid: str, row: dict[str, Any]) -> Any:
        if spec.type == "week":
            row[f"{col}_is_monday"] = False
        if raw is None:
            return None
        if raw.strip() == "":
            if spec.required:
                self.note(spec.required_severity, "missing_value", f"{col} is required but empty", rid, col)
            return None
        if spec.type == "str":
            return self._to_str(col, spec, raw, rid)
        if spec.type == "text":
            return " ".join(unicodedata.normalize("NFC", raw).split())
        if spec.type == "date":
            return self._to_date(col, spec, raw, rid)
        if spec.type == "week":
            return self._to_week(col, spec, raw, rid, row)
        if spec.type == "decimal":
            return self._to_decimal(col, spec, raw, rid)
        if spec.type == "int_or_decimal":
            number = self._to_decimal(col, spec, raw, rid)
            if number is not None and number != number.to_integral_value():
                self.note("info", "fractional_value", f"{col} is fractional", rid, col, raw)
            return number
        if spec.type == "bool3":
            return self._to_bool3(col, raw, rid)
        return self._to_list(col, raw, rid)

    def _to_str(self, col: str, spec: ColumnSpec, raw: str, rid: str) -> str | None:
        value = raw.strip()
        if spec.id_like and value != raw:
            self.note("warning", "id_whitespace", f"{col} has surrounding whitespace", rid, col, raw)
        if spec.enum is not None and value not in spec.enum:
            self.note("error", "invalid_enum", f"{col} must be one of {spec.enum}", rid, col, raw)
            return None
        return value

    def _to_date(self, col: str, spec: ColumnSpec, raw: str, rid: str) -> date | None:
        parsed = _parse_date(raw.strip())
        if parsed is None:
            self.note("error", "invalid_date", f"{col} is not a YYYY-MM-DD date", rid, col, raw)
            return None
        if spec.month_start and parsed.day != 1:
            self.note("error", "not_month_start", f"{col} must be the 1st of a month", rid, col, raw)
        return parsed

    def _to_week(self, col: str, spec: ColumnSpec, raw: str, rid: str, row: dict[str, Any]) -> date | None:
        parsed = self._to_date(col, spec, raw, rid)
        if parsed is not None:
            row[f"{col}_is_monday"] = parsed.weekday() == 0
            if parsed.weekday() != 0:
                self.note("error", "week_not_monday", f"{col} must be a Monday's date", rid, col, raw)
        return parsed

    def _to_decimal(self, col: str, spec: ColumnSpec, raw: str, rid: str) -> Decimal | None:
        text = raw.strip()
        if not NUMBER_RE.match(text):
            self.note("error", "invalid_number", f"{col} is not a number", rid, col, raw)
            return None
        number = Decimal(text)
        too_low = spec.min is not None and number < spec.min
        too_high = spec.max is not None and number > spec.max
        if too_low or too_high:
            self.note("error", "out_of_range", f"{col} outside [{spec.min}, {spec.max}]", rid, col, raw)
            return None
        return number

    def _to_bool3(self, col: str, raw: str, rid: str) -> bool | None:
        token = raw.strip()
        true_token, false_token = self.settings.true_token, self.settings.false_token
        if token == true_token:
            return True
        if token == false_token:
            return False
        folded = token.casefold()
        if folded in (true_token.casefold(), false_token.casefold()):
            self.note("info", "non_canonical_boolean", f"{col} standardised from {token!r}", rid, col, raw)
            return folded == true_token.casefold()
        self.note("error", "invalid_boolean", f"{col} must be true or false; kept as no value", rid, col, raw)
        return None

    def _to_list(self, col: str, raw: str, rid: str) -> list[str]:
        parts = raw.split(self.settings.list_separator)
        stripped = [p.strip() for p in parts]
        if any(p != s for p, s in zip(parts, stripped, strict=True)):
            self.note(
                "warning", "list_whitespace", f"{col} elements have surrounding whitespace", rid, col, raw
            )
        if any(s == "" for s in stripped):
            self.note("warning", "empty_list_element", f"{col} has an empty element", rid, col, raw)
        values: list[str] = []
        for value in stripped:
            if value and value not in values:
                values.append(value)
        return values


# ---------------------------------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------------------------------
def _header(name: str, raw_rows: list[dict[str, Any]], ctx: Context) -> list[str]:
    if ctx.store.has_table(name):
        return ctx.store.table_columns(name)
    first = raw_rows[0] if raw_rows else {}
    return [k for k in first if not k.startswith("_")]


def _quarantine_row(name: str, raw: dict[str, Any], reason: str, kept: int | None) -> dict[str, Any]:
    return {
        "table": name,
        "record": dict(raw),
        "_record": raw.get("_record"),
        "reason": reason,
        "kept_record": kept,
    }


def _standardize_table(
    name: str,
    schema: TableSchema,
    raw_rows: list[dict[str, Any]],
    header: list[str],
    settings: StandardizeSettings,
    issues: list[QualityIssue],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conv = _Converter(name, settings, issues)
    key_name = "|".join(schema.primary_key)
    for col in schema.columns:
        if col not in header:
            conv.note("error", "missing_column", f"binding column {col} is missing", "", col)
    for col in header:
        if col not in schema.columns:
            conv.note(
                "info", "extra_column", f"column {col} is not in the schema; kept in raw, ignored", "", col
            )

    clean: list[dict[str, Any]] = []
    quarantine: list[dict[str, Any]] = []
    kept: dict[tuple[str, ...], int] = {}
    for raw in raw_rows:
        number = int(raw.get("_record", 0))
        rid = str(raw.get("_evidence_id") or f"#{number}")
        key = tuple(str(raw.get(c, "")).strip() for c in schema.primary_key)
        if any(part == "" for part in key):
            quarantine.append(_quarantine_row(name, raw, "empty_primary_key", None))
            conv.note("error", "empty_primary_key", "primary key is empty; row quarantined", rid, key_name)
            continue
        if key in kept:
            quarantine.append(_quarantine_row(name, raw, "duplicate_primary_key", kept[key]))
            message = f"primary key repeats record {kept[key]}; record {number} quarantined"
            conv.note("error", "duplicate_primary_key", message, rid, key_name, str(number))
            continue
        kept[key] = number

        row: dict[str, Any] = {k: raw[k] for k in LINEAGE if k in raw}
        for col, spec in schema.columns.items():
            value_raw = raw.get(col) if col in header else None
            row[f"{col}_raw"] = value_raw
            row[col] = conv.convert(col, spec, value_raw, rid, row)
        for col, spec in schema.columns.items():
            if not spec.month_end_of:
                continue
            end, start = row.get(col), row.get(spec.month_end_of)
            if isinstance(end, date) and isinstance(start, date) and end != _month_end(start):
                message = f"{col} must be the last day of the month of {spec.month_end_of}"
                conv.note("error", "not_month_end", message, rid, col, str(row.get(f"{col}_raw")))
        for derived, source in schema.derived_month.items():
            value = row.get(source)
            row[derived] = value.strftime("%Y-%m") if isinstance(value, date) else None
        clean.append(row)
    return clean, quarantine


def _rows_for(
    table: str, results: dict[str, list[dict[str, Any]]], ctx: Context
) -> list[dict[str, Any]] | None:
    rows = results.get(table)
    if rows is None and ctx.store.has("clean", table):
        rows = ctx.store.get("clean", table)
    return rows


def _check_references(
    rows: list[dict[str, Any]],
    schema: TableSchema,
    conv: _Converter,
    results: dict[str, list[dict[str, Any]]],
    ctx: Context,
) -> None:
    for col, spec in schema.columns.items():
        if not spec.ref:
            continue
        target_table, _, target_col = spec.ref.partition(".")
        target = _rows_for(target_table, results, ctx)
        if target is None:
            conv.note("warning", "ref_target_missing", f"{spec.ref} is not available to check {col}", "", col)
            continue
        known = {str(r[target_col]) for r in target if r.get(target_col) not in (None, "")}
        for row in rows:
            value = row.get(col)
            for item in value if isinstance(value, list) else [value]:
                if item is not None and item not in known:
                    message = f"{col} value {item} not in {spec.ref}"
                    rid = str(row.get("_evidence_id", ""))
                    conv.note(spec.ref_severity, "unknown_reference", message, rid, col, str(item))


def _check_owners(
    rows: list[dict[str, Any]],
    schema: TableSchema,
    conv: _Converter,
    results: dict[str, list[dict[str, Any]]],
    ctx: Context,
) -> None:
    for check in schema.unique_owner:
        owners: dict[str, set[str]] = {}
        for row in rows:
            value, owner = row.get(check.field), row.get(check.owner)
            if value and owner:
                owners.setdefault(str(value), set()).add(str(owner))
        for value, found in sorted(owners.items()):
            if len(found) > 1:
                message = f"{check.field} {value} belongs to several {check.owner}: {sorted(found)}"
                conv.note(check.severity, "owner_not_unique", message, value, check.field, value)
    for list_check in schema.list_owner:
        target = _rows_for(list_check.ref_table, results, ctx) or []
        owner_of = {
            str(r[list_check.ref_key]): r.get(list_check.ref_owner)
            for r in target
            if r.get(list_check.ref_key)
        }
        for row in rows:
            mine = row.get(list_check.owner_field)
            for item in row.get(list_check.list_field) or []:
                theirs = owner_of.get(item)
                if mine is not None and theirs is not None and theirs != mine:
                    message = f"{list_check.list_field} value {item} belongs to {theirs}, not {mine}"
                    rid = str(row.get("_evidence_id", ""))
                    conv.note(list_check.severity, "foreign_owner", message, rid, list_check.list_field, item)


def _check_as_of(rows: list[dict[str, Any]], schema: TableSchema, conv: _Converter, as_of: date) -> None:
    for col in schema.not_after_as_of:
        for row in rows:
            value = row.get(col)
            if isinstance(value, date) and value > as_of:
                rid = str(row.get("_evidence_id", ""))
                conv.note(
                    "warning",
                    "after_as_of_date",
                    f"{col} is after as_of_date {as_of}",
                    rid,
                    col,
                    value.isoformat(),
                )


def _cross_checks(
    results: dict[str, list[dict[str, Any]]],
    settings: StandardizeSettings,
    ctx: Context,
    as_of: date | None,
    issues: list[QualityIssue],
) -> None:
    for table, rows in results.items():
        schema = settings.schemas[table]
        conv = _Converter(table, settings, issues)
        _check_references(rows, schema, conv, results, ctx)
        _check_owners(rows, schema, conv, results, ctx)
        if as_of is not None:
            _check_as_of(rows, schema, conv, as_of)


def _standardize_meta(
    inp: StandardizeInput, settings: StandardizeSettings, ctx: Context, issues: list[QualityIssue]
) -> date | None:
    if not ctx.store.has("raw", inp.meta_table):
        issues.append(issue("error", "missing_source", "meta", "meta was not captured"))
        return None
    content = ctx.store.get("raw", inp.meta_table)[0].get("content") or {}
    raw_params = content.get("params")
    params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}
    as_of_text = str(content.get("as_of_date", ""))
    as_of = _parse_date(as_of_text)
    if as_of is None:
        message = "as_of_date is missing or not YYYY-MM-DD"
        issues.append(
            issue("error", "invalid_date", "meta", message, field="as_of_date", raw_value=as_of_text)
        )
    expected = settings.meta.statement
    if expected is not None and content.get("statement") != expected:
        found = str(content.get("statement"))
        message = f"statement must be {expected}"
        issues.append(
            issue("error", "statement_mismatch", "meta", message, field="statement", raw_value=found)
        )
    for name in settings.meta.required_params:
        if name not in params:
            issues.append(issue("error", "missing_param", "meta", f"params.{name} is missing", field=name))
    for name in settings.meta.numeric_params:
        if name in params and not NUMBER_RE.match(str(params[name])):
            message = f"params.{name} is not numeric"
            issues.append(
                issue("error", "invalid_number", "meta", message, field=name, raw_value=str(params[name]))
            )
    run_meta = {
        "statement": content.get("statement"),
        "seed": content.get("seed"),
        "as_of_date": as_of,
        "as_of_date_raw": content.get("as_of_date"),
        "params": dict(params),
        "_source": "meta.json",
        "_evidence_source": "meta",
        "_evidence_id": "meta.json",
    }
    ctx.store.put("clean", "run_meta", [run_meta])
    return as_of


def _standardize_documents(settings: StandardizeSettings, ctx: Context, issues: list[QualityIssue]) -> None:
    if not settings.documents_table or not ctx.store.has("raw", settings.documents_table):
        return
    docs = ctx.store.get("raw", settings.documents_table)
    base_ids = {d["doc_id"] for d in docs if d["kind"] == "base"}
    clean: list[dict[str, Any]] = []
    for doc in docs:
        if doc["kind"] == "amendment" and doc["base_id"] not in base_ids:
            message = f"amendment {doc['doc_id']} has no base document {doc['base_id']}"
            issues.append(
                issue(
                    "error", "orphan_amendment", settings.documents_source, message, record_id=doc["doc_id"]
                )
            )
        clean.append(
            {
                "doc_id": doc["doc_id"],
                "kind": doc["kind"],
                "base_id": doc["base_id"],
                "amend_no": doc["amend_no"],
                "text_raw": doc["text"],
                "sha256": doc["sha256"],
                **{k: doc[k] for k in LINEAGE if k in doc},
            }
        )
    ctx.store.put("clean", "agreement_documents", clean)


def run(inp: StandardizeInput, settings: StandardizeSettings, ctx: Context) -> BlockResult[StandardizeOutput]:
    """Standardise every requested raw table with its schema. Never raises on bad data."""
    record: RunRecord = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    as_of = _standardize_meta(inp, settings, ctx, issues) if inp.include_meta else None

    results: dict[str, list[dict[str, Any]]] = {}
    quarantine: list[dict[str, Any]] = []
    counts: list[TableCounts] = []
    for name in inp.tables:
        schema = settings.schemas.get(name)
        if schema is None:
            issues.append(issue("error", "no_schema", name, f"no schema configured for {name}"))
            counts.append(TableCounts(table=name, present=False))
            continue
        if not ctx.store.has("raw", name):
            counts.append(TableCounts(table=name, present=False))  # capture_raw already reported it
            continue
        raw_rows = ctx.store.get("raw", name)
        record.read(f"raw.{name}")
        header = _header(name, raw_rows, ctx)
        clean, quarantined = _standardize_table(name, schema, raw_rows, header, settings, issues)
        results[name] = clean
        quarantine += quarantined
        counts.append(
            TableCounts(
                table=name,
                present=True,
                rows_in=len(raw_rows),
                rows_clean=len(clean),
                rows_quarantined=len(quarantined),
            )
        )

    _cross_checks(results, settings, ctx, as_of, issues)
    for name, rows in results.items():
        ctx.store.put("clean", name, rows)
        record.wrote(f"clean.{name}", "store", performed=True)
    ctx.store.put("clean", inp.quarantine_table, quarantine)
    record.wrote(f"clean.{inp.quarantine_table}", "store", performed=True)
    _standardize_documents(settings, ctx, issues)
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    record.wrote(f"kpi.{inp.issues_table}", "store", performed=True)

    by_severity = {s: sum(1 for i in issues if i.severity == s) for s in ("error", "warning", "info")}
    complete = all(c.present for c in counts)
    record.decide("standardize", "complete" if complete else "incomplete", f"{by_severity}")
    output = StandardizeOutput(tables=counts, issue_counts=by_severity, complete=complete, issues=issues)
    return BlockResult(output, record)
