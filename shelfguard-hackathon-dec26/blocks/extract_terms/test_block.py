"""extract_terms behaviour: unseen templates, other id formats, malformed terms, amendments, model path."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from blocks.extract_terms.block import ExtractTermsInput, ExtractTermsSettings, run
from conftest import CtxFactory
from contract.block import Context
from contract.model import FakeModel, ModelReply, ModelTimeout

RETAILERS = [{"retailer_id": "RT-1", "name": "Bazaar One"}, {"retailer_id": "RT-2", "name": "Kirana Hub"}]
STORES = [
    {"store_id": "ST-17", "retailer_id": "RT-1", "cluster": "RT1-DEL-A"},
    {"store_id": "ST-18", "retailer_id": "RT-1", "cluster": "RT1-DEL-A"},
    {"store_id": "ST-21", "retailer_id": "RT-2", "cluster": "RT2-PUN-B"},
    {"store_id": "ST-22", "retailer_id": "RT-2", "cluster": "RT2-PUN-B"},
]
PRODUCTS = [{"product_id": "SKU-1"}, {"product_id": "SKU-2"}]

PROSE = (
    "Letter of understanding\n\n"
    "We, NutriVale Foods, agree with Bazaar One (RT-1) that stores ST-17 and ST-18 will run an end cap\n"
    "display of SKU-1 from 1st September 2026 until 30th September 2026.\n"
    "The fee payable is INR 50,000 per month.\n"
    "Compliance must reach 50 percent of visited stores.\n"
    "Claim code PC-42.\n"
    "Executed on 12 August 2026.\n"
)
TABLE = (
    "## Terms sheet AG-0077\n\n"
    "| Field | Value |\n|---|---|\n"
    "| Retailer | RT-2 |\n| Outlets | cluster RT2-PUN-B |\n| Items | SKU-1, SKU-2 |\n"
    "| Mechanic | price_cut |\n| Start date | 01-09-2026 |\n| End date | 30/11/2026 |\n"
    "| Monthly fee | ₹1.2 crore |\n| Threshold | 80 |\n| Promo code | PC-77 |\n"
)


def ctx_with(make_ctx: CtxFactory, tmp_path: Path, docs: dict[str, str], model: Any = None) -> Context:
    ctx = make_ctx(tmp_path / "data")
    if model is not None:
        ctx.model = model
    ctx.store.put("clean", "retailers", RETAILERS)
    ctx.store.put("clean", "stores", STORES)
    ctx.store.put("clean", "products", PRODUCTS)
    rows = []
    for doc_id, text in docs.items():
        base, _, n = doc_id.partition("_amend_")
        rows.append(
            {
                "doc_id": doc_id,
                "kind": "amendment" if n else "base",
                "base_id": base,
                "amend_no": int(n) if n else None,
                "text_raw": text,
            }
        )
    ctx.store.put("clean", "agreement_documents", rows)
    return ctx


def extract(ctx: Context, **settings: Any) -> tuple[dict[str, dict[str, Any]], Any]:
    result = run(ExtractTermsInput(), ExtractTermsSettings(**settings), ctx)
    return {r["doc_id"]: r for r in ctx.store.get("clean", "agreement_terms")}, result


def values(row: dict[str, Any]) -> dict[str, Any]:
    return {k: v["value"] for k, v in row["terms"].items()}


def test_prose_letter_with_other_id_format(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows, result = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": PROSE}))
    row = rows["AG-0042"]
    assert values(row) == {
        "retailer_id": "RT-1",
        "store_ids": ["ST-17", "ST-18"],
        "product_ids": ["SKU-1"],
        "mechanic": "display",
        "start_date": "2026-09-01",
        "end_date": "2026-09-30",
        "monthly_fee": "50000",
        "threshold_pct": "50",
        "promo_code": "PC-42",
        "signed_date": "2026-08-12",
    }
    assert row["missing"] == [] and result.output.complete_documents == 1


def test_every_quote_is_an_exact_substring_with_its_span(make_ctx: CtxFactory, tmp_path: Path) -> None:
    rows, _ = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": PROSE, "AG-0077": TABLE}))
    for doc_id, text in (("AG-0042", PROSE), ("AG-0077", TABLE)):
        for term in rows[doc_id]["terms"].values():
            assert term["quote"] in text
            assert text[term["start"] : term["end"]] == term["quote"]


def test_table_with_labelled_dates_cluster_crore_and_bare_threshold(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    rows, _ = extract(ctx_with(make_ctx, tmp_path, {"AG-0077": TABLE}))
    assert values(rows["AG-0077"]) == {
        "retailer_id": "RT-2",
        "cluster": "RT2-PUN-B",
        "product_ids": ["SKU-1", "SKU-2"],
        "mechanic": "price_cut",
        "start_date": "2026-09-01",
        "end_date": "2026-11-30",
        "monthly_fee": "12000000",
        "threshold_pct": "80",
        "promo_code": "PC-77",
    }
    assert rows["AG-0077"]["missing"] == []


@pytest.mark.parametrize(
    ("change", "term"),
    [
        (("Compliance must reach 50 percent of visited stores.\n", ""), "threshold_pct"),
        (("Claim code PC-42.\n", ""), "promo_code"),
        (("The fee payable is INR 50,000 per month.\n", ""), "monthly_fee"),
        (
            ("The fee payable is INR 50,000 per month.\n", "The fee payable is INR 50,000 or Rs 45000.\n"),
            "monthly_fee",
        ),
        (("until 30th September 2026", "until 31st September 2026"), "start_date"),
        (("end cap\ndisplay", "price cut and end cap\ndisplay"), "mechanic"),
    ],
)
def test_missing_or_contradictory_terms_are_never_guessed(
    make_ctx: CtxFactory, tmp_path: Path, change: tuple[str, str], term: str
) -> None:
    old, new = change
    assert old in PROSE
    rows, result = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": PROSE.replace(old, new)}))
    row = rows["AG-0042"]
    assert term in row["missing"] and term not in row["terms"]
    assert any(i.record_id == "AG-0042" and i.severity == "error" for i in result.output.issues)


def test_clause_numbers_are_not_read_as_values(make_ctx: CtxFactory, tmp_path: Path) -> None:
    text = (
        "# Agreement AG-0042\n\n1. Retailer: RT-1.\n2. Stores: ST-17.\n3. Products: SKU-1.\n"
        "4. Activity: extra facings as per planogram.\n5. Agreed shelf share: 30%.\n6. Term: Sep 2026.\n"
        "7. Monthly fee: INR 50,000.\n8. Compliance threshold: 75%.\n9. Promo code: PC-42.\n"
    )
    rows, _ = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": text}))
    assert values(rows["AG-0042"])["agreed_share_pct"] == "30" and rows["AG-0042"]["missing"] == []


def test_shelf_placement_needs_the_agreed_share(make_ctx: CtxFactory, tmp_path: Path) -> None:
    text = PROSE.replace("an end cap\ndisplay", "eye-level shelf placement")
    rows, _ = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": text}))
    assert rows["AG-0042"]["terms"]["mechanic"]["value"] == "shelf_placement"
    assert "agreed_share_pct" in rows["AG-0042"]["missing"]
    rows, _ = extract(ctx_with(make_ctx, tmp_path / "b", {"AG-0042": text + "Agreed shelf share: 32.5%.\n"}))
    assert (
        rows["AG-0042"]["terms"]["agreed_share_pct"]["value"] == "32.5" and rows["AG-0042"]["missing"] == []
    )


def test_amendments_state_only_what_they_change(make_ctx: CtxFactory, tmp_path: Path) -> None:
    docs = {
        "AG-0042": PROSE,
        "AG-0042_amend_1": "Amendment 1 to AG-0042\nNew monthly fee: Rs 60,000.\nIssued on 2026-09-10.\n",
        "AG-0042_amend_2": "Amendment 2 to AG-0042\nThe agreement now runs from 1 September 2026 until "
        "31 October 2026.\nStores are now ST-17 only.\nNew compliance threshold: 60%.\n",
    }
    rows, _ = extract(ctx_with(make_ctx, tmp_path, docs))
    assert values(rows["AG-0042_amend_1"]) == {"monthly_fee": "60000", "issued_date": "2026-09-10"}
    assert values(rows["AG-0042_amend_2"]) == {
        "start_date": "2026-09-01",
        "end_date": "2026-10-31",
        "store_ids": ["ST-17"],
        "threshold_pct": "60",
    }
    assert rows["AG-0042_amend_1"]["missing"] == [] and rows["AG-0042_amend_2"]["amend_no"] == 2


def test_stores_of_another_retailer_are_reported(make_ctx: CtxFactory, tmp_path: Path) -> None:
    text = PROSE.replace("stores ST-17 and ST-18", "stores ST-17 and ST-21")
    _, result = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": text}))
    assert any(i.check == "foreign_stores" for i in result.output.issues)


def test_missing_document_table_is_incomplete_not_a_crash(make_ctx: CtxFactory, tmp_path: Path) -> None:
    ctx = make_ctx(tmp_path / "empty")
    result = run(ExtractTermsInput(), ExtractTermsSettings(), ctx)
    assert result.output.complete is False and ctx.store.get("clean", "agreement_terms") == []


# ---------------------------------------------------------------- model path (FakeModel, no key)

GOOD = {
    "retailer_id": {"value": "RT-1", "quote": "Bazaar One (RT-1)"},
    "store_ids": {"value": "ST-17|ST-18", "quote": "stores ST-17 and ST-18"},
    "product_ids": {"value": "SKU-1", "quote": "display of SKU-1"},
    "mechanic": {"value": "display", "quote": "end cap"},
    "start_date": {"value": "2026-09-01", "quote": "from 1st September 2026"},
    "end_date": {"value": "2026-09-30", "quote": "until 30th September 2026"},
    "monthly_fee": {"value": "50000", "quote": "INR 50,000 per month"},
    "threshold_pct": {"value": "50", "quote": "50 percent"},
    "promo_code": {"value": "PC-42", "quote": "Claim code PC-42"},
}  # fmt: skip


def reply(data: object) -> ModelReply:
    return ModelReply(text=json.dumps(data), input_tokens=100, output_tokens=50, cost_usd=0.001)


def test_model_reply_is_repaired_once_then_used(make_ctx: CtxFactory, tmp_path: Path) -> None:
    model = FakeModel([ModelReply(text="not json"), reply(GOOD)])
    rows, result = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": PROSE}, model), use_model=True)
    assert rows["AG-0042"]["method"] == "model" and rows["AG-0042"]["missing"] == []
    assert len(model.calls) == 2 and "rejected" in model.calls[1][-1]["content"]
    assert result.record.model_calls == 2 and result.output.model_documents == 1


def test_model_quote_not_in_text_is_rejected_and_rules_take_over(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    bad = {**GOOD, "monthly_fee": {"value": "90000", "quote": "INR 90,000 per month"}}
    model = FakeModel([reply(bad), reply(bad), reply(bad)])
    rows, result = extract(ctx_with(make_ctx, tmp_path, {"AG-0042": PROSE}, model), use_model=True)
    assert rows["AG-0042"]["method"] == "model_fallback"
    assert rows["AG-0042"]["terms"]["monthly_fee"]["value"] == "50000"  # the rules result, not the model's
    assert result.output.model_fallbacks == 1 and len(model.calls) == 3  # 1 + max_repairs (2)


def test_model_timeout_and_call_cap_fall_back_to_rules(make_ctx: CtxFactory, tmp_path: Path) -> None:
    model = FakeModel([ModelTimeout("slow")])
    docs = {"AG-0042": PROSE, "AG-0077": TABLE}
    rows, result = extract(ctx_with(make_ctx, tmp_path, docs, model), use_model=True, max_model_calls=1)
    assert {r["method"] for r in rows.values()} == {"model_fallback"}
    assert result.output.model_capped == 1 and result.output.model_fallbacks == 2
    assert values(rows["AG-0077"])["monthly_fee"] == "12000000"


def test_model_and_rules_disagreements_are_recorded(make_ctx: CtxFactory, tmp_path: Path) -> None:
    other = {**GOOD, "threshold_pct": {"value": "60", "quote": "50 percent"}}
    model = FakeModel([reply(other)])
    _, result = extract(
        ctx_with(make_ctx, tmp_path, {"AG-0042": PROSE}, model), use_model=True, compare_with_rules=True
    )
    assert result.output.disagreements == 1
    assert any(d.subject == "AG-0042.threshold_pct" for d in result.record.decisions)
