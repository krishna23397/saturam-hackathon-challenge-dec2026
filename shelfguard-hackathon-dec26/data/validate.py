"""Independent validation of a generated data folder (spec 01 task 1.11, DF-R13, DF-R14).

Reads files only. It never imports the generator, the slot plan or `data/oracle.py`: matching, effective
terms and the seven finding rules are re-implemented here from Statement 3 p2 and SCHEMA.md, so a bug in
the generator's oracle cannot hide itself. It uses the document parser (`data/docparse.py`, which shares no
code with the renderer) and the committed note pools (`data/notes.py`) to read the data.

Modes: `binding` needs only DATA_DIR (the judges' view: no raw folder, `_key/` optional); `full` also
compares with `_key/answer_key.json` and the raw folder (authoring terms, daily sales, boundary catalogue).
Each check has a level: M (mandatory, from the statement or handbook) or P (preferred, from our spec).

    python -m data.validate DATA_DIR [--raw RAW] [--mode full|binding] [--strict] [--json PATH]
"""

from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml

from data.docparse import ParsedAgreement, ParsedAmendment, ParseError, parse_document
from data.notes import load_note_pools, normalise

# Binding layout (Statement 3 p3), written out again on purpose: the validator does not trust export.py.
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
PLANTED = {
    ("invalid", "duplicate"): 20,
    ("invalid", "outside_dates"): 20,
    ("invalid", "wrong_stores"): 20,
    ("invalid", "below_compliance"): 20,
    ("partial", "over_fee"): 40,
    ("no_agreement", ""): 15,
    ("insufficient_evidence", ""): 10,
    ("valid", ""): 455,
}
LIMIT = Decimal(200000)
REGIONS = {"North", "South", "East", "West", "Central"}
TAGS = ("duplicate", "two_promotions", "missing_visits", "notes_contradict", "amended")
LOOKALIKE = (re.compile(r"^A\d{3,}$"), re.compile(r"^NV[A-Z]\d{3}\d{2}\d{4}$"))
PROMO_LOOKALIKE = LOOKALIKE[1]
TOKEN = re.compile(r"[A-Za-z0-9]+")
LEAK = re.compile(
    r"duplicate|invalid|over.?fee|planted|partial|no.?agreement|wrong.?store|outside.?date|insufficient"
    r"|below.?compliance|two.?promotion|missing.?visit|notes.?contradict|answer.?key",
    re.IGNORECASE,
)
LEXICON_PATH = Path(__file__).parents[1] / "usecase" / "config" / "notes_lexicon.yaml"
REQUIRED_BOUNDARIES = (
    "rate_equal",
    "half_coverage",
    "notes_nondecisive",
    "amount_equal_fee",
    "fallback_amended_dates",
    "notes_decisive",
    "rate_just_below",
    "below_amount_over_fee",
    "disputable_at_limit",
    "fee_plus_one",
    "disputable_above_limit",
    "insufficient_one_below_half",
    "cluster_amended_stores",
    "outside_after_amendment",
    "outside_also_below",
    "duplicate_also_outside",
    "duplicate_same_date",
    "two_promotions_valid",
    "two_promotions_one_fails",
    "store_oos_half",
    "store_share_equal",
    "store_mech_half",
    "store_empty_fail",
)


# ---------------------------------------------------------------- results


@dataclass
class Check:
    name: str
    level: str  # M or P
    status: str = "pass"
    failures: int = 0
    examples: list[str] = field(default_factory=list)
    observed: dict[str, Any] = field(default_factory=dict)

    def fail(self, message: str) -> None:
        self.status = "fail"
        self.failures += 1
        if len(self.examples) < 20:
            self.examples.append(message)


# ---------------------------------------------------------------- reading


def month_of(day: dt.date) -> str:
    return day.isoformat()[:7]


def last_day(day: dt.date) -> int:
    return calendar.monthrange(day.year, day.month)[1]


def to_date(value: str) -> dt.date | None:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def to_dec(value: str) -> Decimal | None:
    if not re.fullmatch(r"-?\d+(\.\d{1,2})?", value):
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def to_bool(value: str) -> bool | None:
    return {"true": True, "false": False}.get(value)


