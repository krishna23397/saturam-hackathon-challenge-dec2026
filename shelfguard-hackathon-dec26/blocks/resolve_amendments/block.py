"""resolve_amendments: base terms + numbered amendments -> effective terms (spec 03 AI-R2).

Statement 3 p2: an amendment replaces the terms it states (dates, stores, fee or threshold) for every
period of the agreement; where several amendments change the same term, the highest-numbered one wins.
Amendments are applied in ascending integer number (so `_amend_10` follows `_amend_9`); issue dates never
change precedence. A cluster expands to every store with that cluster in `clean.stores`.

Writes `clean.effective_terms` in the interface spec 02's `promotion_kpis` reads, plus the provenance and
evidence spec 04 cites: for each term, the document (`A001` or `A001_amend_3`) that set it and its quote.
Agreements with missing mandatory terms are still written (missing fields empty, listed in `incomplete`)
so deductions can be matched to them by id and routed to the analyst. Defects are quality issues only.
"""

from __future__ import annotations

import calendar
import datetime as dt
from decimal import Decimal
from typing import Any

from pydantic import Field

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

from .quality import QualityIssue, issue

NAME = "resolve_amendments"
AMENDABLE = ("start_date", "end_date", "store_ids", "monthly_fee", "threshold_pct")


class ResolveAmendmentsSettings(BlockSettings):
    check_overlaps: bool = True  # report two agreements covering one store in one month (S p2 says never)


class ResolveAmendmentsInput(BlockInput):
    terms_table: str = "agreement_terms"
    stores_table: str = "stores"
    effective_table: str = "effective_terms"
    issues_table: str = "issues_resolve_amendments"


class ResolveAmendmentsOutput(BlockOutput):
    agreements: int
    amended_agreements: int
    amendments_applied: int
    incomplete_agreements: int
    overlaps: int
    complete: bool
    issues: list[QualityIssue] = Field(default_factory=list)


def _value(terms: dict[str, Any], name: str) -> Any:
    entry = terms.get(name)
    return None if entry is None else entry.get("value")


def _date(value: Any) -> dt.date | None:
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)) if value else None
    except ValueError:
        return None


def _dec(value: Any) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def _months(start: dt.date, end: dt.date) -> list[str]:
    out: list[str] = []
    day = start.replace(day=1)
    while day <= end:
        out.append(day.isoformat()[:7])
        day = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return out


def _whole_months(start: dt.date | None, end: dt.date | None) -> bool:
    if start is None or end is None:
        return True
    return start.day == 1 and end.day == calendar.monthrange(end.year, end.month)[1]


