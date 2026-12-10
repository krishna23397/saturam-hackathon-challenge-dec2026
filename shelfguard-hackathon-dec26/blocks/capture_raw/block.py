"""capture_raw: copy source tables and documents verbatim into the run's raw layer, with lineage.

Nothing is parsed, trimmed or fixed here. Every row keeps its original strings and gains `_source`,
`_record`, `_row_sha256`, `_evidence_source` and `_evidence_id` (the key value exactly as in the file,
so later citations always point at an id that exists).
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Literal

from pydantic import Field, field_validator

from contract.block import BlockInput, BlockModel, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

from .quality import QualityIssue, issue

NAME = "capture_raw"


class CaptureRawInput(BlockInput):
    tables: list[str]
    document_folders: list[str] = Field(default_factory=list)
    include_meta: bool = True
    documents_table: str = "documents"
    meta_table: str = "meta"
    issues_table: str = "issues_capture_raw"


class CaptureRawSettings(BlockSettings):
    amendment_pattern: str = r"^(?P<base>.+)_amend_(?P<n>\d+)$"
    id_columns: dict[str, list[str]] = Field(default_factory=dict)

    @field_validator("amendment_pattern")
    @classmethod
    def _has_groups(cls, value: str) -> str:
        if not {"base", "n"} <= set(re.compile(value).groupindex):
            raise ValueError("amendment_pattern needs named groups 'base' and 'n'")
        return value


class SourceInfo(BlockModel):
    name: str
    kind: Literal["table", "documents", "meta"]
    present: bool
    records: int = 0
    columns: list[str] = Field(default_factory=list)
    sha256: str = ""


class CaptureRawOutput(BlockOutput):
    sources: list[SourceInfo]
    documents: int = 0
    amendments: int = 0
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _capture_table(
    name: str, settings: CaptureRawSettings, ctx: Context, record: RunRecord, issues: list[QualityIssue]
) -> SourceInfo:
    if not ctx.store.has_table(name):
        issues.append(issue("error", "missing_source", name, f"{name}.csv is missing from the data folder"))
        record.decide(name, "missing")
        return SourceInfo(name=name, kind="table", present=False)
    columns = ctx.store.table_columns(name)
    rows = ctx.store.read_table(name)
    record.read(f"{name}.csv")
    key_columns = settings.id_columns.get(name) or columns[:1]
    for col in key_columns:
        if col not in columns:
            issues.append(
                issue("error", "missing_key_column", name, f"key column {col} not in header", field=col)
            )
    captured: list[dict[str, Any]] = []
    digests: list[str] = []
    for number, row in enumerate(rows, start=1):
        extra = row.pop("", None)
        evidence_id = "|".join(row.get(col, "") for col in key_columns)
        digest = _sha256(json.dumps({**row, "": extra}, sort_keys=True, ensure_ascii=False))
        out: dict[str, Any] = {
            **row,
            "_source": f"{name}.csv",
            "_record": number,
            "_row_sha256": digest,
            "_evidence_source": name,
            "_evidence_id": evidence_id,
        }
        if extra is not None:
            out["_extra_values"] = extra
            issues.append(
                issue(
                    "error",
                    "ragged_row",
                    name,
                    "row has more values than the header; extra values kept in _extra_values",
                    record_id=evidence_id or f"#{number}",
                    raw_value=extra,
                )
            )
        captured.append(out)
        digests.append(digest)
    ctx.store.put("raw", name, captured)
    record.wrote(f"raw.{name}", "store", performed=True)
    return SourceInfo(
        name=name,
        kind="table",
        present=True,
        records=len(captured),
        columns=columns,
        sha256=_sha256("".join(digests)),
    )


def _capture_documents(
    inp: CaptureRawInput,
    settings: CaptureRawSettings,
    ctx: Context,
    record: RunRecord,
    issues: list[QualityIssue],
) -> tuple[list[SourceInfo], int, int]:
    pattern = re.compile(settings.amendment_pattern)
    docs: list[dict[str, Any]] = []
    infos: list[SourceInfo] = []
    for folder in inp.document_folders:
        doc_ids = ctx.store.list_documents(folder)
        if not doc_ids:
            issues.append(issue("error", "missing_source", folder, f"no documents found in {folder}/"))
            infos.append(SourceInfo(name=folder, kind="documents", present=False))
            continue
        digests: list[str] = []
        for doc_id in doc_ids:
            text = ctx.store.read_document(folder, doc_id)
            record.read(f"{folder}/{doc_id}.md")
            match = pattern.match(doc_id)
            digest = _sha256(text)
            docs.append(
                {
                    "folder": folder,
                    "doc_id": doc_id,
                    "kind": "amendment" if match else "base",
                    "base_id": match.group("base") if match else doc_id,
                    "amend_no": int(match.group("n")) if match else None,  # integer: _amend_10 > _amend_9
                    "text": text,
                    "sha256": digest,
                    "chars": len(text),
                    "_source": f"{folder}/{doc_id}.md",
                    "_record": len(docs) + 1,
                    "_row_sha256": digest,
                    "_evidence_source": folder,
                    "_evidence_id": doc_id,
                }
            )
            digests.append(digest)
        infos.append(
            SourceInfo(
                name=folder,
                kind="documents",
                present=True,
                records=len(doc_ids),
                sha256=_sha256("".join(digests)),
            )
        )
    if inp.document_folders:
        ctx.store.put("raw", inp.documents_table, docs)
        record.wrote(f"raw.{inp.documents_table}", "store", performed=True)
    amendments = sum(1 for d in docs if d["kind"] == "amendment")
    return infos, len(docs), amendments


def _capture_meta(
    inp: CaptureRawInput, ctx: Context, record: RunRecord, issues: list[QualityIssue]
) -> SourceInfo:
    try:
        meta = ctx.store.read_meta()
    except FileNotFoundError:
        issues.append(issue("error", "missing_source", "meta", "meta.json is missing from the data folder"))
        return SourceInfo(name="meta.json", kind="meta", present=False)
    except json.JSONDecodeError as exc:
        issues.append(issue("error", "invalid_json", "meta", f"meta.json is not valid JSON: {exc.msg}"))
        return SourceInfo(name="meta.json", kind="meta", present=False)
    record.read("meta.json")
    text = json.dumps(meta, sort_keys=True, ensure_ascii=False)
    ctx.store.put(
        "raw",
        inp.meta_table,
        [
            {
                "content": meta,
                "_source": "meta.json",
                "_record": 1,
                "_evidence_source": "meta",
                "_evidence_id": "meta.json",
            }
        ],
    )
    record.wrote(f"raw.{inp.meta_table}", "store", performed=True)
    return SourceInfo(name="meta.json", kind="meta", present=True, records=1, sha256=_sha256(text))


def run(inp: CaptureRawInput, settings: CaptureRawSettings, ctx: Context) -> BlockResult[CaptureRawOutput]:
    """Capture every requested source verbatim. Missing sources become issues; the run continues."""
    record = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    sources = [_capture_table(name, settings, ctx, record, issues) for name in inp.tables]
    doc_infos, documents, amendments = _capture_documents(inp, settings, ctx, record, issues)
    sources += doc_infos
    if inp.include_meta:
        sources.append(_capture_meta(inp, ctx, record, issues))
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    record.wrote(f"kpi.{inp.issues_table}", "store", performed=True)
    complete = all(s.present for s in sources)
    record.decide("capture", "complete" if complete else "incomplete", f"{len(issues)} issue(s)")
    output = CaptureRawOutput(
        sources=sources, documents=documents, amendments=amendments, complete=complete, issues=issues
    )
    return BlockResult(output, record)
