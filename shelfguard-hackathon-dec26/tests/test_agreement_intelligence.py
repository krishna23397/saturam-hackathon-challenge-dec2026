"""Spec 03 against generated data (tasks 3.1, 3.3, 3.4, 3.7).

Fast: 300 random agreements and amendments rendered by the generator's templates are read back by
extract_terms (which shares no code with the generator) and resolved; every term must equal the authoring
terms. Slow: on a full generated seed, extract -> resolve -> match equals the oracle's effective terms and
the answer key's agreement_ids on all 600 deductions, for the exact strategy; fuzzy is measured.
"""

from __future__ import annotations

import random
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from blocks.extract_terms.block import ExtractTermsInput, ExtractTermsSettings
from blocks.extract_terms.block import run as extract
from blocks.match_deductions.block import MatchInput, MatchSettings
from blocks.match_deductions.block import run as match
from blocks.resolve_amendments.block import ResolveAmendmentsInput, ResolveAmendmentsSettings
from blocks.resolve_amendments.block import run as resolve
from conftest import CtxFactory
from contract.block import Context
from data.render import render_agreement, render_amendment
from data.sampling import random_amendment, random_terms
from research.matching import score

NAMES = ["MetroBasket", "Kaveri Mart", "Sahyadri Supermarkets", "UrbanCart", "Coastal Grocers"]


def _master(ctx: Context, docs: list[tuple[Any, ...]]) -> None:
    stores: dict[str, dict[str, Any]] = {}
    products: set[str] = set()
    retailers: dict[str, str] = {}
    for terms, amendment, _ in docs:
        retailers[terms.retailer_id] = terms.retailer_name
        for s in [*terms.store_ids, *(amendment.store_ids or ())]:
            stores.setdefault(s, {"store_id": s, "retailer_id": terms.retailer_id, "cluster": f"{s}-solo"})
        for cluster in {terms.cluster, amendment.cluster} - {None}:
            for k in range(3):
                sid = f"{cluster}-S{k}"
                stores[sid] = {"store_id": sid, "retailer_id": terms.retailer_id, "cluster": cluster}
        products.update(terms.product_ids)
    ctx.store.put("clean", "retailers", [{"retailer_id": r, "name": n} for r, n in sorted(retailers.items())])
    ctx.store.put("clean", "stores", list(stores.values()))
    ctx.store.put("clean", "products", [{"product_id": p} for p in sorted(products)])


