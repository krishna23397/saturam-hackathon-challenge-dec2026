"""Oracle file layer: exported files -> oracle inputs -> answer key (spec 01 task 1.10, D1-2, D1-10).

Reads DATA_DIR only: the CSVs, and the agreement documents parsed by `data/docparse.py` (never the
authoring terms). Effective terms apply amendments in ascending number, one term at a time; clusters
expand from stores.csv. A note's category comes from exact pool lookup (design D1-4).
"""

from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from data.docparse import ParsedAgreement, ParsedAmendment, parse_document
from data.notes import load_note_pools
from data.oracle import Agreement, Deduction, Mechanic, Verdict, Visit, evaluate


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def parse_bool(value: str) -> bool | None:
    if value == "":
        return None
    if value in ("true", "false"):
        return value == "true"
    raise ValueError(f"not a boolean: {value!r}")


@dataclass
class EffectiveTerms:
    agreement_id: str
    retailer_id: str
    cluster: str | None
    store_ids: frozenset[str]
    product_ids: tuple[str, ...]
    mechanic: Mechanic
    start: dt.date
    end: dt.date
    monthly_fee: Decimal
    threshold_pct: Decimal
    agreed_share_pct: Decimal | None
    promo_code: str
    base_start: dt.date
    base_end: dt.date
    base_cluster: str | None
    amendments: list[int] = field(default_factory=list)
    provenance: dict[str, str] = field(default_factory=dict)


def load_documents(data_dir: Path) -> dict[str, ParsedAgreement | ParsedAmendment]:
    return {
        path.stem: parse_document(path.stem, path.read_text(encoding="utf-8"))
        for path in sorted((data_dir / "agreements").glob("*.md"))
    }


def effective_terms(
    docs: dict[str, ParsedAgreement | ParsedAmendment], clusters: dict[str, list[str]]
) -> dict[str, EffectiveTerms]:
    terms: dict[str, EffectiveTerms] = {}
    for doc_id, doc in docs.items():
        if isinstance(doc, ParsedAgreement):
            stores = frozenset(clusters.get(doc.cluster, [])) if doc.cluster else frozenset(doc.store_ids)
            terms[doc.agreement_id] = EffectiveTerms(
                agreement_id=doc.agreement_id,
                retailer_id=doc.retailer_id,
                cluster=doc.cluster,
                store_ids=stores,
                product_ids=doc.product_ids,
                mechanic=doc.mechanic,
                start=doc.start,
                end=doc.end,
                monthly_fee=doc.monthly_fee,
                threshold_pct=doc.threshold_pct,
                agreed_share_pct=doc.agreed_share_pct,
                promo_code=doc.promo_code,
                base_start=doc.start,
                base_end=doc.end,
                base_cluster=doc.cluster,
                provenance={k: doc_id for k in ("dates", "stores", "monthly_fee", "threshold_pct")},
            )
    amendments = sorted(
        ((doc_id, doc) for doc_id, doc in docs.items() if isinstance(doc, ParsedAmendment)),
        key=lambda item: (item[1].agreement_id, item[1].n),
    )
    for doc_id, amendment in amendments:
        t = terms.get(amendment.agreement_id)
        if t is None:
            raise ValueError(f"{doc_id}: amends unknown agreement {amendment.agreement_id}")
        t.amendments.append(amendment.n)
        if amendment.start is not None and amendment.end is not None:
            t.start, t.end = amendment.start, amendment.end
            t.provenance["dates"] = doc_id
        if amendment.cluster is not None:
            t.cluster, t.store_ids = amendment.cluster, frozenset(clusters.get(amendment.cluster, []))
            t.provenance["stores"] = doc_id
        elif amendment.store_ids is not None:
            t.cluster, t.store_ids = None, frozenset(amendment.store_ids)
            t.provenance["stores"] = doc_id
        if amendment.monthly_fee is not None:
            t.monthly_fee = amendment.monthly_fee
            t.provenance["monthly_fee"] = doc_id
        if amendment.threshold_pct is not None:
            t.threshold_pct = amendment.threshold_pct
            t.provenance["threshold_pct"] = doc_id
    return terms


