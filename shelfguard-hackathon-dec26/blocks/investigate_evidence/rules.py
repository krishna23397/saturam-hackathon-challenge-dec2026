"""Statement 3 finding rules as a pure, deterministic engine (spec 04 DR-R1 to DR-R5, design D4-1).

No I/O, no model, no randomness. Money is `Decimal` INR and every comparison is exact:
- coverage: fewer than half visited means `2 * visited < stores` (exactly half passes);
- a store complies when `2 * shown > visits` and `2 * out_of_stock <= visits` (exactly half fails the
  mechanic and passes the stock test);
- below threshold means `complying * 100 < threshold * visited` (equal passes);
- over fee means `amount > fee` (equal is not over); the auto-filing limit is `disputable <= limit`.
Notes override one way only: a true display or price checkbox with a contradicting note does not show the
mechanic; a false or empty checkbox never becomes true; shelf share is never overridden.
Sales are not an input: they can never decide a finding.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

Finding = Literal["valid", "invalid", "partial", "no_agreement", "insufficient_evidence"]
Reason = Literal["", "below_compliance", "outside_dates", "wrong_stores", "duplicate", "over_fee"]
Route = Literal["auto_filed", "analyst", "none"]
Outcome = Literal["pass", "fail", "not_reached", "undecided"]
ZERO = Decimal(0)


@dataclass(frozen=True)
class Terms:
    agreement_id: str
    store_ids: frozenset[str]
    start: dt.date | None
    end: dt.date | None
    fee: Decimal | None
    threshold: Decimal | None
    mechanic: str | None
    agreed_share: Decimal | None = None
    provenance: dict[str, str] = field(default_factory=dict)
    incomplete: tuple[str, ...] = ()


@dataclass(frozen=True)
class Claim:
    deduction_id: str
    date: dt.date
    period_start: dt.date
    period_end: dt.date
    amount: Decimal
    stores_cited: tuple[str, ...]


@dataclass(frozen=True)
class Visit:
    visit_id: str
    store_id: str
    date: dt.date
    display: bool | None
    price: bool | None
    share: Decimal | None
    out_of_stock: bool | None
    contradict_display: bool = False  # notes say the display was not there (meaningful on a true box)
    contradict_price: bool = False


@dataclass(frozen=True)
class StoreOutcome:
    store_id: str
    visits: int
    shown: int
    out_of_stock: int
    complies: bool
    visit_ids: tuple[str, ...]


@dataclass(frozen=True)
class Facts:
    agreement_id: str
    stores: int
    visited: int
    complying: int
    outcomes: tuple[StoreOutcome, ...]
    overridden: int

    @property
    def insufficient(self) -> bool:
        return 2 * self.visited < self.stores

    def below(self, threshold: Decimal) -> bool:
        return self.complying * 100 < threshold * self.visited


@dataclass(frozen=True)
class Check:
    rule: int
    name: str
    outcome: Outcome
    detail: str = ""


@dataclass(frozen=True)
class Cite:
    source: str
    id: str
    quote: str | None = None


@dataclass
class Decision:
    deduction_id: str
    agreement_ids: tuple[str, ...]
    finding: Finding
    reason: Reason
    disputable_amount: Decimal
    route: Route
    route_reason: str
    decisive_rule: int
    trace: list[Check]
    evidence: list[Cite]
    facts: tuple[Facts, ...] = ()


# ---------------------------------------------------------------- observations


def shows(visit: Visit, terms: Terms) -> bool:
    """Does this visit show the agreed mechanic? Empty never shows it; notes only turn true into false."""
    if terms.mechanic == "display":
        return visit.display is True and not visit.contradict_display
    if terms.mechanic == "price_cut":
        return visit.price is True and not visit.contradict_price
    if terms.mechanic == "shelf_placement":
        share, agreed = visit.share, terms.agreed_share
        return share is not None and agreed is not None and share >= agreed
    return False


def overridden(visit: Visit, terms: Terms) -> bool:
    if terms.mechanic == "display":
        return visit.display is True and visit.contradict_display
    if terms.mechanic == "price_cut":
        return visit.price is True and visit.contradict_price
    return False


def store_outcome(store_id: str, visits: Sequence[Visit], terms: Terms) -> StoreOutcome:
    n = len(visits)
    shown = sum(1 for v in visits if shows(v, terms))
    oos = sum(1 for v in visits if v.out_of_stock is True)
    ordered = sorted(visits, key=lambda v: (v.date, v.visit_id))
    return StoreOutcome(
        store_id=store_id,
        visits=n,
        shown=shown,
        out_of_stock=oos,
        complies=n > 0 and 2 * shown > n and 2 * oos <= n,
        visit_ids=tuple(v.visit_id for v in ordered),
    )


def period_facts(terms: Terms, start: dt.date, end: dt.date, visits: Iterable[Visit]) -> Facts:
    """Only visits in the period to the agreement's stores count (S p2)."""
    by_store: dict[str, list[Visit]] = {}
    for v in visits:
        if v.store_id in terms.store_ids and start <= v.date <= end:
            by_store.setdefault(v.store_id, []).append(v)
    outcomes = tuple(store_outcome(s, vs, terms) for s, vs in sorted(by_store.items()))
    return Facts(
        agreement_id=terms.agreement_id,
        stores=len(terms.store_ids),
        visited=len(outcomes),
        complying=sum(1 for o in outcomes if o.complies),
        outcomes=outcomes,
        overridden=sum(1 for vs in by_store.values() for v in vs if overridden(v, terms)),
    )