def test_extract_reads_back_300_rendered_agreements_and_amendments(
    make_ctx: CtxFactory, tmp_path: Path
) -> None:
    rows: list[dict[str, Any]] = []
    docs: list[tuple[Any, ...]] = []
    for i in range(300):
        rng = random.Random(i)
        terms = random_terms(rng)
        aid = f"A{i + 1:03d}"
        retailer = f"R{(i % 5) + 1:03d}"
        cluster = f"{retailer}-CL{i}" if terms.cluster else None
        stores = tuple(f"S{i:03d}{k}" for k in range(len(terms.store_ids))) if not cluster else ()
        terms = terms.__class__(**{
            **terms.__dict__, "agreement_id": aid, "retailer_id": retailer, "retailer_name": NAMES[i % 5],
            "cluster": cluster, "store_ids": stores, "promo_code": f"NV-{retailer}-26-{i:04d}",
        })  # fmt: skip
        amendment = random_amendment(rng, terms)
        amendment = amendment.__class__(**{
            **amendment.__dict__, "agreement_id": aid, "n": 1,
            "cluster": f"{retailer}-CL{i}" if amendment.cluster else None,
            "store_ids": tuple(f"S{i:03d}{k}" for k in range(len(amendment.store_ids)))
            if amendment.store_ids is not None else None,
        })  # fmt: skip
        docs.append((terms, amendment, aid))
        rows.append({"doc_id": aid, "kind": "base", "base_id": aid, "amend_no": None,
                     "text_raw": render_agreement(terms, random.Random(5000 + i))})  # fmt: skip
        rows.append({"doc_id": f"{aid}_amend_1", "kind": "amendment", "base_id": aid, "amend_no": 1,
                     "text_raw": render_amendment(amendment, random.Random(9000 + i))})  # fmt: skip
    ctx = make_ctx(tmp_path / "d")
    _master(ctx, docs)
    ctx.store.put("clean", "agreement_documents", rows)
    result = extract(ExtractTermsInput(), ExtractTermsSettings(), ctx)
    assert result.output.missing_terms == 0, [i.message for i in result.output.issues][:5]
    got = {
        r["doc_id"]: {k: v["value"] for k, v in r["terms"].items()}
        for r in ctx.store.get("clean", "agreement_terms")
    }
    for terms, amendment, aid in docs:
        base = got[aid]
        assert base["retailer_id"] == terms.retailer_id, aid
        assert base.get("cluster") == terms.cluster, aid
        assert base.get("store_ids", []) == sorted(terms.store_ids), aid
        assert base["product_ids"] == list(terms.product_ids) and base["mechanic"] == terms.mechanic, aid
        assert (base["start_date"], base["end_date"]) == (terms.start.isoformat(), terms.end.isoformat()), aid
        assert (
            Decimal(base["monthly_fee"]) == terms.monthly_fee
            and Decimal(base["threshold_pct"]) == terms.threshold_pct
        )
        share = base.get("agreed_share_pct")
        assert (Decimal(share) if share else None) == terms.agreed_share_pct, aid
        assert (
            base["promo_code"] == terms.promo_code and base["signed_date"] == terms.signed_date.isoformat()
        ), aid
        am = got[f"{aid}_amend_1"]
        want: dict[str, Any] = {"issued_date": amendment.issued_date.isoformat()}
        if amendment.start is not None and amendment.end is not None:
            want |= {"start_date": amendment.start.isoformat(), "end_date": amendment.end.isoformat()}
        if amendment.cluster:
            want["cluster"] = amendment.cluster
        if amendment.store_ids is not None:
            want["store_ids"] = sorted(amendment.store_ids)
        if amendment.monthly_fee is not None:
            want["monthly_fee"] = amendment.monthly_fee
        if amendment.threshold_pct is not None:
            want["threshold_pct"] = amendment.threshold_pct
        normal = {k: Decimal(v) if k in ("monthly_fee", "threshold_pct") else v for k, v in am.items()}
        assert normal == want, (aid, am, want)
    resolved = resolve(ResolveAmendmentsInput(), ResolveAmendmentsSettings(check_overlaps=False), ctx)
    assert resolved.output.agreements == 300 and resolved.output.amendments_applied == 300


# ---------------------------------------------------------------- full seed (slow)


@pytest.fixture(scope="module")
def seed_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from data.generate import main as generate

    out = tmp_path_factory.mktemp("s03") / "seed3"
    assert generate(["--seed", "3", "--out", str(out)]) == 0
    return out


def _clean_layer(ctx: Context) -> None:
    from blocks.capture_raw.block import CaptureRawInput, CaptureRawSettings
    from blocks.capture_raw.block import run as capture
    from blocks.standardize_tables.block import StandardizeInput, StandardizeSettings
    from blocks.standardize_tables.block import run as standardize
    from conftest import DATA_TABLES, layer_settings, load_config_file

    capture(
        CaptureRawInput(tables=DATA_TABLES, document_folders=["agreements"]),
        CaptureRawSettings.model_validate(layer_settings("capture_raw")),
        ctx,
    )
    schema = StandardizeSettings.model_validate(load_config_file("statement3_schema.yaml"))
    standardize(StandardizeInput(tables=DATA_TABLES), schema, ctx)
    from blocks.interpret_field_notes.block import InterpretInput, InterpretSettings
    from blocks.interpret_field_notes.block import run as interpret

    interpret(
        InterpretInput(), InterpretSettings.model_validate(layer_settings("interpret_field_notes")), ctx
    )