@dataclass
class Loaded:
    terms: dict[str, EffectiveTerms]
    deductions: list[Deduction]
    visits: list[Visit]
    unknown_notes: list[str]


def load(data_dir: Path) -> Loaded:
    stores = read_csv(data_dir / "stores.csv")
    clusters: dict[str, list[str]] = {}
    for row in stores:
        clusters.setdefault(row["cluster"], []).append(row["store_id"])
    terms = effective_terms(load_documents(data_dir), clusters)
    deductions = [
        Deduction(
            deduction_id=row["deduction_id"],
            retailer_id=row["retailer_id"],
            date=dt.date.fromisoformat(row["date"]),
            period_start=dt.date.fromisoformat(row["period_start"]),
            period_end=dt.date.fromisoformat(row["period_end"]),
            amount=Decimal(row["amount"]),
            stores_cited=tuple(s for s in row["stores_cited"].split("|") if s),
            reference_text=row["reference_text"],
        )
        for row in read_csv(data_dir / "deductions.csv")
    ]
    pools = load_note_pools()
    visits: list[Visit] = []
    unknown: list[str] = []
    for row in read_csv(data_dir / "visits.csv"):
        note = row["rep_notes"]
        found = pools.classify(note) if note else None
        if note and found is None:
            unknown.append(row["visit_id"])
        category = found[1] if found else ""
        share = row["shelf_share_pct"]
        visits.append(
            Visit(
                visit_id=row["visit_id"],
                store_id=row["store_id"],
                date=dt.date.fromisoformat(row["date"]),
                display_present=parse_bool(row["display_present"]),
                shelf_share_pct=Decimal(share) if share else None,
                promo_price_seen=parse_bool(row["promo_price_seen"]),
                out_of_stock=parse_bool(row["out_of_stock"]),
                negative_display=category == "negative_display",
                negative_price=category == "negative_price",
            )
        )
    return Loaded(terms, deductions, visits, unknown)


def oracle_agreements(terms: dict[str, EffectiveTerms]) -> list[Agreement]:
    return [
        Agreement(
            agreement_id=t.agreement_id,
            retailer_id=t.retailer_id,
            store_ids=t.store_ids,
            start=t.start,
            end=t.end,
            monthly_fee=t.monthly_fee,
            threshold_pct=t.threshold_pct,
            mechanic=t.mechanic,
            agreed_share_pct=t.agreed_share_pct,
            promo_code=t.promo_code,
        )
        for t in sorted(terms.values(), key=lambda t: t.agreement_id)
    ]


def tags_for(verdict: Verdict, terms: dict[str, EffectiveTerms]) -> list[str]:
    tags: list[str] = []
    if verdict.reason == "duplicate":
        tags.append("duplicate")
    if len(verdict.agreement_ids) == 2:
        tags.append("two_promotions")
    if verdict.facts and any(2 * f.visited <= f.stores for f in verdict.facts):
        tags.append("missing_visits")
    if verdict.facts and sum(f.overridden_visits for f in verdict.facts) > 0:
        tags.append("notes_contradict")
    if any(terms[a].amendments for a in verdict.agreement_ids):
        tags.append("amended")
    return tags


def money(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


def answer_key(data_dir: Path, seed: int) -> dict[str, Any]:
    loaded = load(data_dir)
    verdicts = evaluate(oracle_agreements(loaded.terms), loaded.deductions, loaded.visits)
    records = [
        {
            "deduction_id": v.deduction_id,
            "agreement_ids": list(v.agreement_ids),
            "finding": v.finding,
            "reason": v.reason,
            "disputable_amount": money(v.disputable_amount),
            "tags": tags_for(v, loaded.terms),
        }
        for v in sorted(verdicts.values(), key=lambda v: v.deduction_id)
    ]
    return {"statement": 3, "seed": seed, "records": {"deductions": records}}
