"""build_evidence_pack: one evidence pack per deduction, citations resolved with verbatim quotes.

Reads the reviewed findings (or the deterministic findings when no review ran), the deductions, effective
terms, agreement documents and interpreted visits. Quotes are exact source text or null (handbook): the
deduction's reference text, the line of the agreement or amendment that states the deciding term, the
visit's rep note. A visit's original checkbox values go in `observed`, apart from the quote. Stores have
no text, so their quote is null.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from contract.records import RunRecord

NAME = "build_evidence_pack"
TERM_FOR_REASON = {
    "outside_dates": ("start_date", "end_date"),
    "wrong_stores": ("store_ids",),
    "over_fee": ("monthly_fee",),
    "below_compliance": ("threshold_pct",),
}
VISIT_FIELDS = ("date", "store_id", "display_present", "promo_price_seen", "shelf_share_pct", "out_of_stock")


class EvidencePackSettings(BlockSettings):
    max_quote_chars: int = 400


class EvidencePackInput(BlockInput):
    findings_table: str = "findings_reviewed"
    fallback_findings_table: str = "findings"
    deductions_table: str = "deductions"
    terms_table: str = "effective_terms"
    documents_table: str = "agreement_documents"
    visits_table: str = "visits_interpreted"
    packs_table: str = "evidence_packs"


class EvidencePackOutput(BlockOutput):
    packs: int
    citations: int
    unresolved_citations: int
    findings_source: str
    complete: bool


def _verbatim(row: dict[str, Any] | None, field: str, cap: int) -> str | None:
    """The original text of a field (the `_raw` copy when present), cut to `cap`; None when empty."""
    if row is None:
        return None
    text = row.get(f"{field}_raw", row.get(field))
    return str(text)[:cap] if text not in (None, "") else None


def _money(value: Any) -> str:
    d = Decimal(str(value or 0))
    return str(int(d)) if d == d.to_integral_value() else format(d.normalize(), "f")


def run(
    inp: EvidencePackInput, settings: EvidencePackSettings, ctx: Context
) -> BlockResult[EvidencePackOutput]:
    record: RunRecord = ctx.new_record(NAME)

    def rows(table: str) -> list[dict[str, Any]]:
        if not ctx.store.has("clean", table):
            return []
        record.read(f"clean.{table}")
        return ctx.store.get("clean", table)

    source = inp.findings_table if ctx.store.has("clean", inp.findings_table) else inp.fallback_findings_table
    findings = rows(source)
    if not findings:
        record.error(f"no findings table ({inp.findings_table} or {inp.fallback_findings_table})")
    deductions = {str(d.get("_evidence_id") or d["deduction_id"]): d for d in rows(inp.deductions_table)}
    terms = {str(t["agreement_id"]): t for t in rows(inp.terms_table)}
    documents = {str(d["doc_id"]): str(d.get("text_raw") or "") for d in rows(inp.documents_table)}
    visits = {str(v.get("_evidence_id") or v["visit_id"]): v for v in rows(inp.visits_table)}
    cap = settings.max_quote_chars

    def doc_quote(doc_id: str, reason: str, agreement_id: str | None) -> str | None:
        t = terms.get(agreement_id or "", {})
        for term in TERM_FOR_REASON.get(reason, ()):
            ev = (t.get("evidence") or {}).get(term) or {}
            quote = str(ev.get("quote") or "")
            if ev.get("doc_id") == doc_id and quote and quote in documents.get(doc_id, ""):
                return quote[:cap]
        text = documents.get(doc_id)
        if text is None:
            return None
        first = next((line.strip() for line in text.splitlines() if line.strip()), "")
        return first[:cap] or None

    packs: list[dict[str, Any]] = []
    unresolved = citations = 0
    for f in sorted(findings, key=lambda r: str(r["deduction_id"])):
        did = str(f["deduction_id"])
        d = deductions.get(did, {})
        ids = [str(a) for a in f.get("agreement_ids") or []]
        cited: list[dict[str, Any]] = []
        for e in f.get("evidence") or []:
            src, eid = str(e["source"]), str(e["id"])
            quote: str | None = None
            exists = True
            observed: dict[str, Any] | None = None
            if src == "deductions":
                row = deductions.get(eid)
                exists = row is not None
                quote = _verbatim(row, "reference_text", cap)
            elif src == "agreements":
                owner = next((a for a in ids if eid == a or eid.startswith(f"{a}_amend_")), None)
                exists = eid in documents
                quote = doc_quote(eid, str(f.get("reason") or ""), owner)
            elif src == "visits":
                v = visits.get(eid)
                exists = v is not None
                if v is not None:
                    quote = _verbatim(v, "rep_notes", cap)  # the rep's own words, never rewritten
                    observed = {k: v.get(f"{k}_raw", v.get(k)) for k in VISIT_FIELDS}
            elif src == "stores":
                exists = True  # existence is checked by verify_evidence against clean.stores
            citations += 1
            unresolved += 0 if exists else 1
            item: dict[str, Any] = {"source": src, "id": eid, "quote": quote, "exists": exists}
            if observed is not None:
                item["observed"] = observed  # original form values, kept apart from the quote
            cited.append(item)
        packs.append(
            {
                "deduction_id": did,
                "retailer_id": d.get("retailer_id"),
                "invoice_id": d.get("invoice_id"),
                "period": f"{d.get('period_start')}..{d.get('period_end')}",
                "amount_claimed_inr": _money(d.get("amount")),
                "agreement_ids": ids,
                "finding": f.get("finding"),
                "reason": f.get("reason"),
                "disputable_amount_inr": _money(f.get("disputable_amount")),
                "route": f.get("route"),
                "route_reason": f.get("route_reason") or "",
                "decisive_rule": f.get("decisive_rule"),
                "trace": f.get("trace") or [],
                "facts": f.get("facts") or [],
                "evidence": cited,
            }
        )
    decided = {p["deduction_id"] for p in packs}
    for did in sorted(set(deductions) - decided):
        # No finding (e.g. the deduction lacks a date, period or amount): it still reaches the analyst
        # queue, with its own row cited. No finding value is invented.
        d = deductions[did]
        packs.append(
            {
                "deduction_id": did,
                "retailer_id": d.get("retailer_id"),
                "invoice_id": d.get("invoice_id"),
                "period": f"{d.get('period_start')}..{d.get('period_end')}",
                "amount_claimed_inr": _verbatim(d, "amount", cap) or "0",
                "agreement_ids": [],
                "finding": None,
                "reason": "",
                "disputable_amount_inr": "0",
                "route": "analyst",
                "route_reason": "no finding: the deduction could not be decided (see data quality report)",
                "decisive_rule": None,
                "trace": [],
                "facts": [],
                "evidence": [
                    {
                        "source": "deductions",
                        "id": did,
                        "quote": _verbatim(d, "reference_text", cap),
                        "exists": True,
                    }
                ],
            }
        )
        citations += 1
    packs.sort(key=lambda p: str(p["deduction_id"]))
    ctx.store.put("clean", inp.packs_table, packs)
    record.wrote(f"clean.{inp.packs_table}", "store", performed=True)
    out = EvidencePackOutput(
        packs=len(packs),
        citations=citations,
        unresolved_citations=unresolved,
        findings_source=source,
        complete=bool(findings),
    )
    return BlockResult(out, record)