# ---------------------------------------------------------------- duplicates (rule 2)


def duplicates(claims: Sequence[Claim], matched: Mapping[str, Sequence[str]]) -> dict[str, str]:
    """deduction_id -> the earlier deduction it repeats (same matched set, same period)."""
    first: dict[tuple[tuple[str, ...], dt.date, dt.date], str] = {}
    earlier: dict[str, str] = {}
    for c in sorted(claims, key=lambda c: (c.date, c.deduction_id)):
        ids = tuple(sorted(matched.get(c.deduction_id, ())))
        if not ids:
            continue
        key = (ids, c.period_start, c.period_end)
        if key in first:
            earlier[c.deduction_id] = first[key]
        else:
            first[key] = c.deduction_id
    return earlier


# ---------------------------------------------------------------- decide

RULES = (
    (1, "no_agreement"),
    (2, "duplicate"),
    (3, "outside_dates"),
    (4, "wrong_stores"),
    (5, "insufficient_evidence"),
    (6, "below_compliance"),
    (7, "over_fee"),
)


def route_for(finding: Finding, disputable: Decimal, limit: Decimal, undecided: str) -> tuple[Route, str]:
    if undecided:
        return "analyst", undecided
    if finding == "valid":
        return "none", ""
    if finding in ("no_agreement", "insufficient_evidence"):
        return "analyst", finding
    if disputable <= limit:
        return "auto_filed", "within limit"
    return "analyst", "over auto-filing limit"


class _Case:
    """Working state for one decision: the trace, the evidence and any reason to send it to the analyst."""

    def __init__(self, claim: Claim, terms: Sequence[Terms], limit: Decimal, undecided: str) -> None:
        self.claim = claim
        self.ids = tuple(sorted(t.agreement_id for t in terms))
        self.limit = limit
        self.undecided = undecided
        self.trace: list[Check] = []
        self.evidence: list[Cite] = [Cite("deductions", claim.deduction_id)]
        self.evidence += [Cite("agreements", a) for a in self.ids]

    def check(self, rule: int, outcome: Outcome, detail: str = "") -> None:
        self.trace.append(Check(rule, RULES[rule - 1][1], outcome, detail))

    def cite_doc(self, doc: str | None) -> None:
        if doc and not any(e.source == "agreements" and e.id == doc for e in self.evidence):
            self.evidence.append(Cite("agreements", doc))

    def hold(self, reason: str) -> None:
        self.undecided = self.undecided or reason

    def finish(
        self, rule: int, finding: Finding, reason: Reason, amount: Decimal, facts: tuple[Facts, ...] = ()
    ) -> Decision:
        self.trace.extend(Check(n, name, "not_reached") for n, name in RULES if n > rule)
        route, why = route_for(finding, amount, self.limit, self.undecided)
        did = self.claim.deduction_id
        return Decision(
            did, self.ids, finding, reason, amount, route, why, rule, self.trace, self.evidence, facts
        )