def compact(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", code).upper()


@dataclass
class Terms:
    agreement_id: str
    retailer_id: str
    base_cluster: str | None
    base_stores: frozenset[str]
    stores: frozenset[str]
    products: tuple[str, ...]
    mechanic: str
    base_start: dt.date
    base_end: dt.date
    start: dt.date
    end: dt.date
    fee: Decimal
    threshold: Decimal
    share: Decimal | None
    promo_code: str
    signed: dt.date | None
    amendments: list[ParsedAmendment] = field(default_factory=list)
    stores_amended: bool = False

    def months(self) -> list[str]:
        out: list[str] = []
        day = self.start
        while day <= self.end:
            out.append(month_of(day))
            day = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return out


@dataclass
class Outcome:
    deduction_id: str
    agreement_ids: list[str]
    finding: str
    reason: str
    disputable: Decimal
    tags: list[str]
    named: list[str]
    unknown: list[str]
    facts: list[dict[str, Any]]
    earlier: str | None = None


class Data:
    def __init__(self, data_dir: Path, raw_dir: Path | None) -> None:
        self.dir = data_dir
        self.raw = raw_dir
        self.problems: list[str] = []
        self.raw_rows: dict[str, list[list[str]]] = {}
        self.tables: dict[str, list[dict[str, str]]] = {}
        for table, header in HEADERS.items():
            path = data_dir / f"{table}.csv"
            if not path.exists():
                self.problems.append(f"missing {table}.csv")
                self.tables[table] = []
                continue
            try:
                text = path.read_bytes().decode("utf-8")
            except UnicodeDecodeError as exc:
                self.problems.append(f"{table}.csv is not UTF-8: {exc}")
                text = path.read_bytes().decode("utf-8", errors="replace")
            rows = list(csv.reader(text.splitlines()))
            self.raw_rows[table] = rows
            got = rows[0] if rows else []
            if got != header:
                self.problems.append(f"{table}.csv header {got} != {header}")
            self.tables[table] = [dict(zip(got, r, strict=False)) for r in rows[1:]]
        meta_path = data_dir / "meta.json"
        self.meta: dict[str, Any] = (
            json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        )
        key_path = data_dir / "_key" / "answer_key.json"
        self.key: dict[str, Any] | None = (
            json.loads(key_path.read_text(encoding="utf-8")) if key_path.exists() else None
        )
        self.as_of = to_date(str(self.meta.get("as_of_date", ""))) or dt.date.max
        self.docs: dict[str, ParsedAgreement | ParsedAmendment] = {}
        self.doc_errors: dict[str, str] = {}
        for path in (
            sorted((data_dir / "agreements").glob("*.md")) if (data_dir / "agreements").exists() else []
        ):
            try:
                self.docs[path.stem] = parse_document(path.stem, path.read_text(encoding="utf-8"))
            except ParseError as exc:
                self.doc_errors[path.stem] = str(exc)
        self.pools = load_note_pools()
        self.derive()

    def derive(self) -> None:
        """Everything computed from the loaded tables and documents (re-run after a test mutates them)."""
        self.stores = {r["store_id"]: r for r in self.tables["stores"]}
        self.clusters: dict[str, list[str]] = defaultdict(list)
        for r in self.tables["stores"]:
            self.clusters[r["cluster"]].append(r["store_id"])
        self.terms = self._terms()
        self.visits_by_cell: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for r in self.tables["visits"]:
            day = to_date(r.get("date", ""))
            if day is None:
                continue
            note = r.get("rep_notes", "")
            found = self.pools.classify(note) if note else None
            share = to_dec(r.get("shelf_share_pct", "")) if r.get("shelf_share_pct") else None
            self.visits_by_cell[(r["store_id"], month_of(day))].append(
                {
                    "visit_id": r["visit_id"],
                    "display": to_bool(r.get("display_present", "")),
                    "promo": to_bool(r.get("promo_price_seen", "")),
                    "share": share,
                    "oos": r.get("out_of_stock") == "true",
                    "category": found[1] if found else ("unknown" if note else ""),
                    "language": found[0] if found else "",
                    "note": note,
                }
            )
        self.outcomes: dict[str, Outcome] = {}
        self.convention_errors: list[str] = []
        self._evaluate()

    # -------------------------------------------------------- effective terms (own implementation)

    def _terms(self) -> dict[str, Terms]:
        terms: dict[str, Terms] = {}
        for doc in self.docs.values():
            if isinstance(doc, ParsedAgreement):
                stores = (
                    frozenset(self.clusters.get(doc.cluster, [])) if doc.cluster else frozenset(doc.store_ids)
                )
                terms[doc.agreement_id] = Terms(
                    doc.agreement_id,
                    doc.retailer_id,
                    doc.cluster,
                    stores,
                    stores,
                    doc.product_ids,
                    doc.mechanic,
                    doc.start,
                    doc.end,
                    doc.start,
                    doc.end,
                    doc.monthly_fee,
                    doc.threshold_pct,
                    doc.agreed_share_pct,
                    doc.promo_code,
                    doc.signed_date,
                )
        for doc in self.docs.values():
            if isinstance(doc, ParsedAmendment) and doc.agreement_id in terms:
                terms[doc.agreement_id].amendments.append(doc)
        for t in terms.values():
            for am in sorted(t.amendments, key=lambda a: a.n):  # numeric order: _amend_10 after _amend_9
                if am.start is not None and am.end is not None:
                    t.start, t.end = am.start, am.end
                if am.cluster is not None:
                    t.stores, t.stores_amended = frozenset(self.clusters.get(am.cluster, [])), True
                elif am.store_ids is not None:
                    t.stores, t.stores_amended = frozenset(am.store_ids), True
                if am.monthly_fee is not None:
                    t.fee = am.monthly_fee
                if am.threshold_pct is not None:
                    t.threshold = am.threshold_pct
        return terms

    # -------------------------------------------------------- matching and rules (own implementation)

    def read_reference(self, text: str, retailer: str) -> tuple[list[str], list[str]]:
        codes: dict[str, str] = {}
        for t in self.terms.values():
            if t.retailer_id == retailer:
                codes[compact(t.agreement_id)] = t.agreement_id
                codes[compact(t.promo_code)] = t.agreement_id
        tokens = [x.upper() for x in TOKEN.findall(text)]
        spans = [
            (i, j, "".join(tokens[i:j])) for i in range(len(tokens)) for j in range(i + 1, len(tokens) + 1)
        ]
        named: set[str] = set()
        covered: set[int] = set()
        for i, j, joined in spans:
            if joined in codes:
                named.add(codes[joined])
                covered.update(range(i, j))
        unknown = sorted(
            {
                joined
                for i, j, joined in spans
                if joined not in codes
                and not covered.intersection(range(i, j))
                and any(p.fullmatch(joined) for p in LOOKALIKE)
            }
        )
        return sorted(named), unknown

    def fits(self, retailer: str, cited: set[str], start: dt.date, end: dt.date) -> list[str]:
        return sorted(
            t.agreement_id
            for t in self.terms.values()
            if t.retailer_id == retailer and cited <= t.stores and t.start <= start and end <= t.end
        )

    def shown(self, v: dict[str, Any], t: Terms, use_notes: bool = True) -> bool:
        if t.mechanic == "display":
            return v["display"] is True and not (use_notes and v["category"] == "negative_display")
        if t.mechanic == "price_cut":
            return v["promo"] is True and not (use_notes and v["category"] == "negative_price")
        return v["share"] is not None and t.share is not None and v["share"] >= t.share

    def facts(self, t: Terms, month: str, use_notes: bool = True) -> dict[str, Any]:
        visited = complying = overridden = 0
        failing: list[str] = []
        for store in sorted(t.stores):
            visits = self.visits_by_cell.get((store, month), [])
            if not visits:
                continue
            visited += 1
            n = len(visits)
            shown = sum(1 for v in visits if self.shown(v, t, use_notes))
            oos = sum(1 for v in visits if v["oos"])
            overridden += sum(1 for v in visits if self.shown(v, t, False) and not self.shown(v, t, True))
            if 2 * shown > n and 2 * oos <= n:
                complying += 1
            else:
                failing.append(store)
        return {
            "agreement_id": t.agreement_id,
            "stores": len(t.stores),
            "visited": visited,
            "complying": complying,
            "overridden": overridden,
            "threshold": t.threshold,
            "failing": failing,
        }

    def _evaluate(self) -> None:
        rows = self.tables["deductions"]
        matched: dict[str, list[str]] = {}
        refs: dict[str, tuple[list[str], list[str]]] = {}
        for r in rows:
            named, unknown = self.read_reference(r["reference_text"], r["retailer_id"])
            refs[r["deduction_id"]] = (named, unknown)
            cited = {s for s in r["stores_cited"].split("|") if s}
            start, end = to_date(r["period_start"]), to_date(r["period_end"])
            if named and unknown:
                self.convention_errors.append(f"{r['deduction_id']}: names {named} and unknown {unknown}")
            if named:
                matched[r["deduction_id"]] = named
            elif unknown or start is None or end is None:
                matched[r["deduction_id"]] = []
            else:
                fit = self.fits(r["retailer_id"], cited, start, end)
                if len(fit) > 1:
                    self.convention_errors.append(f"{r['deduction_id']}: fallback fits {fit}")
                matched[r["deduction_id"]] = fit[:1]
        earlier: dict[str, str] = {}
        first: dict[tuple[tuple[str, ...], str], str] = {}
        for r in sorted(rows, key=lambda r: (r["date"], r["deduction_id"])):
            key_ids = tuple(matched[r["deduction_id"]])
            if not key_ids:
                continue
            key = (key_ids, r["period_start"])
            if key in first:
                earlier[r["deduction_id"]] = first[key]
            else:
                first[key] = r["deduction_id"]
        for r in rows:
            did = r["deduction_id"]
            ids = matched[did]
            amount = to_dec(r["amount"]) or Decimal(0)
            cited = {s for s in r["stores_cited"].split("|") if s}
            start, end = to_date(r["period_start"]), to_date(r["period_end"])
            out = Outcome(
                did, ids, "valid", "", Decimal(0), [], refs[did][0], refs[did][1], [], earlier.get(did)
            )
            ts = [self.terms[a] for a in ids]
            if not ts:
                out.finding = "no_agreement"
            elif did in earlier:
                out.finding, out.reason, out.disputable = "invalid", "duplicate", amount
            elif start is None or end is None or any(not (t.start <= start and end <= t.end) for t in ts):
                out.finding, out.reason, out.disputable = "invalid", "outside_dates", amount
            elif not cited <= set().union(*(t.stores for t in ts)):
                out.finding, out.reason, out.disputable = "invalid", "wrong_stores", amount
            else:
                out.facts = [self.facts(t, month_of(start)) for t in ts]
                fee = sum((t.fee for t in ts), Decimal(0))
                if any(2 * f["visited"] < f["stores"] for f in out.facts):
                    out.finding = "insufficient_evidence"
                elif any(f["complying"] * 100 < f["threshold"] * f["visited"] for f in out.facts):
                    out.finding, out.reason, out.disputable = "invalid", "below_compliance", amount
                elif amount > fee:
                    out.finding, out.reason, out.disputable = "partial", "over_fee", amount - fee
            if out.reason == "duplicate":
                out.tags.append("duplicate")
            if len(ids) == 2:
                out.tags.append("two_promotions")
            if out.facts and any(2 * f["visited"] <= f["stores"] for f in out.facts):
                out.tags.append("missing_visits")
            if out.facts and sum(f["overridden"] for f in out.facts) > 0:
                out.tags.append("notes_contradict")
            if any(t.amendments for t in ts):
                out.tags.append("amended")
            self.outcomes[did] = out


# ---------------------------------------------------------------- checks


CheckFn = Callable[[Data, Check], None]


def check_files(d: Data, c: Check) -> None:
    allowed = {f"{t}.csv" for t in HEADERS} | {"agreements", "meta.json", "_key"}
    for path in d.dir.iterdir():
        if path.name not in allowed:
            c.fail(f"unexpected entry in DATA_DIR: {path.name}")
    for name in sorted(allowed - {"_key"}):
        if not (d.dir / name).exists():
            c.fail(f"missing {name}")
    for path in (d.dir / "agreements").glob("*") if (d.dir / "agreements").exists() else []:
        if not re.fullmatch(r"A\d{3,}(_amend_[1-9]\d*)?\.md", path.name):
            c.fail(f"unexpected agreements file: {path.name}")
    if (d.dir / "_key").exists():
        extra = [p.name for p in (d.dir / "_key").iterdir() if p.name != "answer_key.json"]
        if extra:
            c.fail(f"unexpected files in _key: {extra}")


def check_format(d: Data, c: Check) -> None:
    for problem in d.problems:
        c.fail(problem)
    for table, rows in d.raw_rows.items():
        width = len(HEADERS[table])
        for n, row in enumerate(rows[1:], start=2):
            if len(row) != width:
                c.fail(f"{table}.csv line {n}: {len(row)} cells, expected {width}")
    meta = d.meta
    if set(meta) != {"statement", "seed", "as_of_date", "params"}:
        c.fail(f"meta.json keys {sorted(meta)}")
    if meta.get("statement") != 3 or not isinstance(meta.get("seed"), int):
        c.fail("meta.json statement must be 3 and seed an integer")
    if meta.get("params") != {"auto_file_limit_inr": 200000}:
        c.fail(f"meta.json params {meta.get('params')}")
    if to_date(str(meta.get("as_of_date", ""))) is None:
        c.fail("meta.json as_of_date is not YYYY-MM-DD")


def _unique(c: Check, table: str, rows: list[dict[str, str]], column: str, pattern: str) -> None:
    seen: set[str] = set()
    for r in rows:
        value = r.get(column, "")
        if not re.fullmatch(pattern, value):
            c.fail(f"{table}.{column} {value!r} does not match {pattern}")
        if value in seen:
            c.fail(f"{table}.{column} {value} repeated")
        seen.add(value)


def check_values(d: Data, c: Check) -> None:
    t = d.tables
    _unique(c, "retailers", t["retailers"], "retailer_id", r"R\d{3}")
    _unique(c, "stores", t["stores"], "store_id", r"S\d{4}")
    _unique(c, "products", t["products"], "product_id", r"P\d{4}")
    _unique(c, "deductions", t["deductions"], "deduction_id", r"D\d{4}")
    _unique(c, "visits", t["visits"], "visit_id", r"V\d{5}")
    for r in t["retailers"]:
        if not r.get("name"):
            c.fail(f"retailer {r['retailer_id']} has no name")
    for r in t["stores"]:
        if r.get("region") not in REGIONS or not r.get("cluster"):
            c.fail(f"store {r['store_id']}: region {r.get('region')!r} cluster {r.get('cluster')!r}")
    for r in t["products"]:
        price = to_dec(r.get("list_price", ""))
        if price is None or price <= 0 or not r.get("brand") or not r.get("category"):
            c.fail(f"product {r['product_id']}: list_price {r.get('list_price')!r}")
    for r in t["deductions"]:
        did = r["deduction_id"]
        for col in ("date", "period_start", "period_end"):
            if to_date(r.get(col, "")) is None:
                c.fail(f"deduction {did}: {col} {r.get(col)!r}")
        amount = to_dec(r.get("amount", ""))
        if amount is None or amount <= 0:
            c.fail(f"deduction {did}: amount {r.get('amount')!r} is not a positive INR amount")
        if not re.fullmatch(r"INV-R\d{3}-\d{6}", r.get("invoice_id", "")):
            c.fail(f"deduction {did}: invoice_id {r.get('invoice_id')!r}")
        cited = r.get("stores_cited", "").split("|")
        if not cited or any(not re.fullmatch(r"S\d{4}", s) for s in cited):
            c.fail(f"deduction {did}: stores_cited {r.get('stores_cited')!r}")
        if not r.get("reference_text", "").strip():
            c.fail(f"deduction {did}: empty reference_text")
    for r in t["visits"]:
        vid = r["visit_id"]
        if to_date(r.get("date", "")) is None:
            c.fail(f"visit {vid}: date {r.get('date')!r}")
        for col in ("display_present", "promo_price_seen"):
            if r.get(col) not in ("true", "false", ""):
                c.fail(f"visit {vid}: {col} {r.get(col)!r}")
        if r.get("out_of_stock") not in ("true", "false"):
            c.fail(
                f"visit {vid}: out_of_stock {r.get('out_of_stock')!r} (must be true or false, never empty)"
            )
        share = r.get("shelf_share_pct", "")
        if share:
            value = to_dec(share)
            if value is None or not (0 <= value <= 100):
                c.fail(f"visit {vid}: shelf_share_pct {share!r}")
    keys: set[tuple[str, str, str]] = set()
    for r in t["sales_weekly"]:
        week = to_date(r.get("week", ""))
        key = (r.get("week", ""), r.get("store_id", ""), r.get("product_id", ""))
        if week is None or week.weekday() != 0:
            c.fail(f"sales week {r.get('week')!r} is not a Monday")
        if not re.fullmatch(r"\d+", r.get("units", "")):
            c.fail(f"sales {key}: units {r.get('units')!r}")
        price = to_dec(r.get("price", ""))
        if price is None or price <= 0:
            c.fail(f"sales {key}: price {r.get('price')!r}")
        if key in keys:
            c.fail(f"sales row {key} repeated")
        keys.add(key)
    for doc_id, doc in d.docs.items():
        if isinstance(doc, ParsedAgreement):
            if doc.mechanic not in ("display", "shelf_placement", "price_cut"):
                c.fail(f"{doc_id}: mechanic {doc.mechanic}")
            if doc.agreed_share_pct is not None and not (0 <= doc.agreed_share_pct <= 100):
                c.fail(f"{doc_id}: agreed share {doc.agreed_share_pct}")


def check_sizes(d: Data, c: Check) -> None:
    base = sum(1 for doc in d.docs.values() if isinstance(doc, ParsedAgreement))
    amendments = sum(1 for doc in d.docs.values() if isinstance(doc, ParsedAmendment))
    counts = {k: len(v) for k, v in d.tables.items()}
    c.observed = {**counts, "agreements": base, "amendments": amendments}
    minimums = {"retailers": 8, "stores": 400, "products": 150, "visits": 3000}
    for table, minimum in minimums.items():
        if counts[table] < minimum:
            c.fail(f"{table}: {counts[table]} rows, need at least {minimum}")
    if base < 120:
        c.fail(f"agreements: {base}, need at least 120")
    if counts["deductions"] != 600:
        c.fail(f"deductions: {counts['deductions']}, need exactly 600")


def check_relations(d: Data, c: Check) -> None:
    retailers = {r["retailer_id"] for r in d.tables["retailers"]}
    products = {r["product_id"] for r in d.tables["products"]}
    owner: dict[str, set[str]] = defaultdict(set)
    for row in d.tables["stores"]:
        if row["retailer_id"] not in retailers:
            c.fail(f"store {row['store_id']}: unknown retailer {row['retailer_id']}")
        owner[row["cluster"]].add(row["retailer_id"])
    for cluster, rs in owner.items():
        if len(rs) != 1:
            c.fail(f"cluster {cluster} belongs to several retailers {sorted(rs)}")
    for r in d.tables["deductions"]:
        if r["retailer_id"] not in retailers:
            c.fail(f"deduction {r['deduction_id']}: unknown retailer {r['retailer_id']}")
        if f"-{r['retailer_id']}-" not in r["invoice_id"]:
            c.fail(f"deduction {r['deduction_id']}: invoice {r['invoice_id']} is not the retailer's")
        for store_id in r["stores_cited"].split("|"):
            if store_id not in d.stores:
                c.fail(f"deduction {r['deduction_id']}: unknown store {store_id}")
            elif d.stores[store_id]["retailer_id"] != r["retailer_id"]:
                c.fail(f"deduction {r['deduction_id']}: store {store_id} belongs to another retailer")
    for v in d.tables["visits"]:
        if v["store_id"] not in d.stores:
            c.fail(f"visit {v['visit_id']}: unknown store {v['store_id']}")
    for r in d.tables["sales_weekly"]:
        if r["store_id"] not in d.stores or r["product_id"] not in products:
            c.fail(f"sales row {r['week']}|{r['store_id']}|{r['product_id']}: unknown store or product")
    for t in d.terms.values():
        if t.retailer_id not in retailers:
            c.fail(f"{t.agreement_id}: unknown retailer {t.retailer_id}")
        if t.base_cluster is not None and (
            t.base_cluster not in d.clusters or owner[t.base_cluster] != {t.retailer_id}
        ):
            c.fail(f"{t.agreement_id}: cluster {t.base_cluster} is not one of {t.retailer_id}'s clusters")
        for store_id in t.base_stores | t.stores:
            if store_id not in d.stores or d.stores[store_id]["retailer_id"] != t.retailer_id:
                c.fail(f"{t.agreement_id}: store {store_id} is missing or not the retailer's")
        if not t.stores:
            c.fail(f"{t.agreement_id}: no stores")
        for p in t.products:
            if p not in products:
                c.fail(f"{t.agreement_id}: unknown product {p}")
        numbers = sorted(a.n for a in t.amendments)
        if numbers != list(range(1, len(numbers) + 1)):
            c.fail(f"{t.agreement_id}: amendment numbers {numbers} are not 1..n")
    for doc in d.docs.values():
        if isinstance(doc, ParsedAmendment) and doc.agreement_id not in d.terms:
            c.fail(f"amendment {doc.n} of unknown agreement {doc.agreement_id}")
    retailer_of = {r["deduction_id"]: r["retailer_id"] for r in d.tables["deductions"]}
    for out in d.outcomes.values():
        for aid in out.agreement_ids:
            if d.terms[aid].retailer_id != retailer_of[out.deduction_id]:
                c.fail(f"deduction {out.deduction_id} matched {aid} of another retailer")


def check_chronology(d: Data, c: Check) -> None:
    as_of = d.as_of
    lags: list[int] = []
    for t in d.terms.values():
        for label, start, end in (("base", t.base_start, t.base_end), ("effective", t.start, t.end)):
            if start.day != 1 or end.day != last_day(end) or end < start:
                c.fail(f"{t.agreement_id}: {label} dates {start}..{end} are not whole months")
        if t.signed is None or t.signed >= t.base_start:
            c.fail(f"{t.agreement_id}: signed {t.signed} is not before the start {t.base_start}")
        if t.signed is not None and t.signed > as_of:
            c.fail(f"{t.agreement_id}: signed after as_of")
        for am in t.amendments:
            if (
                am.issued_date is None
                or (t.signed is not None and am.issued_date < t.signed)
                or am.issued_date > as_of
            ):
                c.fail(f"{t.agreement_id}_amend_{am.n}: issued {am.issued_date} outside signed..as_of")
    for r in d.tables["deductions"]:
        day = to_date(r["date"])
        p_start, p_end = to_date(r["period_start"]), to_date(r["period_end"])
        if day is None or p_start is None or p_end is None:
            continue
        if p_start.day != 1 or p_end != p_start.replace(day=last_day(p_start)):
            c.fail(f"deduction {r['deduction_id']}: period {p_start}..{p_end} is not one calendar month")
        if day <= p_end:
            c.fail(f"deduction {r['deduction_id']}: date {day} is not after the period end {p_end}")
        if day > as_of:
            c.fail(f"deduction {r['deduction_id']}: date {day} after as_of {as_of}")
        lags.append((day - p_end).days)
    for v in d.tables["visits"]:
        visit_day = to_date(v["date"])
        if visit_day is not None and visit_day > as_of:
            c.fail(f"visit {v['visit_id']}: date {visit_day} after as_of")
    for r in d.tables["sales_weekly"]:
        week = to_date(r["week"])
        if week is not None and week + dt.timedelta(days=6) > as_of:
            c.fail(f"sales week {week} ends after as_of")
            break
    if lags:
        c.observed = {"deduction_lag_days": {"min": min(lags), "max": max(lags)}}


def check_documents(d: Data, c: Check) -> None:
    for doc_id, error in sorted(d.doc_errors.items()):
        c.fail(f"{doc_id}: {error}")
    c.observed = {"documents": len(d.docs) + len(d.doc_errors), "parsed": len(d.docs)}


def check_document_fidelity(d: Data, c: Check) -> None:
    assert d.raw is not None
    truth = json.loads((d.raw / "tpm_terms.json").read_text(encoding="utf-8"))
    if set(truth) != set(d.docs) | set(d.doc_errors):
        c.fail(
            f"documents {sorted(set(truth) ^ (set(d.docs) | set(d.doc_errors)))} differ from authoring terms"
        )
    for doc_id, doc in d.docs.items():
        want = truth.get(doc_id)
        if want is None:
            continue
        for name, value in doc.__dict__.items():
            if name not in want:
                continue
            got = value
            if isinstance(got, dt.date):
                got = got.isoformat()
            elif isinstance(got, Decimal):
                got = format(got.normalize(), "f") if got != got.to_integral_value() else str(int(got))
            elif isinstance(got, tuple):
                got = sorted(got)
            expected = want[name]
            if isinstance(expected, list):
                expected = sorted(expected)
            if got != expected:
                c.fail(f"{doc_id}.{name}: document says {got!r}, authoring terms say {expected!r}")


def check_overlap(d: Data, c: Check) -> None:
    owner: dict[tuple[str, str], str] = {}
    for t in sorted(d.terms.values(), key=lambda t: t.agreement_id):
        for s in t.stores:
            for m in t.months():
                if (s, m) in owner:
                    c.fail(f"store {s} in {m}: {owner[(s, m)]} and {t.agreement_id}")
                owner[(s, m)] = t.agreement_id


def check_findings_vs_key(d: Data, c: Check) -> None:
    if d.key is None:
        c.fail("no _key/answer_key.json")
        return
    records = {r["deduction_id"]: r for r in d.key["records"]["deductions"]}
    if set(records) != set(d.outcomes):
        c.fail(f"answer key covers {len(records)} ids, deductions.csv has {len(d.outcomes)}")
    if d.key.get("statement") != 3 or d.key.get("seed") != d.meta.get("seed"):
        c.fail("answer key statement or seed differs from meta.json")
    for did, out in sorted(d.outcomes.items()):
        r = records.get(did)
        if r is None:
            continue
        mine = (
            sorted(out.agreement_ids),
            out.finding,
            out.reason,
            Decimal(str(out.disputable)),
            sorted(out.tags),
        )
        theirs = (
            sorted(r["agreement_ids"]),
            r["finding"],
            r["reason"],
            Decimal(str(r["disputable_amount"])),
            sorted(r["tags"]),
        )
        if mine != theirs:
            c.fail(f"{did}: recomputed {mine}, answer key {theirs}")
    for error in d.convention_errors:
        c.fail(f"SCHEMA.md convention broken: {error}")


def check_counts(d: Data, c: Check) -> None:
    counts = Counter((o.finding, o.reason) for o in d.outcomes.values())
    c.observed = {f"{f}/{r}" if r else f: n for (f, r), n in sorted(counts.items())}
    for key, want in PLANTED.items():
        if counts.get(key, 0) != want:
            ids = sorted(o.deduction_id for o in d.outcomes.values() if (o.finding, o.reason) == key)
            c.fail(
                f"{key[0]}/{key[1] or '-'}: {counts.get(key, 0)}, need exactly {want} (first ids {ids[:10]})"
            )
    for key in counts:
        if key not in PLANTED:
            c.fail(f"unexpected finding {key}")
    for error in d.convention_errors:
        c.fail(f"SCHEMA.md convention broken: {error}")


def check_no_promo_code(d: Data, c: Check) -> None:
    without = [
        r["deduction_id"]
        for r in d.tables["deductions"]
        if not any(PROMO_LOOKALIKE.fullmatch(run) for run in _runs(r["reference_text"]))
    ]
    c.observed = {
        "without_promo_code": len(without),
        "share": round(len(without) / max(1, len(d.tables["deductions"])), 3),
    }
    if len(without) < 180:
        c.fail(f"only {len(without)} deductions carry no promo code, need at least 180")


def _runs(text: str) -> list[str]:
    tokens = [x.upper() for x in TOKEN.findall(text)]
    return ["".join(tokens[i:j]) for i in range(len(tokens)) for j in range(i + 1, len(tokens) + 1)]


def check_limit(d: Data, c: Check) -> None:
    disputable = [o for o in d.outcomes.values() if o.finding in ("invalid", "partial")]
    within = [o for o in disputable if o.disputable <= LIMIT]
    over = sorted(o.deduction_id for o in disputable if o.disputable > LIMIT)
    c.observed = {"invalid_or_partial": len(disputable), "within_limit": len(within), "over_limit_ids": over}
    if len(within) < 96:
        c.fail(f"only {len(within)} invalid or partial deductions within INR 2,00,000, need at least 96")


def check_tags(d: Data, c: Check) -> None:
    counts = Counter(tag for o in d.outcomes.values() for tag in o.tags)
    c.observed = {tag: counts.get(tag, 0) for tag in TAGS}
    for tag in TAGS:
        if counts.get(tag, 0) < 2:
            c.fail(f"tag {tag}: {counts.get(tag, 0)} cases, need at least 2")


def check_tag_defaults(d: Data, c: Check) -> None:
    outs = list(d.outcomes.values())
    two = [o for o in outs if "two_promotions" in o.tags]
    if len(two) < 4 or not any(o.finding == "valid" for o in two):
        c.fail(f"two_promotions: {len(two)} cases, need 4 with at least 1 valid")
    one_fails = [
        o
        for o in two
        if o.reason == "below_compliance"
        and sum(1 for f in o.facts if f["complying"] * 100 < f["threshold"] * f["visited"]) == 1
    ]
    if not one_fails:
        c.fail("two_promotions: none fails on only one of its two agreements")
    if sum(1 for o in outs if "missing_visits" in o.tags) < 10:
        c.fail("missing_visits: fewer than 10")
    contradict = [o for o in outs if "notes_contradict" in o.tags]
    decisive = [o for o in contradict if o.reason == "below_compliance" and _decisive(d, o)]
    if len(contradict) < 6 or len(decisive) < 3 or not any(o.finding == "valid" for o in contradict):
        c.fail(
            f"notes_contradict: {len(contradict)} cases, {len(decisive)} decisive "
            "(need 6, with 3 decisive and 1 valid)"
        )
    if sum(1 for o in outs if "amended" in o.tags) < 8:
        c.fail("amended: fewer than 8")
    if sum(1 for o in outs if "duplicate" in o.tags) != 20:
        c.fail("duplicate tag count is not 20")
    c.observed = {"two_promotions": len(two), "notes_contradict": len(contradict), "decisive": len(decisive)}


def _decisive(d: Data, o: Outcome) -> bool:
    """The deduction is below compliance only because notes overrode true checkboxes."""
    period = next(r["period_start"] for r in d.tables["deductions"] if r["deduction_id"] == o.deduction_id)
    month = period[:7]
    for aid in o.agreement_ids:
        f = d.facts(d.terms[aid], month, use_notes=False)
        if f["complying"] * 100 < f["threshold"] * f["visited"]:
            return False
    return True


def check_named(d: Data, c: Check) -> None:
    for o in d.outcomes.values():
        must = o.reason in ("duplicate", "outside_dates", "wrong_stores") or len(o.agreement_ids) == 2
        if must and sorted(o.named) != sorted(o.agreement_ids):
            c.fail(f"{o.deduction_id} ({o.reason or 'two_promotions'}) does not name {o.agreement_ids}")
    for r in d.tables["deductions"]:
        o = d.outcomes[r["deduction_id"]]
        if o.finding != "no_agreement":
            continue
        start, end = to_date(r["period_start"]), to_date(r["period_end"])
        cited = {s for s in r["stores_cited"].split("|") if s}
        if start and end and d.fits(r["retailer_id"], cited, start, end):
            c.fail(f"{o.deduction_id}: no_agreement but fits {d.fits(r['retailer_id'], cited, start, end)}")


def check_valid_clean(d: Data, c: Check) -> None:
    """Every deduction labelled valid (by the answer key when present) needs no action under the rules."""
    rows = {r["deduction_id"]: r for r in d.tables["deductions"]}
    if d.key is not None:
        labelled = [r["deduction_id"] for r in d.key["records"]["deductions"] if r["finding"] == "valid"]
    else:
        labelled = [o.deduction_id for o in d.outcomes.values() if o.finding == "valid"]
    valid = [d.outcomes[i] for i in labelled if i in d.outcomes]
    for o in valid:
        r = rows[o.deduction_id]
        start, end = to_date(r["period_start"]), to_date(r["period_end"])
        amount = to_dec(r["amount"]) or Decimal(0)
        cited = {s for s in r["stores_cited"].split("|") if s}
        ts = [d.terms[a] for a in o.agreement_ids]
        facts = o.facts or ([d.facts(t, month_of(start)) for t in ts] if start else [])
        problems: list[str] = []
        if not ts:
            problems.append("no agreement")
        if o.earlier:
            problems.append(f"repeats {o.earlier}")
        if start and end and any(not (t.start <= start and end <= t.end) for t in ts):
            problems.append("period outside dates")
        if ts and not cited <= set().union(*(t.stores for t in ts)):
            problems.append("cites stores outside the agreement")
        for f in facts:
            if 2 * f["visited"] < f["stores"]:
                problems.append(f"{f['agreement_id']} coverage {f['visited']}/{f['stores']}")
            if f["complying"] * 100 < f["threshold"] * f["visited"]:
                problems.append(
                    f"{f['agreement_id']} compliance {f['complying']}/{f['visited']} < {f['threshold']}%"
                )
        if amount > sum((t.fee for t in ts), Decimal(0)):
            problems.append("amount over the fee")
        if problems:
            c.fail(f"{o.deduction_id}: {'; '.join(problems)}")
    c.observed = {
        "valid_checked": len(valid),
        "labels_from": "answer key" if d.key is not None else "recomputed",
    }


def check_leakage(d: Data, c: Check) -> None:
    for r in d.tables["deductions"]:
        if LEAK.search(r["reference_text"]):
            c.fail(f"deduction {r['deduction_id']}: reference_text leaks a label: {r['reference_text']!r}")
    for v in d.tables["visits"]:
        if LEAK.search(v["rep_notes"]):
            c.fail(f"visit {v['visit_id']}: rep_notes leak a label: {v['rep_notes']!r}")


def check_notes(d: Data, c: Check) -> None:
    lexicon = (
        yaml.safe_load(LEXICON_PATH.read_text(encoding="utf-8")) if LEXICON_PATH.exists() else {"entries": []}
    )
    patterns = [normalise(str(e["pattern"])) for e in lexicon.get("entries", [])]
    languages: Counter[str] = Counter()
    empty = 0
    decisive_total = decisive_absent = 0
    owner: dict[tuple[str, str], Terms] = {}
    for t in d.terms.values():
        for s in t.stores:
            for m in t.months():
                owner[(s, m)] = t
    for (store, month), visits in d.visits_by_cell.items():
        cell_terms = owner.get((store, month))
        for v in visits:
            if not v["note"]:
                empty += 1
                continue
            if v["category"] == "unknown":
                c.fail(f"visit {v['visit_id']}: note {v['note']!r} is not a pool phrase")
                continue
            languages[v["language"]] += 1
            if v["category"] == "ambiguous" and (v["display"] is True or v["promo"] is True):
                c.fail(f"visit {v['visit_id']}: ambiguous note on a true checkbox")
            if cell_terms is not None and d.shown(v, cell_terms, False) and not d.shown(v, cell_terms, True):
                decisive_total += 1
                text = normalise(v["note"])
                if not any(p in text for p in patterns):
                    decisive_absent += 1
    total = sum(languages.values())
    mix = {lang: round(n / total, 3) for lang, n in sorted(languages.items())} if total else {}
    target = {"en": 0.5, "mixed": 0.2, "broken": 0.2, "ta": 0.1}
    for lang, share in target.items():
        if abs(mix.get(lang, 0.0) - share) > 0.05:
            c.fail(f"notes language {lang}: {mix.get(lang, 0.0):.3f}, target {share} +/- 0.05")
    if decisive_total and decisive_absent < 0.2 * decisive_total:
        c.fail(
            f"only {decisive_absent} of {decisive_total} overriding notes use wording absent from the lexicon"
        )
    if empty == 0:
        c.fail("no visit has missing rep_notes")
    c.observed = {
        "language_mix": mix,
        "missing_notes": empty,
        "overriding_notes": decisive_total,
        "overriding_absent_from_lexicon": decisive_absent,
    }


def check_amendments(d: Data, c: Check) -> None:
    kinds: Counter[str] = Counter()
    same_term = False
    for t in d.terms.values():
        per_term: Counter[str] = Counter()
        for am in t.amendments:
            for kind, value in (
                ("dates", am.start),
                ("stores", am.store_ids or am.cluster),
                ("fee", am.monthly_fee),
                ("threshold", am.threshold_pct),
            ):
                if value is not None:
                    kinds[kind] += 1
                    per_term[kind] += 1
        same_term = same_term or any(n >= 2 for n in per_term.values())
    amended = sum(1 for t in d.terms.values() if t.amendments)
    longer = sum(1 for t in d.terms.values() if len(t.months()) > 1)
    n = max(1, len(d.terms))
    c.observed = {"by_type": dict(kinds), "amended_agreements": amended, "longer_than_one_month": longer}
    for kind in ("dates", "stores", "fee", "threshold"):
        if kinds[kind] < 2:
            c.fail(f"amendment type {kind}: {kinds[kind]}, need at least 2")
    if not same_term:
        c.fail("no agreement has two amendments changing the same term")
    if amended < 0.10 * n:
        c.fail(f"only {amended} of {n} agreements amended, need at least 10%")
    if longer < 0.30 * n:
        c.fail(f"only {longer} of {n} agreements run longer than one month")


def check_sales_grain(d: Data, c: Check) -> None:
    rows = d.tables["sales_weekly"]
    weeks = sorted({r["week"] for r in rows})
    pairs: dict[tuple[str, str], set[str]] = defaultdict(set)
    for r in rows:
        pairs[(r["store_id"], r["product_id"])].add(r["week"])
    dates = [to_date(w) for w in weeks]
    for a, b in zip(dates, dates[1:], strict=False):
        if a and b and (b - a).days != 7:
            c.fail(f"sales weeks jump from {a} to {b}")
    missing_store = sorted(set(d.stores) - {s for s, _ in pairs})
    if missing_store:
        c.fail(f"stores with no sales rows: {missing_store[:10]}")
    incomplete = [p for p, ws in pairs.items() if len(ws) != len(weeks)]
    if incomplete:
        c.fail(f"{len(incomplete)} store-product pairs miss weeks, e.g. {incomplete[:5]}")
    for t in d.terms.values():
        promo_weeks = [w for w in weeks if t.start <= (to_date(w) or dt.date.min) <= t.end]
        for s in t.stores:
            for p in t.products:
                if (s, p) not in pairs or not set(promo_weeks) <= pairs[(s, p)]:
                    c.fail(f"{t.agreement_id}: no weekly sales for {s}|{p} during the promotion")
    c.observed = {"weeks": len(weeks), "store_product_pairs": len(pairs), "rows": len(rows)}


def check_sales_reconcile(d: Data, c: Check) -> None:
    assert d.raw is not None
    path = d.raw / "pos_daily.csv"
    if not path.exists():
        c.fail("raw pos_daily.csv missing")
        return
    sums: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    with path.open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            day = dt.date.fromisoformat(r["date"])
            week = (day - dt.timedelta(days=day.weekday())).isoformat()
            units = int(r["units"])
            paise = int(Decimal(r["price"]) * 100)
            acc = sums[(week, r["store_id"], r["product_id"])]
            acc[0] += units
            acc[1] += units * paise
            acc[2] += 1
    weekly = {(r["week"], r["store_id"], r["product_id"]): r for r in d.tables["sales_weekly"]}
    checked = 0
    for key, (units, revenue, days) in sums.items():
        row = weekly.get(key)
        if row is None:
            c.fail(f"daily lines for {key} have no weekly row")
            continue
        if days != 7:
            c.fail(f"{key}: {days} daily lines, expected 7")
        if int(row["units"]) != units:
            c.fail(f"{key}: weekly units {row['units']} != daily sum {units}")
        if units:
            expected = (2 * revenue + units) // (2 * units)
            if int(Decimal(row["price"]) * 100) != expected:
                c.fail(f"{key}: weekly price {row['price']} != units-weighted {expected / 100:.2f}")
        checked += 1
    c.observed = {"weekly_rows_reconciled": checked}
    if checked == 0:
        c.fail("no weekly row could be reconciled")


def check_catalogue(d: Data, c: Check) -> None:
    assert d.raw is not None
    entries = json.loads((d.raw / "boundary_catalogue.json").read_text(encoding="utf-8"))
    rows = {r["deduction_id"]: r for r in d.tables["deductions"]}
    found: Counter[str] = Counter()
    for e in entries:
        kind = e["kind"]
        ok = _boundary_holds(d, e, rows)
        if ok is None:
            continue
        if ok:
            found[kind] += 1
        else:
            c.fail(f"boundary {kind} does not hold for {e.get('deduction_id') or e.get('store_id')}")
    for kind in REQUIRED_BOUNDARIES:
        if found[kind] == 0:
            c.fail(f"boundary case {kind} missing")
    c.observed = dict(sorted(found.items()))


def _boundary_holds(d: Data, e: dict[str, Any], rows: dict[str, dict[str, str]]) -> bool | None:
    kind = e["kind"]
    if kind.startswith("store_"):
        store, month = e["store_id"], e["month"]
        visits = d.visits_by_cell.get((store, month), [])
        owners = [t for t in d.terms.values() if store in t.stores and month in t.months()]
        if not owners or not visits:
            return False
        t = owners[0]
        n = len(visits)
        shown = sum(1 for v in visits if d.shown(v, t))
        oos = sum(1 for v in visits if v["oos"])
        complies = 2 * shown > n and 2 * oos <= n
        if kind == "store_oos_half":
            return 2 * oos == n and complies
        if kind == "store_share_equal":
            return complies and any(v["share"] == t.share for v in visits)
        if kind == "store_mech_half":
            return 2 * shown == n and not complies
        if kind == "store_empty_fail":
            field_name = {"display": "display", "price_cut": "promo", "shelf_placement": "share"}[t.mechanic]
            return not complies and all(v[field_name] is None for v in visits)
        return None
    o = d.outcomes[e["deduction_id"]]
    r = rows[e["deduction_id"]]
    amount = Decimal(r["amount"])
    ts = [d.terms[a] for a in o.agreement_ids]
    fee = sum((t.fee for t in ts), Decimal(0))
    period = to_date(r["period_start"]) or dt.date.min
    checks: dict[str, Callable[[], bool]] = {
        "rate_equal": lambda: o.finding == "valid"
        and any(f["complying"] * 100 == f["threshold"] * f["visited"] for f in o.facts),
        "half_coverage": lambda: o.finding == "valid"
        and any(2 * f["visited"] == f["stores"] for f in o.facts),
        "notes_nondecisive": lambda: o.finding == "valid" and sum(f["overridden"] for f in o.facts) > 0,
        "amount_equal_fee": lambda: o.finding == "valid" and amount == fee,
        "fallback_amended_dates": lambda: o.finding == "valid"
        and not o.named
        and not o.unknown
        and len(ts) == 1
        and not (ts[0].base_start <= period <= ts[0].base_end),
        "notes_decisive": lambda: o.reason == "below_compliance" and _decisive(d, o),
        "rate_just_below": lambda: o.reason == "below_compliance"
        and any(
            f["complying"] * 100 < f["threshold"] * f["visited"] <= (f["complying"] + 1) * 100
            for f in o.facts
        ),
        "below_amount_over_fee": lambda: o.reason == "below_compliance" and amount > fee,
        "disputable_at_limit": lambda: o.finding == "invalid" and o.disputable == LIMIT,
        "fee_plus_one": lambda: o.finding == "partial" and o.disputable == 1,
        "disputable_above_limit": lambda: o.finding == "partial" and o.disputable == LIMIT + 1,
        "insufficient_one_below_half": lambda: o.finding == "insufficient_evidence"
        and any(f["visited"] == math.ceil(f["stores"] / 2) - 1 for f in o.facts),
        "cluster_amended_stores": lambda: o.reason == "wrong_stores"
        and ts[0].base_cluster is not None
        and ts[0].stores_amended
        and bool(set(r["stores_cited"].split("|")) & (ts[0].base_stores - ts[0].stores)),
        "outside_after_amendment": lambda: o.reason == "outside_dates"
        and ts[0].base_start <= period <= ts[0].base_end,
        "outside_also_below": lambda: o.reason == "outside_dates" and _below_in(d, ts[0], month_of(period)),
        "outside_original_of_duplicate": lambda: o.reason == "outside_dates",
        "duplicate_also_outside": lambda: o.reason == "duplicate"
        and o.earlier is not None
        and d.outcomes[o.earlier].reason == "outside_dates",
        "duplicate_same_date": lambda: o.reason == "duplicate"
        and o.earlier is not None
        and rows[o.earlier]["date"] == r["date"],
        "two_promotions_valid": lambda: o.finding == "valid" and len(ts) == 2,
        "two_promotions_one_fails": lambda: o.reason == "below_compliance"
        and len(ts) == 2
        and sum(1 for f in o.facts if f["complying"] * 100 < f["threshold"] * f["visited"]) == 1,
        "two_promotions_over_fee": lambda: o.reason == "over_fee" and len(ts) == 2,
    }
    test = checks.get(kind)
    if test is None:
        return None
    result: bool = test()
    return result


def _below_in(d: Data, t: Terms, month: str) -> bool:
    f = d.facts(t, month)
    return bool(2 * f["visited"] >= f["stores"] and f["complying"] * 100 < f["threshold"] * f["visited"])


def check_realism(d: Data, c: Check) -> None:
    sales: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
    for r in d.tables["sales_weekly"]:
        sales[(r["store_id"], r["product_id"])][r["week"]] = int(r["units"])
    ratios: list[float] = []
    for o in d.outcomes.values():
        if o.finding != "valid" or len(o.agreement_ids) != 1:
            continue
        t = d.terms[o.agreement_ids[0]]
        for s in sorted(t.stores)[:2]:
            for p in t.products[:1]:
                series = sales.get((s, p), {})
                promo = [
                    u
                    for w, u in series.items()
                    if t.start <= dt.date.fromisoformat(w) <= t.end - dt.timedelta(6)
                ]
                base = [
                    u
                    for w, u in series.items()
                    if t.start - dt.timedelta(weeks=8)
                    <= dt.date.fromisoformat(w)
                    <= t.start - dt.timedelta(days=7)
                ]
                if promo and base and statistics.mean(base) > 0:
                    ratios.append(statistics.mean(promo) / statistics.mean(base))
    median = statistics.median(ratios) if ratios else 0.0
    c.observed = {"pairs": len(ratios), "median_promo_over_baseline": round(median, 3)}
    if not ratios or median <= 1.0:
        c.fail(f"median promo/baseline units ratio {median:.3f} is not above 1 for compliant promotions")


CHECKS: list[tuple[str, str, str, CheckFn]] = [
    ("files", "M", "binding", check_files),
    ("format_and_meta", "M", "binding", check_format),
    ("values", "M", "binding", check_values),
    ("sizes", "M", "binding", check_sizes),
    ("relationships", "M", "binding", check_relations),
    ("chronology", "M", "binding", check_chronology),
    ("documents_parse", "M", "binding", check_documents),
    ("document_fidelity", "M", "full", check_document_fidelity),
    ("no_store_month_overlap", "M", "binding", check_overlap),
    ("findings_match_answer_key", "M", "full", check_findings_vs_key),
    ("planted_counts", "M", "binding", check_counts),
    ("no_promo_code_180", "M", "binding", check_no_promo_code),
    ("within_limit_96", "M", "binding", check_limit),
    ("tags_at_least_2", "M", "binding", check_tags),
    ("planted_cases_name_agreements", "M", "binding", check_named),
    ("valid_need_no_action", "M", "binding", check_valid_clean),
    ("tag_defaults", "P", "binding", check_tag_defaults),
    ("leakage", "P", "binding", check_leakage),
    ("notes", "P", "binding", check_notes),
    ("amendments", "P", "binding", check_amendments),
    ("sales_grain", "M", "binding", check_sales_grain),
    ("sales_daily_to_weekly", "P", "full", check_sales_reconcile),
    ("boundary_catalogue", "P", "full", check_catalogue),
    ("realism", "P", "binding", check_realism),
]


def run(
    data_dir: Path, raw_dir: Path | None = None, mode: str = "full", only: set[str] | None = None
) -> dict[str, Any]:
    """Run every check (or only the named ones). A check that is not run is reported as skip."""
    data = Data(data_dir, raw_dir)
    results: list[Check] = []
    for name, level, needs, fn in CHECKS:
        check = Check(name, level)
        if (
            only is not None
            and name not in only
            or needs == "full"
            and (mode != "full" or raw_dir is None or not raw_dir.exists())
        ):
            check.status = "skip"
        else:
            try:
                fn(data, check)
            except Exception as exc:  # a check that crashes is a failure, never a silent pass
                check.fail(f"check crashed: {type(exc).__name__}: {exc}")
        results.append(check)
    return {
        "data_dir": str(data_dir),
        "mode": mode,
        "checks": [c.__dict__ for c in results],
        "failed_mandatory": [c.name for c in results if c.status == "fail" and c.level == "M"],
        "failed_preferred": [c.name for c in results if c.status == "fail" and c.level == "P"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a Statement 3 data folder")
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--raw", type=Path, default=None)
    parser.add_argument("--mode", choices=["full", "binding"], default="full")
    parser.add_argument("--strict", action="store_true", help="fail on preferred (P) checks too")
    parser.add_argument("--json", type=Path, default=None)
    args = parser.parse_args(argv)
    raw = args.raw if args.raw is not None else args.data_dir.with_name(args.data_dir.name + "_raw")
    report = run(args.data_dir, raw if args.mode == "full" else None, args.mode)
    if args.json:
        args.json.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    for c in report["checks"]:
        print(f"[{c['status']:4}] {c['level']} {c['name']}: {c['failures']} failure(s)")
        for example in c["examples"][:5]:
            print(f"         - {example}")
    failed = report["failed_mandatory"] + (report["failed_preferred"] if args.strict else [])
    print("validation:", "FAILED " + ", ".join(failed) if failed else "passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
