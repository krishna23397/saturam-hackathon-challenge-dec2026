"""build_evidence_pack behaviour: quotes are copied verbatim (deciding amendment line, reference text, visit
checkboxes and a Tamil note), unknown ids are kept and flagged, reviewed findings win over raw findings."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from blocks.build_evidence_pack.block import EvidencePackInput, EvidencePackSettings, run
from conftest import CtxFactory
from contract.block import Context

FEE_LINE = "Clause 2: the monthly fee is revised to INR 80,000 from 1 August 2026."
TAMIL = "டிஸ்ப்ளே இல்லை, display not kept"


def finding(did: str = "D1", **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "deduction_id": did,
        "agreement_ids": ["A1"],
        "finding": "partial",
        "reason": "over_fee",
        "disputable_amount": "20000",
        "route": "auto_filed",
        "decisive_rule": 7,
        "trace": [{"rule": 7, "result": "fail"}],
        "facts": [],
        "evidence": [
            {"source": "deductions", "id": did},
            {"source": "agreements", "id": "A1"},
            {"source": "agreements", "id": "A1_amend_1"},
            {"source": "visits", "id": "V1"},
        ],
    }
    base.update(kw)
    return base


def world(make_ctx: CtxFactory, tmp_path: Path, findings: list[dict[str, Any]]) -> Context:
    ctx = make_ctx(tmp_path / "p")
    ctx.store.put("clean", "findings", findings)
    ctx.store.put("clean", "deductions", [{
        "deduction_id": "D1", "_evidence_id": "D1", "retailer_id": "R1", "invoice_id": "INV-1",
        "date": dt.date(2026, 9, 10), "period_start": dt.date(2026, 8, 1), "period_end": dt.date(2026, 8, 31),
        "amount": "100000", "reference_text": "Display fee Aug PROMO-A1",
    }])  # fmt: skip
    ctx.store.put("clean", "effective_terms", [{
        "agreement_id": "A1", "evidence": {"monthly_fee": {"doc_id": "A1_amend_1", "quote": FEE_LINE}},
    }])  # fmt: skip
    ctx.store.put("clean", "agreement_documents", [
        {"doc_id": "A1", "text_raw": "\nPromotion agreement A1\nFee INR 1,00,000 per month."},
        {"doc_id": "A1_amend_1", "text_raw": f"Amendment 1 to A1\n{FEE_LINE}\n"},
    ])  # fmt: skip
    ctx.store.put("clean", "visits_interpreted", [{
        "visit_id": "V1", "_evidence_id": "V1", "date": dt.date(2026, 8, 12), "store_id": "S1",
        "display_present": True, "promo_price_seen": None, "shelf_share_pct": None, "out_of_stock": False,
        "rep_notes": TAMIL,
    }])  # fmt: skip
    return ctx


def test_quotes_are_copied_verbatim(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = world(make_ctx, tmp_path, [finding()])
    out = run(EvidencePackInput(), EvidencePackSettings(), ctx)
    assert (out.output.packs, out.output.citations, out.output.unresolved_citations) == (1, 4, 0)
    p = ctx.store.get("clean", "evidence_packs")[0]
    quotes = {e["id"]: e["quote"] for e in p["evidence"]}
    assert quotes["D1"] == "Display fee Aug PROMO-A1"
    assert quotes["A1_amend_1"] == FEE_LINE  # the line that set the deciding fee
    assert quotes["A1"] == "Promotion agreement A1"  # first non-empty line when the file did not decide
    assert quotes["V1"] == TAMIL  # the rep's note, exactly as written
    visit = next(e for e in p["evidence"] if e["id"] == "V1")
    assert visit["observed"]["display_present"] is True and visit["observed"]["promo_price_seen"] is None
    assert p["amount_claimed_inr"] == "100000" and p["disputable_amount_inr"] == "20000"
    assert p["period"] == "2026-08-01..2026-08-31" and out.output.findings_source == "findings"


def test_unknown_ids_are_kept_and_flagged(make_ctx: CtxFactory, tmp_path: Path) -> None:
    f = finding(evidence=[{"source": "visits", "id": "V404"}, {"source": "agreements", "id": "A9"}])
    ctx = world(make_ctx, tmp_path, [f])
    out = run(EvidencePackInput(), EvidencePackSettings(), ctx)
    assert out.output.unresolved_citations == 2
    cited = ctx.store.get("clean", "evidence_packs")[0]["evidence"]
    assert [(e["id"], e["exists"], e["quote"]) for e in cited] == [("V404", False, None), ("A9", False, None)]


def test_reviewed_findings_win(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = world(make_ctx, tmp_path, [finding()])
    ctx.store.put("clean", "findings_reviewed", [finding(route="analyst", route_reason="agent escalated")])
    out = run(EvidencePackInput(), EvidencePackSettings(), ctx)
    p = ctx.store.get("clean", "evidence_packs")[0]
    assert out.output.findings_source == "findings_reviewed" and p["route"] == "analyst"
    assert p["route_reason"] == "agent escalated"


def test_quote_length_is_capped(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = world(make_ctx, tmp_path, [finding()])
    run(EvidencePackInput(), EvidencePackSettings(max_quote_chars=10), ctx)
    quotes = [e["quote"] for e in ctx.store.get("clean", "evidence_packs")[0]["evidence"]]
    assert all(q is not None and len(q) <= 10 for q in quotes)


def test_raw_text_is_preferred_and_empty_text_is_null(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = world(make_ctx, tmp_path, [finding(evidence=[{"source": "deductions", "id": "D1"},
                                                      {"source": "stores", "id": "S1"}])])  # fmt: skip
    row = ctx.store.get("clean", "deductions")[0]
    ctx.store.put("clean", "deductions", [{**row, "reference_text_raw": " Display fee Aug PROMO-A1 "}])
    run(EvidencePackInput(), EvidencePackSettings(), ctx)
    cited = ctx.store.get("clean", "evidence_packs")[0]["evidence"]
    assert cited[0]["quote"] == " Display fee Aug PROMO-A1 "  # untrimmed original
    assert cited[1]["quote"] is None  # stores have no source text to quote


def test_missing_findings_are_incomplete(make_ctx: CtxFactory, tmp_path: Path) -> None:
    out = run(EvidencePackInput(), EvidencePackSettings(), make_ctx(tmp_path / "e"))
    assert out.output.complete is False and out.output.packs == 0 and out.record.errors


def test_a_deduction_without_a_finding_still_reaches_the_analyst(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    ctx = world(make_ctx, tmp_path, [finding()])
    row = ctx.store.get("clean", "deductions")[0]
    bad = {**row, "deduction_id": "D2", "_evidence_id": "D2", "amount": None, "amount_raw": "abc"}
    ctx.store.put("clean", "deductions", [row, bad])
    out = run(EvidencePackInput(), EvidencePackSettings(), ctx)
    packs = {p["deduction_id"]: p for p in ctx.store.get("clean", "evidence_packs")}
    assert out.output.packs == 2 and packs["D2"]["route"] == "analyst"
    assert packs["D2"]["finding"] is None and packs["D2"]["disputable_amount_inr"] == "0"
    assert packs["D2"]["amount_claimed_inr"] == "abc"  # the original value, never repaired
