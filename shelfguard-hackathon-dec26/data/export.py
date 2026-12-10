"""Deterministic writers for DATA_DIR and the raw folder (spec 01 task 1.10, DF-R1, DF-R2).

DATA_DIR holds only the binding files (Statement 3 p3): six CSV tables, agreements/*.md, meta.json and
_key/ (written by generate.py from the oracle). Everything else (source events, authoring terms, the
boundary catalogue) goes to the raw folder, never into DATA_DIR. Money is INR.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from data.render import AgreementTerms, render_agreement, render_amendment
from data.world.erp import ErpData
from data.world.field import FieldData
from data.world.mdm import MasterData
from data.world.plan import Plan
from data.world.pos import PosData
from data.world.rng import Streams
from data.world.tpm import Tpm, Window

HEADERS: dict[str, list[str]] = {
    "retailers": ["retailer_id", "name"],
    "stores": ["store_id", "retailer_id", "region", "cluster"],
    "products": ["product_id", "brand", "category", "list_price"],
    "deductions": [
        "deduction_id",
        "retailer_id",
        "invoice_id",
        "date",
        "period_start",
        "period_end",
        "amount",
        "stores_cited",
        "reference_text",
    ],
    "visits": [
        "visit_id",
        "store_id",
        "date",
        "display_present",
        "shelf_share_pct",
        "promo_price_seen",
        "out_of_stock",
        "rep_notes",
    ],
    "sales_weekly": ["week", "store_id", "product_id", "units", "price"],
}


@dataclass
class World:
    seed: int
    attempt: int
    streams: Streams
    window: Window
    mdm: MasterData
    tpm: Tpm
    plan: Plan
    field: FieldData
    pos: PosData
    erp: ErpData


def fmt_bool(value: bool | None) -> str:
    return "" if value is None else ("true" if value else "false")


def fmt_num(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value.normalize(), "f") if value != value.to_integral_value() else str(int(value))


def fmt_paise(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02d}"


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def agreement_terms(world: World) -> dict[str, AgreementTerms]:
    names = {r.retailer_id: r.name for r in world.mdm.retailers}
    out: dict[str, AgreementTerms] = {}
    for a in world.tpm.agreements:
        out[a.agreement_id] = AgreementTerms(
            agreement_id=a.agreement_id,
            retailer_id=a.retailer_id,
            retailer_name=names[a.retailer_id],
            store_ids=() if a.cluster else tuple(sorted(a.base_stores)),
            cluster=a.cluster,
            product_ids=a.product_ids,
            mechanic=a.mechanic,
            start=world.window.start(a.start_idx),
            end=world.window.end(a.end_idx),
            monthly_fee=a.fee,
            threshold_pct=a.threshold,
            agreed_share_pct=a.share,
            promo_code=a.promo_code,
            signed_date=a.signed,
        )
    return out


def _json_default(value: object) -> object:
    if isinstance(value, dt.date | dt.datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return fmt_num(value)
    if isinstance(value, frozenset | set | tuple):
        return sorted(value)
    raise TypeError(f"cannot serialise {type(value).__name__}")


def write_json(path: Path, data: Any) -> None:
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, default=_json_default) + "\n", encoding="utf-8"
    )


def export_data_dir(world: World, out: Path) -> None:
    out.mkdir(parents=True)
    (out / "agreements").mkdir()
    mdm = world.mdm
    write_csv(out / "retailers.csv", HEADERS["retailers"], ([r.retailer_id, r.name] for r in mdm.retailers))
    write_csv(
        out / "stores.csv",
        HEADERS["stores"],
        (
            [s.store_id, s.retailer_id, s.region, s.cluster]
            for s in sorted(mdm.stores, key=lambda s: s.store_id)
        ),
    )
    write_csv(
        out / "products.csv",
        HEADERS["products"],
        ([p.product_id, p.brand, p.category, fmt_num(p.list_price)] for p in mdm.products),
    )
    write_csv(
        out / "deductions.csv",
        HEADERS["deductions"],
        (
            [
                d.deduction_id,
                d.retailer_id,
                d.invoice_id,
                d.date.isoformat(),
                d.period_start.isoformat(),
                d.period_end.isoformat(),
                fmt_num(d.amount),
                "|".join(d.stores_cited),
                d.reference_text,
            ]
            for d in world.erp.rows
        ),
    )
    write_csv(
        out / "visits.csv",
        HEADERS["visits"],
        (
            [
                v.visit_id,
                v.store_id,
                v.day.isoformat(),
                fmt_bool(v.display_present),
                fmt_num(v.shelf_share_pct),
                fmt_bool(v.promo_price_seen),
                fmt_bool(v.out_of_stock),
                v.note or "",
            ]
            for v in world.field.visits
        ),
    )
    write_csv(
        out / "sales_weekly.csv",
        HEADERS["sales_weekly"],
        ([w.isoformat(), s, p, str(u), fmt_paise(price)] for w, s, p, u, price in world.pos.weekly),
    )
    for aid, terms in agreement_terms(world).items():
        text = render_agreement(terms, world.streams.get(f"doc:{aid}"))
        (out / "agreements" / f"{aid}.md").write_text(text, encoding="utf-8")
    for a in world.tpm.agreements:
        for amendment in a.amendments:
            doc_id = f"{a.agreement_id}_amend_{amendment.n}"
            text = render_amendment(amendment, world.streams.get(f"doc:{doc_id}"))
            (out / "agreements" / f"{doc_id}.md").write_text(text, encoding="utf-8")
    meta = {
        "statement": 3,
        "seed": world.seed,
        "as_of_date": world.window.as_of.isoformat(),
        "params": {"auto_file_limit_inr": 200000},
    }
    write_json(out / "meta.json", meta)


def catalogue(world: World) -> list[dict[str, Any]]:
    """Boundary cases by deduction id, with the store-months of store-level recipes (raw folder only)."""
    ids = world.erp.id_by_key
    entries: list[dict[str, Any]] = []
    for x in world.plan.intents:
        for kind in x.boundaries:
            entries.append({"kind": kind, "deduction_id": ids[x.key], "agreement_ids": list(x.agreement_ids)})
    for recipe, cells in sorted(world.field.recipe_stores.items()):
        for store, month in cells:
            entries.append(
                {
                    "kind": f"store_{recipe}",
                    "store_id": store,
                    "month": world.window.start(month).isoformat()[:7],
                }
            )
    return entries


def export_raw(world: World, raw: Path) -> None:
    raw.mkdir(parents=True)
    mdm = world.mdm
    batch = f"mdm-{world.seed}"
    snapshot = {
        "source_event_id": f"{batch}-001",
        "event_time": f"{(world.window.months[0] - dt.timedelta(days=60)).isoformat()}T06:00:00",
        "ingest_time": f"{(world.window.months[0] - dt.timedelta(days=60)).isoformat()}T06:05:00",
        "batch_id": batch,
        "retailers": [r.__dict__ for r in mdm.retailers],
        "stores": [s.__dict__ for s in mdm.stores],
        "products": [{**p.__dict__, "list_price": fmt_num(p.list_price)} for p in mdm.products],
        "assortments": {s: sorted(ps) for s, ps in sorted(mdm.assortments.items())},
    }
    write_json(raw / "mdm_snapshot.json", snapshot)
    terms = agreement_terms(world)
    tpm_terms: dict[str, Any] = {}
    for a in world.tpm.agreements:
        tpm_terms[a.agreement_id] = {
            k: v for k, v in terms[a.agreement_id].__dict__.items() if k != "retailer_name"
        }
        for amendment in a.amendments:
            tpm_terms[f"{a.agreement_id}_amend_{amendment.n}"] = dict(amendment.__dict__)
    write_json(raw / "tpm_terms.json", tpm_terms)
    with (raw / "field_forms.jsonl").open("w", encoding="utf-8") as handle:
        for v in world.field.visits:
            record = {
                "visit_id": v.visit_id,
                "store_id": v.store_id,
                "rep_id": v.rep_id,
                "observed_time": v.observed.isoformat(),
                "ingest_time": v.ingest.isoformat(),
                "answers": {
                    "display_present": "not_observed" if v.display_present is None else v.display_present,
                    "shelf_share_pct": "not_observed"
                    if v.shelf_share_pct is None
                    else fmt_num(v.shelf_share_pct),
                    "promo_price_seen": "not_observed" if v.promo_price_seen is None else v.promo_price_seen,
                    "out_of_stock": v.out_of_stock,
                },
                "note": v.note,
                "note_language": v.language or None,
                "note_category": v.category or None,
                "origin": v.origin,
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    if world.pos.daily:
        write_csv(
            raw / "pos_daily.csv",
            ["date", "store_id", "product_id", "units", "price"],
            ([d.isoformat(), s, p, str(u), fmt_paise(price)] for d, s, p, u, price in world.pos.daily),
        )
    with (raw / "erp_events.jsonl").open("w", encoding="utf-8") as handle:
        for event in world.erp.events:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
    write_json(raw / "boundary_catalogue.json", catalogue(world))
    intents = [
        {
            "deduction_id": world.erp.id_by_key[x.key],
            "group": x.group,
            "agreement_ids": list(x.agreement_ids),
            "disputable_amount": int(x.disputable),
            "style": x.style,
            "duplicate_of": world.erp.id_by_key[x.duplicate_of] if x.duplicate_of is not None else None,
            "boundaries": x.boundaries,
        }
        for x in sorted(world.plan.intents, key=lambda x: world.erp.id_by_key[x.key])
    ]
    write_json(raw / "plan_intent.json", intents)