def decide(
    claim: Claim,
    terms: Sequence[Terms],
    *,
    earlier: str | None,
    visits: Iterable[Visit],
    limit: Decimal,
    needs_analyst: Sequence[str] = (),
    max_visit_citations: int = 10,
) -> Decision:
    """Apply rules 1 to 7 in order; the first rule that applies decides (S p2)."""
    case = _Case(claim, terms, limit, ", ".join(needs_analyst))
    amount = claim.amount

    # Rule 1: no agreement
    if not terms:
        case.check(1, "fail", "no agreement matches")
        return case.finish(1, "no_agreement", "", ZERO)
    case.check(1, "pass", f"matched {list(case.ids)}")

    # Rule 2: duplicate
    if earlier is not None:
        case.check(2, "fail", f"repeats {earlier} (same agreements, same period)")
        case.evidence.append(Cite("deductions", earlier))
        return case.finish(2, "invalid", "duplicate", amount)
    case.check(2, "pass")

    # Rule 3: outside dates, for each agreement
    dated = [t for t in terms if t.start is not None and t.end is not None]
    if len(dated) < len(terms):
        case.hold("missing dates in " + ", ".join(t.agreement_id for t in terms if t not in dated))

    def contains(t: Terms) -> bool:
        assert t.start is not None and t.end is not None
        return t.start <= claim.period_start and claim.period_end <= t.end

    outside = [t for t in dated if not contains(t)]
    if outside:
        t = outside[0]
        period = f"{claim.period_start}..{claim.period_end}"
        case.check(3, "fail", f"period {period} outside {t.agreement_id} {t.start}..{t.end}")
        for o in outside:
            case.cite_doc(o.provenance.get("start_date"))
            case.cite_doc(o.provenance.get("end_date"))
        return case.finish(3, "invalid", "outside_dates", amount)
    case.check(3, "pass" if len(dated) == len(terms) else "undecided")

    # Rule 4: wrong stores, against the agreements' stores combined
    combined: set[str] = set()
    for t in terms:
        combined |= t.store_ids
    wrong = sorted(set(claim.stores_cited) - combined)
    if wrong:
        case.check(4, "fail", f"cites stores not in the agreement: {wrong}")
        for t in terms:
            case.cite_doc(t.provenance.get("store_ids"))
        case.evidence.extend(Cite("stores", s) for s in wrong)
        return case.finish(4, "invalid", "wrong_stores", amount)
    case.check(4, "pass")

    # Rule 5: insufficient evidence, for each agreement
    visits = list(visits)
    facts = tuple(period_facts(t, claim.period_start, claim.period_end, visits) for t in terms)
    short = [f for f in facts if f.insufficient]
    if short:
        f = short[0]
        case.check(5, "fail", f"{f.agreement_id}: {f.visited} of {f.stores} stores visited")
        return case.finish(5, "insufficient_evidence", "", ZERO, facts)
    case.check(5, "pass", "; ".join(f"{f.agreement_id}: {f.visited}/{f.stores}" for f in facts))

    # Rule 6: below compliance, for each agreement
    thresholds = {t.agreement_id: t.threshold for t in terms}
    provenance = {t.agreement_id: t.provenance for t in terms}
    if any(th is None for th in thresholds.values()):
        case.hold("missing threshold in " + ", ".join(a for a, th in thresholds.items() if th is None))
    below = [f for f in facts if (th := thresholds[f.agreement_id]) is not None and f.below(th)]
    if below:
        f = below[0]
        rate = f"{f.complying}/{f.visited}"
        case.check(6, "fail", f"{f.agreement_id}: {rate} complying < {thresholds[f.agreement_id]}%")
        cited = 0
        for b in below:
            for outcome in b.outcomes:
                if outcome.complies:
                    continue
                for vid in outcome.visit_ids:
                    if cited < max_visit_citations:
                        case.evidence.append(Cite("visits", vid))
                        cited += 1
            case.cite_doc(provenance[b.agreement_id].get("threshold_pct"))
        return case.finish(6, "invalid", "below_compliance", amount, facts)
    case.check(6, "undecided" if case.undecided.startswith("missing threshold") else "pass")

    # Rule 7: over fee, against the agreements' fees summed
    fees = [t.fee for t in terms]
    if any(fee is None for fee in fees):
        case.hold("missing monthly fee")
        case.check(7, "undecided")
        return case.finish(7, "valid", "", ZERO, facts)
    fee = sum((x for x in fees if x is not None), ZERO)
    if amount > fee:
        case.check(7, "fail", f"amount {amount} > fee {fee}")
        for t in terms:
            case.cite_doc(t.provenance.get("monthly_fee"))
        return case.finish(7, "partial", "over_fee", amount - fee, facts)
    case.check(7, "pass", f"amount {amount} <= fee {fee}")
    return case.finish(7, "valid", "", ZERO, facts)