def run(
    inp: ResolveAmendmentsInput, settings: ResolveAmendmentsSettings, ctx: Context
) -> BlockResult[ResolveAmendmentsOutput]:
    record: RunRecord = ctx.new_record(NAME)
    issues: list[QualityIssue] = []
    if not ctx.store.has("clean", inp.terms_table):
        issues.append(issue("error", "missing_source", inp.terms_table, f"clean.{inp.terms_table} not built"))
        ctx.store.put("clean", inp.effective_table, [])
        ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
        empty = ResolveAmendmentsOutput(
            agreements=0, amended_agreements=0, amendments_applied=0, incomplete_agreements=0, overlaps=0,
            complete=False, issues=issues,
        )  # fmt: skip
        return BlockResult(empty, record)
    record.read(f"clean.{inp.terms_table}")
    rows = ctx.store.get("clean", inp.terms_table)
    stores: list[dict[str, Any]] = []
    if ctx.store.has("clean", inp.stores_table):
        record.read(f"clean.{inp.stores_table}")
        stores = ctx.store.get("clean", inp.stores_table)
    else:
        issues.append(
            issue("error", "missing_source", inp.stores_table, "clean stores missing: clusters cannot expand")
        )
    store_retailer = {str(s["store_id"]): str(s["retailer_id"]) for s in stores}
    clusters: dict[str, list[str]] = {}
    for s in stores:
        if s.get("cluster"):
            clusters.setdefault(str(s["cluster"]), []).append(str(s["store_id"]))

    bases = {r["doc_id"]: r for r in rows if r["kind"] == "base"}
    amendments: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        if r["kind"] != "amendment":
            continue
        if r["base_id"] not in bases:
            message = f"amendment {r['doc_id']} has no base agreement {r['base_id']}"
            issues.append(issue("error", "orphan_amendment", "agreements", message, record_id=r["doc_id"]))
            continue
        amendments.setdefault(r["base_id"], []).append(r)

    out: list[dict[str, Any]] = []
    applied = 0
    for aid in sorted(bases):
        base = bases[aid]
        terms = base["terms"]
        evidence: dict[str, dict[str, Any]] = {
            name: {"doc_id": aid, "quote": entry["quote"]} for name, entry in terms.items()
        }

        def expand(cluster: Any, listed: Any, doc_id: str, retailer: Any) -> list[str]:
            if cluster:
                members = clusters.get(str(cluster), [])
                if not members:
                    message = f"cluster {cluster} has no stores in stores.csv"
                    issues.append(issue("error", "empty_cluster", "agreements", message, record_id=doc_id))
                return sorted(members)
            return sorted(str(s) for s in (listed or []))

        retailer = _value(terms, "retailer_id")
        base_cluster = _value(terms, "cluster")
        base_stores = expand(base_cluster, _value(terms, "store_ids"), aid, retailer)
        start, end = _date(_value(terms, "start_date")), _date(_value(terms, "end_date"))
        base_start, base_end = start, end
        if not _whole_months(start, end):
            message = f"dates {start}..{end} do not start on the 1st and end on a month's last day"
            issues.append(issue("error", "partial_month_dates", "agreements", message, record_id=aid))
        effective: dict[str, Any] = {
            "store_ids": base_stores,
            "cluster": base_cluster,
            "start_date": start,
            "end_date": end,
            "monthly_fee": _dec(_value(terms, "monthly_fee")),
            "threshold_pct": _dec(_value(terms, "threshold_pct")),
        }
        provenance = {name: aid for name in AMENDABLE}
        for name in ("retailer_id", "product_ids", "mechanic", "agreed_share_pct", "promo_code"):
            provenance[name] = aid
        numbers: list[int] = []
        for am in sorted(amendments.get(aid, []), key=lambda r: int(r["amend_no"])):
            doc_id, at = am["doc_id"], am["terms"]
            numbers.append(int(am["amend_no"]))
            applied += 1
            new_start, new_end = _date(_value(at, "start_date")), _date(_value(at, "end_date"))
            if (new_start is None) != (new_end is None):
                message = "amendment states only one of start and end"
                issues.append(issue("warning", "half_dates", "agreements", message, record_id=doc_id))
            for name, value in (("start_date", new_start), ("end_date", new_end)):
                if value is not None:
                    effective[name] = value
                    provenance[name] = doc_id
                    evidence[name] = {"doc_id": doc_id, "quote": at[name]["quote"]}
            if not _whole_months(new_start or effective["start_date"], new_end or effective["end_date"]):
                message = "amended dates do not start on the 1st and end on a month's last day"
                issues.append(issue("error", "partial_month_dates", "agreements", message, record_id=doc_id))
            if "cluster" in at or "store_ids" in at:
                cluster = _value(at, "cluster")
                effective["store_ids"] = expand(cluster, _value(at, "store_ids"), doc_id, retailer)
                effective["cluster"] = cluster
                provenance["store_ids"] = doc_id
                key = "cluster" if cluster else "store_ids"
                evidence["store_ids"] = {"doc_id": doc_id, "quote": at[key]["quote"]}
            for name in ("monthly_fee", "threshold_pct"):
                if name in at:
                    effective[name] = _dec(_value(at, name))
                    provenance[name] = doc_id
                    evidence[name] = {"doc_id": doc_id, "quote": at[name]["quote"]}
        if numbers and numbers != list(range(1, len(numbers) + 1)):
            message = f"amendment numbers {numbers} are not 1..n; applied in numeric order"
            issues.append(issue("warning", "amendment_gap", "agreements", message, record_id=aid))
        foreign = [s for s in effective["store_ids"] if retailer and store_retailer.get(s) != retailer]
        if foreign:
            message = f"stores not of retailer {retailer}: {foreign[:5]}"
            issues.append(issue("error", "foreign_stores", "agreements", message, record_id=aid))
        if "cluster" in evidence and "store_ids" not in evidence:
            evidence["store_ids"] = evidence["cluster"]
        incomplete = list(base.get("missing", []))
        out.append(
            {
                "agreement_id": aid,
                "retailer_id": retailer,
                "store_ids": effective["store_ids"],
                "product_ids": list(_value(terms, "product_ids") or []),
                "mechanic": _value(terms, "mechanic"),
                "start_date": effective["start_date"],
                "end_date": effective["end_date"],
                "monthly_fee": effective["monthly_fee"],
                "threshold_pct": effective["threshold_pct"],
                "agreed_share_pct": _dec(_value(terms, "agreed_share_pct")),
                "promo_code": _value(terms, "promo_code"),
                "provenance": provenance,
                "cluster": effective["cluster"],
                "base_cluster": base_cluster,
                "base_store_ids": base_stores,
                "base_start_date": base_start,
                "base_end_date": base_end,
                "amendments": numbers,
                "evidence": evidence,
                "incomplete": incomplete,
            }
        )

    overlaps = 0
    if settings.check_overlaps:
        owner: dict[tuple[str, str], str] = {}
        for row in out:
            if row["start_date"] is None or row["end_date"] is None:
                continue
            for month in _months(row["start_date"], row["end_date"]):
                for store_id in row["store_ids"]:
                    other = owner.get((store_id, month))
                    if other is not None:
                        overlaps += 1
                        message = (
                            f"store {store_id} in {month} is covered by {other} and {row['agreement_id']}"
                        )
                        cell = f"{store_id}|{month}"
                        issues.append(
                            issue("error", "overlapping_agreements", "agreements", message, record_id=cell)
                        )
                    else:
                        owner[(store_id, month)] = row["agreement_id"]
    ctx.store.put("clean", inp.effective_table, out)
    record.wrote(f"clean.{inp.effective_table}", "store", performed=True)
    ctx.store.put("kpi", inp.issues_table, [i.model_dump() for i in issues])
    record.wrote(f"kpi.{inp.issues_table}", "store", performed=True)
    record.decide(NAME, "complete", f"agreements={len(out)} amendments={applied}")
    output = ResolveAmendmentsOutput(
        agreements=len(out),
        amended_agreements=sum(1 for r in out if r["amendments"]),
        amendments_applied=applied,
        incomplete_agreements=sum(1 for r in out if r["incomplete"]),
        overlaps=overlaps,
        complete=bool(stores),
        issues=issues,
    )
    return BlockResult(output, record)