@pytest.mark.slow
def test_full_seed_terms_and_matching_equal_the_oracle(seed_dir: Path, make_ctx: CtxFactory) -> None:
    import json

    from data.oracle_io import effective_terms, load_documents, read_csv

    ctx = make_ctx(seed_dir)
    _clean_layer(ctx)
    ex = extract(ExtractTermsInput(), ExtractTermsSettings(), ctx)
    assert ex.output.missing_terms == 0 and ex.output.documents >= 140, ex.output.issues[:5]
    rs = resolve(ResolveAmendmentsInput(), ResolveAmendmentsSettings(), ctx)
    assert rs.output.overlaps == 0 and not [i for i in rs.output.issues if i.severity == "error"]

    clusters: dict[str, list[str]] = {}
    for row in read_csv(seed_dir / "stores.csv"):
        clusters.setdefault(row["cluster"], []).append(row["store_id"])
    oracle = effective_terms(load_documents(seed_dir), clusters)
    for t in ctx.store.get("clean", "effective_terms"):
        o = oracle[t["agreement_id"]]
        assert t["store_ids"] == sorted(o.store_ids), t["agreement_id"]
        assert (t["start_date"], t["end_date"]) == (o.start, o.end), t["agreement_id"]
        assert (t["monthly_fee"], t["threshold_pct"]) == (o.monthly_fee, o.threshold_pct), t["agreement_id"]
        assert t["provenance"]["monthly_fee"] == o.provenance["monthly_fee"], t["agreement_id"]
        assert t["promo_code"] == o.promo_code and t["mechanic"] == o.mechanic

    mt = match(MatchInput(), MatchSettings(strategy="exact", compare=["fuzzy"]), ctx)
    key = json.loads((seed_dir / "_key" / "answer_key.json").read_text(encoding="utf-8"))
    exact = score("exact", ctx.store.get("kpi", "match_exact"), key)
    fuzzy = score("fuzzy", ctx.store.get("kpi", "match_fuzzy"), key)
    print(f"\nexact: {exact.exact_set_accuracy:.4f} all, {exact.with_agreement_accuracy:.4f} with agreement")
    print(f"fuzzy: {fuzzy.exact_set_accuracy:.4f} all, {fuzzy.with_agreement_accuracy:.4f} with agreement")
    assert exact.exact_set_accuracy == 1.0, exact.mismatches[:5]
    assert exact.needs_analyst == 0 and mt.output.complete
    assert fuzzy.with_agreement_accuracy >= 0.90

    # spec 04 task 4.4: the deterministic engine equals the answer key on all 600 deductions
    from blocks.decide_findings.block import DecideInput, DecideSettings
    from blocks.decide_findings.block import run as decide_findings

    dr = decide_findings(DecideInput(), DecideSettings(), ctx)
    findings = {r["deduction_id"]: r for r in ctx.store.get("clean", "findings")}
    wrong = []
    for record in key["records"]["deductions"]:
        got = findings[record["deduction_id"]]
        want = (record["finding"], record["reason"], Decimal(str(record["disputable_amount"])))
        if (got["finding"], got["reason"], got["disputable_amount"]) != want:
            wrong.append(
                (record["deduction_id"], want, (got["finding"], got["reason"], got["disputable_amount"]))
            )
    print(f"findings: {600 - len(wrong)}/600 equal the answer key; routes {dr.output.by_route}")
    # Measured gap (spec 04 observations.md): only notes the runtime lexicon cannot read; never the rules.
    assert len(wrong) <= 3, wrong
    tags = {r["deduction_id"]: r["tags"] for r in key["records"]["deductions"]}
    for did, want, _ in wrong:
        assert want[1] == "below_compliance" and "notes_contradict" in tags[did], did
    # ... and stage 5 triage sends every one of them to the agent
    from blocks.investigate_evidence.triage import signals

    terms_by_id = {t["agreement_id"]: t for t in ctx.store.get("clean", "effective_terms")}
    visits = ctx.store.get("clean", "visits_interpreted")
    matches = {m["deduction_id"]: m for m in ctx.store.get("clean", "deduction_matches")}
    deds = {d["deduction_id"]: d for d in ctx.store.get("clean", "deductions")}
    for did, _, _ in wrong:
        month = deds[did]["month"]
        flags = signals(findings[did], matches[did], terms_by_id, visits, month)
        assert any(f.startswith("unread_note_on_true_box") for f in flags), (did, flags)
    wrong_ids = {w[0] for w in wrong}
    limit = Decimal(200000)
    for f in findings.values():
        should = (
            "none"
            if f["finding"] == "valid"
            else (
                "auto_filed"
                if f["finding"] in ("invalid", "partial") and f["disputable_amount"] <= limit
                else "analyst"
            )
        )
        assert f["route"] == should, f["deduction_id"]
    known = {
        "deductions": {d["deduction_id"] for d in ctx.store.get("clean", "deductions")},
        "visits": {str(v["_evidence_id"]) for v in ctx.store.get("clean", "visits")},
        "stores": {s["store_id"] for s in ctx.store.get("clean", "stores")},
        "agreements": {d["doc_id"] for d in ctx.store.get("clean", "agreement_documents")},
    }
    for f in findings.values():
        for e in f["evidence"]:
            assert e["id"] in known[e["source"]], (f["deduction_id"], e)
    filed = sum(1 for f in findings.values() if f["route"] == "auto_filed")
    assert 106 - len(wrong_ids) <= filed <= 106
    assert not any(
        findings[d]["route"] == "auto_filed" and findings[d]["finding"] == "valid" for d in findings
    )
