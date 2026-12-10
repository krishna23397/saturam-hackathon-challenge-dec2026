"""ERP and retailer finance: invoices and deduction lines (spec 01 task 1.9, DF-R5, DF-R9).

Chronology: a deduction's date is 5 to 60 days after its period ends and on or before as_of. A duplicate
repeat comes after its original, or on the same date with a higher id. Ids are given after sorting by date,
so they follow time. Amounts are INR, whole rupees. Reference texts are messy and never leak the answer.
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from string import Template
from typing import Any

import yaml

from data.config import GeneratorConfig
from data.oracle import compact
from data.world.mdm import MasterData
from data.world.plan import Intent, Plan
from data.world.rng import PlanError, Streams
from data.world.tpm import Agreement, Tpm, Window

REFERENCES_PATH = Path(__file__).parents[1] / "templates" / "references.yaml"


@dataclass
class DeductionRow:
    deduction_id: str
    retailer_id: str
    invoice_id: str
    date: dt.date
    period_start: dt.date
    period_end: dt.date
    amount: Decimal
    stores_cited: tuple[str, ...]
    reference_text: str
    intent: Intent


@dataclass
class ErpData:
    rows: list[DeductionRow]
    events: list[dict[str, Any]]
    id_by_key: dict[int, str]


@lru_cache(maxsize=1)
def load_references(path: Path = REFERENCES_PATH) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("references.yaml must be a mapping")
    return data


def noisy_code(code: str, rng: random.Random) -> str:
    variants = [
        code.lower(),
        code.replace("-", " "),
        code.replace("-", ""),
        code.replace("-", " ").lower(),
        "NV " + code[3:],
        code[:1] + code[1:].lower(),
    ]
    return rng.choice(variants)


def noisy_id(agreement_id: str, rng: random.Random) -> str:
    return rng.choice(
        [agreement_id, agreement_id, agreement_id.lower(), f"{agreement_id[0]}-{agreement_id[1:]}"]
    )


class Erp:
    def __init__(self, cfg: GeneratorConfig, streams: Streams, mdm: MasterData, tpm: Tpm, window: Window):
        self.cfg = cfg
        self.rng = streams.get("erp")
        self.text_rng = streams.get("references")
        self.mdm = mdm
        self.tpm = tpm
        self.window = window
        self.by_id = tpm.by_id
        self.refs = load_references()
        self.known: dict[str, set[str]] = {}
        for a in tpm.agreements:
            self.known.setdefault(a.retailer_id, set()).update(
                {compact(a.agreement_id), compact(a.promo_code)}
            )
        self.all_ids = {a.agreement_id for a in tpm.agreements}
        self.invoice_counter = {r.retailer_id: self.rng.randint(100000, 400000) for r in mdm.retailers}

    def invoice(self, retailer: str) -> str:
        self.invoice_counter[retailer] += self.rng.randint(1, 9)
        return f"INV-{retailer}-{self.invoice_counter[retailer]:06d}"

    def unknown(self, style: str, retailer: str) -> str:
        rng = self.text_rng
        known = self.known.get(retailer, set())
        for _ in range(500):
            if style == "unknown_id":
                text = f"A{rng.randint(700, 999):03d}"
                if text in self.all_ids:
                    continue
            elif style == "near_miss":
                own = sorted(a.promo_code for a in self.tpm.agreements if a.retailer_id == retailer)
                if not own:
                    style = "retired_code"
                    continue
                base = rng.choice(own)
                last = base[-1]
                text = base[:-1] + rng.choice([d for d in "0123456789" if d != last])
            else:
                text = f"NV-{retailer}-24-{rng.randint(1, 9999):04d}"
            if compact(text) not in known:
                return text
        raise PlanError(f"cannot invent an unknown reference for {retailer}")

    def reference(self, x: Intent, invoice: str) -> str:
        rng = self.text_rng
        period = self.window.start(x.month)
        month = period.strftime(rng.choice(self.refs["month_formats"]))
        ags: list[Agreement] = [self.by_id[aid] for aid in x.agreement_ids]
        mechanic = ags[0].mechanic if ags else rng.choice(sorted(self.refs["mechanic_words"]))
        mech = rng.choice(self.refs["mechanic_words"][mechanic])
        if ags and ags[0].eff_cluster and rng.random() < 0.6:
            place = ags[0].eff_cluster
        else:
            place = rng.choice(x.cited)
        values = {
            "code": ags[0].promo_code if ags else "",
            "code_noisy": noisy_code(ags[0].promo_code, rng) if ags else "",
            "id": noisy_id(ags[0].agreement_id, rng) if ags else "",
            "ref1": "",
            "ref2": "",
            "month": month,
            "mech": mech,
            "place": place,
            "invoice": invoice,
            "unknown": self.unknown(x.style, x.retailer_id)
            if x.group == "no_agreement" and x.style != "free_text"
            else "",
        }
        if x.style == "two_refs":
            refs = []
            for a in ags:
                if rng.random() < 0.5:
                    refs.append(a.promo_code if rng.random() < 0.5 else noisy_code(a.promo_code, rng))
                else:
                    refs.append(noisy_id(a.agreement_id, rng))
            values["ref1"], values["ref2"] = refs
        return Template(rng.choice(self.refs["styles"][x.style])).substitute(values)

    def build(self, plan: Plan) -> ErpData:
        rng = self.rng
        as_of = self.window.as_of
        by_key = {x.key: x for x in plan.intents}
        dates: dict[int, dt.date] = {}
        tiebreak: dict[int, float] = {}
        for x in plan.intents:
            if x.duplicate_of is not None:
                continue
            period_end = self.window.end(x.month)
            room = (as_of - period_end).days
            if room < 5:
                raise PlanError(f"period {period_end} leaves no room before as_of {as_of}")
            dates[x.key] = period_end + dt.timedelta(days=rng.randint(5, min(60, room)))
            tiebreak[x.key] = rng.random()
        for x in plan.intents:
            if x.duplicate_of is None:
                continue
            original = dates[x.duplicate_of]
            room = (as_of - original).days
            if x.same_date or room < 1:
                dates[x.key] = original
                tiebreak[x.key] = tiebreak[x.duplicate_of] + 1e-9
            else:
                dates[x.key] = original + dt.timedelta(days=rng.randint(1, min(30, room)))
                tiebreak[x.key] = rng.random()
        order = sorted(plan.intents, key=lambda x: (dates[x.key], tiebreak[x.key], x.key))
        rows: list[DeductionRow] = []
        events: list[dict[str, Any]] = []
        id_by_key: dict[int, str] = {}
        for n, x in enumerate(order, start=1):
            deduction_id = f"D{n:04d}"
            id_by_key[x.key] = deduction_id
            invoice = self.invoice(x.retailer_id)
            day = dates[x.key]
            text = self.reference(x, invoice)
            rows.append(
                DeductionRow(
                    deduction_id=deduction_id,
                    retailer_id=x.retailer_id,
                    invoice_id=invoice,
                    date=day,
                    period_start=self.window.start(x.month),
                    period_end=self.window.end(x.month),
                    amount=x.amount,
                    stores_cited=x.cited,
                    reference_text=text,
                    intent=x,
                )
            )
            issued = day - dt.timedelta(days=rng.randint(3, 20))
            gross = int(x.amount) * rng.randint(3, 12)
            events.append(
                {
                    "event": "invoice_issued",
                    "invoice_id": invoice,
                    "retailer_id": x.retailer_id,
                    "event_time": f"{issued.isoformat()}T10:00:00",
                    "gross_amount_inr": gross,
                }
            )
            events.append(
                {
                    "event": "short_payment",
                    "invoice_id": invoice,
                    "deduction_id": deduction_id,
                    "amount_inr": int(x.amount),
                    "event_time": f"{day.isoformat()}T12:00:00",
                    "ingest_time": f"{(day + dt.timedelta(days=rng.randint(0, 2))).isoformat()}T18:00:00",
                }
            )
            events.append({"event": "claim_line", "deduction_id": deduction_id, "reference_text": text})
        for x in plan.intents:
            if x.duplicate_of is not None and by_key[x.duplicate_of].key not in id_by_key:
                raise PlanError("duplicate without an original")
        return ErpData(rows, events, id_by_key)


def build_erp(
    cfg: GeneratorConfig, streams: Streams, mdm: MasterData, tpm: Tpm, window: Window, plan: Plan
) -> ErpData:
    return Erp(cfg, streams, mdm, tpm, window).build(plan)
