"""verify_evidence: check every evidence pack against Statement 3 p4 "Evidence ids".

A filing supports its finding when every cited id exists, it cites every matched agreement, and:
- duplicate: the earlier deduction (same matched agreements, same period, earlier date or lower id);
- outside_dates / wrong_stores / over_fee: the agreement or amendment file whose term decides, i.e. the file
  that set the dates, the stores or the monthly fee in the effective terms;
- below_compliance: at least one visit in the deduction's period to a store of the agreement that did not
  comply.
Independent of the engine that produced the citations: it re-reads the clean tables.
"""

from __future__ import annotations

from typing import Any

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

NAME = "verify_evidence"
DECIDING_TERMS = {
    "outside_dates": ("start_date", "end_date"),
    "wrong_stores": ("store_ids",),
    "over_fee": ("monthly_fee",),
}


class VerifySettings(BlockSettings):
    check_reasons: list[str] = ["duplicate", "outside_dates", "wrong_stores", "over_fee", "below_compliance"]


class VerifyInput(BlockInput):
    packs_table: str = "evidence_packs"
    deductions_table: str = "deductions"
    terms_table: str = "effective_terms"
    documents_table: str = "agreement_documents"
    visits_table: str = "visits_interpreted"
    stores_table: str = "stores"
    checks_table: str = "evidence_checks"


class VerifyOutput(BlockOutput):
    packs: int
    supported: int
    unsupported: int
    complete: bool


def _iso(value: Any) -> str:
    """Dates as ISO text (date objects and ISO strings compare the same way); missing is ''."""
    return "" if value is None else str(value)[:10]


def problems_for(
    pack: dict[str, Any],
    *,
    deductions: dict[str, dict[str, Any]],
    terms: dict[str, dict[str, Any]],
    documents: set[str],
    visits: dict[str, dict[str, Any]],
    stores: set[str],
) -> list[str]:
    """The reasons a pack does not support its finding (empty when it does). Pure."""
    problems: list[str] = []
    cited = {(str(e["source"]), str(e["id"])) for e in pack.get("evidence") or []}
    known = {"deductions": set(deductions), "agreements": documents, "visits": set(visits), "stores": stores}
    for source, eid in sorted(cited):
        if eid not in known.get(source, set()):
            problems.append(f"cited {source}/{eid} does not exist")
    did = str(pack["deduction_id"])
    ids = [str(a) for a in pack.get("agreement_ids") or []]
    for a in ids:
        if ("agreements", a) not in cited:
            problems.append(f"does not cite matched agreement {a}")
    reason = str(pack.get("reason") or "")
    d = deductions.get(did, {})
    if reason == "duplicate":
        earlier = [
            e for s, e in cited
            if s == "deductions" and e != did and e in deductions
            and _iso(deductions[e].get("period_start")) == _iso(d.get("period_start"))
            and _iso(deductions[e].get("period_end")) == _iso(d.get("period_end"))
            and (_iso(deductions[e].get("date")), e) < (_iso(d.get("date")), did)
        ]  # fmt: skip
        if not earlier:
            problems.append("duplicate does not cite the earlier deduction")
    elif reason in DECIDING_TERMS:
        deciding = {
            terms.get(a, {}).get("provenance", {}).get(t) for a in ids for t in DECIDING_TERMS[reason]
        }
        deciding.discard(None)
        if not any(("agreements", str(doc)) in cited for doc in deciding):
            problems.append(
                f"{reason} does not cite the file whose term decides ({sorted(map(str, deciding))})"
            )
    elif reason == "below_compliance":
        failing = {str(s) for f in pack.get("facts") or [] for s in f.get("non_complying_stores") or []}
        agreement_stores = {str(s) for a in ids for s in terms.get(a, {}).get("store_ids") or []}
        start, end = _iso(d.get("period_start")), _iso(d.get("period_end"))
        ok = False
        for s, vid in cited:
            v = visits.get(vid) if s == "visits" else None
            day = _iso(v.get("date")) if v is not None else ""
            store = str(v.get("store_id")) if v is not None else ""
            if (
                start
                and end
                and day
                and start <= day <= end
                and store in agreement_stores
                and store in failing
            ):
                ok = True
        if not ok:
            problems.append("below_compliance cites no in-period visit to a non-complying store")
    return problems


def run(inp: VerifyInput, settings: VerifySettings, ctx: Context) -> BlockResult[VerifyOutput]:
    record: RunRecord = ctx.new_record(NAME)

    def rows(table: str) -> list[dict[str, Any]]:
        if not ctx.store.has("clean", table):
            return []
        record.read(f"clean.{table}")
        return ctx.store.get("clean", table)

    packs = rows(inp.packs_table)
    if not packs:
        record.error(f"clean.{inp.packs_table} is missing or empty")
    deductions = {str(d.get("_evidence_id") or d["deduction_id"]): d for d in rows(inp.deductions_table)}
    terms = {str(t["agreement_id"]): t for t in rows(inp.terms_table)}
    documents = {str(d["doc_id"]) for d in rows(inp.documents_table)}
    visits = {str(v.get("_evidence_id") or v["visit_id"]): v for v in rows(inp.visits_table)}
    stores = {str(s.get("_evidence_id") or s["store_id"]) for s in rows(inp.stores_table)}
    checks: list[dict[str, Any]] = []
    for p in packs:
        relevant = p.get("finding") in ("invalid", "partial") and p.get("reason") in settings.check_reasons
        problems = (
            problems_for(
                p, deductions=deductions, terms=terms, documents=documents, visits=visits, stores=stores
            )
            if relevant
            else []
        )
        checks.append(
            {
                "deduction_id": p["deduction_id"],
                "checked": relevant,
                "supported": not problems,
                "problems": problems,
            }
        )
    ctx.store.put("clean", inp.checks_table, checks)
    record.wrote(f"clean.{inp.checks_table}", "store", performed=True)
    supported = sum(1 for c in checks if c["checked"] and c["supported"])
    unsupported = sum(1 for c in checks if not c["supported"])
    out = VerifyOutput(packs=len(checks), supported=supported, unsupported=unsupported, complete=bool(packs))
    return BlockResult(out, record)
