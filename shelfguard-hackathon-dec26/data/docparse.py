"""Independent parser for our agreement and amendment documents (spec 01 task 1.3, design D1-2).

Used by the oracle's file layer and by the validator. It shares no code with `data/render.py`, so a
renderer bug cannot hide itself: the round-trip test renders random terms and requires equal terms back.

How terms are found (the conventions are listed in `data/SCHEMA.md` section 4a):
- ids by pattern: agreement `A001`, retailer `R001`, stores `S0001`, products `P0001`, promo code
  `NV-R001-26-0001`; a cluster as "cluster <value>". Promo codes and clusters are blanked before the
  retailer id is read, because both contain it.
- money (`INR 1,25,000`, `Rs. 125000`, `₹1,25,000`, `₹1.25 lakh`) is the fee; it is the only money.
- percentages: a line naming shelf share, share of shelf or facings gives the agreed share; a line naming
  compliance or a threshold gives the threshold.
- dates (`1 August 2026`, `1st Aug 2026`, `2026-08-01`, `01/08/2026` day first, `August 1, 2026`, or whole
  months such as `August 2026`): a line with signed, dated, issue(d) or signature gives the signed or issued
  date; every other date belongs to the period.
- the mechanic from its own words (display, end-cap; shelf placement, shelf share, facings, planogram;
  price cut, promotional price, price reduction). Exactly one family may appear.

Anything missing, repeated with different values or contradictory raises `ParseError`. Nothing is guessed.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal, TypeVar

Mechanic = Literal["display", "shelf_placement", "price_cut"]


class ParseError(ValueError):
    """The document does not state a mandatory term clearly."""


@dataclass(frozen=True)
class ParsedAgreement:
    agreement_id: str
    retailer_id: str
    store_ids: tuple[str, ...]
    cluster: str | None
    product_ids: tuple[str, ...]
    mechanic: Mechanic
    start: dt.date
    end: dt.date
    monthly_fee: Decimal
    threshold_pct: Decimal
    agreed_share_pct: Decimal | None
    promo_code: str
    signed_date: dt.date | None


@dataclass(frozen=True)
class ParsedAmendment:
    agreement_id: str
    n: int
    issued_date: dt.date | None
    start: dt.date | None
    end: dt.date | None
    store_ids: tuple[str, ...] | None
    cluster: str | None
    monthly_fee: Decimal | None
    threshold_pct: Decimal | None


_MONTH_NUMBERS = {
    name: i
    for i, names in enumerate(
        [
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sept", "sep"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ],
        start=1,
    )
    for name in names
}
_MONTH = (
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December"
    r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)"
)
_DATE = re.compile(
    r"(?<![\w/-])(?:"
    r"(?P<iy>\d{4})-(?P<im>\d{2})-(?P<id>\d{2})"
    r"|(?P<sd>\d{2})/(?P<sm>\d{2})/(?P<sy>\d{4})"
    rf"|(?P<dd>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<dmn>{_MONTH})\s+(?P<dy>\d{{4}})"
    rf"|(?P<mmn>{_MONTH})\s+(?P<md>\d{{1,2}})(?:st|nd|rd|th)?,\s*(?P<my>\d{{4}})"
    rf"|(?P<omn>{_MONTH})\s+(?P<oy>\d{{4}})"
    r")(?![\w-])"
)
_MONEY = re.compile(r"(?:\bINR|\bRs\.?|₹)\s?(?P<num>\d[\d,]*(?:\.\d+)?)(?P<lakh>\s?lakh\b)?", re.IGNORECASE)
_PERCENT = re.compile(r"(?<![\w.])(?P<num>\d{1,3}(?:\.\d+)?)\s?(?:%|per\s?cent\b|percent\b)", re.IGNORECASE)
_PROMO = re.compile(r"\bNV-[A-Z]\d{3}-\d{2}-\d{4}\b")
_CLUSTER = re.compile(r"\bcluster\s+(?P<c>[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)", re.IGNORECASE)
_AGREEMENT = re.compile(r"\bA\d{3,}\b")
_RETAILER = re.compile(r"\bR\d{3,}\b")
_STORE = re.compile(r"\bS\d{4,}\b")
_PRODUCT = re.compile(r"\bP\d{4,}\b")
_AMENDMENT_N = re.compile(r"\bamendment\s*(?:no\.?|number|#)?\s*(?P<n>\d+)\b", re.IGNORECASE)
_SIGNED = re.compile(r"\b(?:signed|dated|issued?|signature)\b", re.IGNORECASE)
_SHARE = re.compile(r"\bshelf share\b|\bshare of shelf\b|\bfacings\b", re.IGNORECASE)
_THRESHOLD = re.compile(r"\bcomplian(?:ce|t)\b|\bcomply\b|\bthreshold\b", re.IGNORECASE)
_MECHANICS: dict[Mechanic, re.Pattern[str]] = {
    "display": re.compile(r"\bdisplay\b|\bend-?cap\b|\bend cap\b", re.IGNORECASE),
    "shelf_placement": re.compile(
        r"\bshelf (?:placement|share)\b|\bshare of shelf\b|\bfacings\b|\bplanogram\b", re.IGNORECASE
    ),
    "price_cut": re.compile(r"\bprice cut\b|\bpromotional price\b|\bprice reduction\b", re.IGNORECASE),
}
_AMEND_NAME = re.compile(r"^(?P<base>.+)_amend_(?P<n>\d+)$")


# ---------------------------------------------------------------- value readers (public for tests)


def find_money(text: str) -> list[Decimal]:
    out: list[Decimal] = []
    for m in _MONEY.finditer(text):
        try:
            value = Decimal(m.group("num").replace(",", "").rstrip("."))
        except InvalidOperation as exc:
            raise ParseError(f"unreadable amount {m.group(0)!r}") from exc
        out.append(value * 100000 if m.group("lakh") else value)
    return out


def find_percents(text: str) -> list[Decimal]:
    return [Decimal(m.group("num")) for m in _PERCENT.finditer(text)]


DateHit = tuple[Literal["day", "month"], dt.date]


def find_dates(text: str) -> list[DateHit]:
    hits: list[DateHit] = []
    for m in _DATE.finditer(text):
        g = m.groupdict()
        try:
            if g["iy"]:
                hits.append(("day", dt.date(int(g["iy"]), int(g["im"]), int(g["id"]))))
            elif g["sy"]:
                hits.append(("day", dt.date(int(g["sy"]), int(g["sm"]), int(g["sd"]))))
            elif g["dy"]:
                hits.append(("day", dt.date(int(g["dy"]), _MONTH_NUMBERS[g["dmn"].lower()], int(g["dd"]))))
            elif g["my"]:
                hits.append(("day", dt.date(int(g["my"]), _MONTH_NUMBERS[g["mmn"].lower()], int(g["md"]))))
            else:
                hits.append(("month", dt.date(int(g["oy"]), _MONTH_NUMBERS[g["omn"].lower()], 1)))
        except ValueError as exc:
            raise ParseError(f"impossible date {m.group(0)!r}") from exc
    return hits


# ---------------------------------------------------------------- document scan


@dataclass(frozen=True)
class _Scan:
    promo_codes: list[str]
    clusters: list[str]
    agreement_ids: list[str]
    retailer_ids: list[str]
    store_ids: list[str]
    product_ids: list[str]
    money: list[Decimal]
    thresholds: list[Decimal]
    shares: list[Decimal]
    period: list[DateHit]
    signed: list[DateHit]
    mechanics: list[Mechanic]


def _scan(text: str) -> _Scan:
    promo_codes = _PROMO.findall(text)
    blanked = _PROMO.sub(" ", text)
    clusters = [m.group("c") for m in _CLUSTER.finditer(blanked)]
    blanked = _CLUSTER.sub(" cluster ", blanked)
    thresholds: list[Decimal] = []
    shares: list[Decimal] = []
    period: list[DateHit] = []
    signed: list[DateHit] = []
    for line in blanked.splitlines():
        percents = find_percents(line)
        if percents:
            if _SHARE.search(line):
                shares.extend(percents)
            elif _THRESHOLD.search(line):
                thresholds.extend(percents)
            else:
                raise ParseError(f"percentage on a line that names neither share nor compliance: {line!r}")
        (signed if _SIGNED.search(line) else period).extend(find_dates(line))
    return _Scan(
        promo_codes=promo_codes,
        clusters=clusters,
        agreement_ids=_AGREEMENT.findall(blanked),
        retailer_ids=_RETAILER.findall(blanked),
        store_ids=_STORE.findall(blanked),
        product_ids=_PRODUCT.findall(blanked),
        money=find_money(blanked),
        thresholds=thresholds,
        shares=shares,
        period=period,
        signed=signed,
        mechanics=[name for name, pattern in _MECHANICS.items() if pattern.search(blanked)],
    )


T = TypeVar("T")


def _one(values: list[T], what: str) -> T | None:
    distinct = list(dict.fromkeys(values))
    if len(distinct) > 1:
        raise ParseError(f"{what}: several different values {distinct}")
    return distinct[0] if distinct else None


def _required(values: list[T], what: str) -> T:
    value = _one(values, what)
    if value is None:
        raise ParseError(f"{what}: not stated")
    return value


def _period(hits: list[DateHit]) -> tuple[dt.date, dt.date] | None:
    if not hits:
        return None
    kinds = {kind for kind, _ in hits}
    if kinds == {"day"} and len(hits) == 2:
        start, end = hits[0][1], hits[1][1]
    elif kinds == {"month"} and len(hits) in (1, 2):
        start, last = hits[0][1], hits[-1][1]
        end = last.replace(day=calendar.monthrange(last.year, last.month)[1])
    else:
        raise ParseError(f"period: expected two dates or one or two months, found {[d for _, d in hits]}")
    if end < start:
        raise ParseError(f"period: end {end} is before start {start}")
    return start, end


def _signed(hits: list[DateHit], what: str) -> dt.date | None:
    if not hits:
        return None
    if len(hits) != 1 or hits[0][0] != "day":
        raise ParseError(f"{what}: expected one date, found {[d for _, d in hits]}")
    return hits[0][1]


def _percent_in_range(value: Decimal | None, what: str) -> Decimal | None:
    if value is not None and not (0 <= value <= 100):
        raise ParseError(f"{what}: {value} is not between 0 and 100")
    return value


def _stores(scan: _Scan) -> tuple[tuple[str, ...] | None, str | None]:
    cluster = _one(scan.clusters, "cluster")
    if cluster is not None and scan.store_ids:
        raise ParseError("stores: both a cluster and a store list are stated")
    if cluster is not None:
        return None, cluster
    if scan.store_ids:
        return tuple(sorted(set(scan.store_ids))), None
    return None, None


# ---------------------------------------------------------------- public API


def parse_agreement(text: str) -> ParsedAgreement:
    scan = _scan(text)
    if _AMENDMENT_N.search(text):
        raise ParseError("this is an amendment, not an agreement")
    if len(scan.mechanics) != 1:
        raise ParseError(f"mechanic: expected exactly one, found {scan.mechanics or 'none'}")
    mechanic = scan.mechanics[0]
    period = _period(scan.period)
    if period is None:
        raise ParseError("period: not stated")
    store_ids, cluster = _stores(scan)
    if store_ids is None and cluster is None:
        raise ParseError("stores: not stated")
    if not scan.product_ids:
        raise ParseError("products: not stated")
    fee = _required(scan.money, "monthly fee")
    if fee <= 0:
        raise ParseError(f"monthly fee: {fee} is not positive")
    share = _percent_in_range(_one(scan.shares, "agreed shelf share"), "agreed shelf share")
    if mechanic == "shelf_placement" and share is None:
        raise ParseError("agreed shelf share: not stated for a shelf_placement agreement")
    threshold = _percent_in_range(_required(scan.thresholds, "compliance threshold"), "compliance threshold")
    assert threshold is not None
    return ParsedAgreement(
        agreement_id=_required(scan.agreement_ids, "agreement id"),
        retailer_id=_required(scan.retailer_ids, "retailer"),
        store_ids=store_ids or (),
        cluster=cluster,
        product_ids=tuple(sorted(set(scan.product_ids))),
        mechanic=mechanic,
        start=period[0],
        end=period[1],
        monthly_fee=fee,
        threshold_pct=threshold,
        agreed_share_pct=share,
        promo_code=_required(scan.promo_codes, "promo code"),
        signed_date=_signed(scan.signed, "signed date"),
    )


def parse_amendment(text: str) -> ParsedAmendment:
    scan = _scan(text)
    numbers = [int(m.group("n")) for m in _AMENDMENT_N.finditer(text)]
    n = _required(numbers, "amendment number")
    if n < 1:
        raise ParseError(f"amendment number: {n} is not 1 or more")
    if scan.mechanics:
        raise ParseError(f"an amendment may not change the mechanic, found {scan.mechanics}")
    if scan.shares:
        raise ParseError("an amendment may not change the agreed shelf share")
    if scan.product_ids or scan.promo_codes:
        raise ParseError("an amendment may not change products or the promo code")
    period = _period(scan.period)
    store_ids, cluster = _stores(scan)
    fee = _one(scan.money, "monthly fee")
    if fee is not None and fee <= 0:
        raise ParseError(f"monthly fee: {fee} is not positive")
    threshold = _percent_in_range(_one(scan.thresholds, "compliance threshold"), "compliance threshold")
    if period is None and store_ids is None and cluster is None and fee is None and threshold is None:
        raise ParseError("amendment changes no term")
    return ParsedAmendment(
        agreement_id=_required(scan.agreement_ids, "agreement id"),
        n=n,
        issued_date=_signed(scan.signed, "issued date"),
        start=None if period is None else period[0],
        end=None if period is None else period[1],
        store_ids=store_ids,
        cluster=cluster,
        monthly_fee=fee,
        threshold_pct=threshold,
    )


def parse_document(document_id: str, text: str) -> ParsedAgreement | ParsedAmendment:
    """Parse `agreements/<document_id>.md`, checking the file name agrees with the text."""
    m = _AMEND_NAME.match(document_id)
    if m:
        amendment = parse_amendment(text)
        if (amendment.agreement_id, amendment.n) != (m.group("base"), int(m.group("n"))):
            raise ParseError(f"{document_id}: text says amendment {amendment.n} to {amendment.agreement_id}")
        return amendment
    agreement = parse_agreement(text)
    if agreement.agreement_id != document_id:
        raise ParseError(f"{document_id}: text names agreement {agreement.agreement_id}")
    return agreement
