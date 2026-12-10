"""Rule oracle for Statement 3 (spec 01, task 1.2, design D1-2 and D1-10).

Pure functions over typed inputs. No file access, no randomness, no model. The binding rules come from
the statement (S p2) and `.kiro/steering/business-rules.md`. The conventions the statement leaves open
come from `data/SCHEMA.md` (P3 to P8, P11). Where a convention says "never generated", the oracle raises
`ConventionError` instead of guessing.

Inputs are *effective* agreement terms (amendments already applied, clusters already expanded). The file
loading layer (CSV and `docparse`) is added in task 1.10.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

Mechanic = Literal["display", "shelf_placement", "price_cut"]
Finding = Literal["valid", "invalid", "partial", "no_agreement", "insufficient_evidence"]
Reason = Literal["", "below_compliance", "outside_dates", "wrong_stores", "duplicate", "over_fee"]

# SCHEMA.md P4: a compacted token run "looks like" an agreement id or a promo code.
DEFAULT_CODE_PATTERNS: tuple[str, ...] = (r"^A\d{3,}$", r"^NV[A-Z]\d{3}\d{2}\d{4}$")

_TOKEN = re.compile(r"[A-Za-z0-9]+")
_NON_ALNUM = re.compile(r"[^A-Za-z0-9]")


class ConventionError(ValueError):
    """Input breaks a SCHEMA.md convention marked "never generated" (P5, P6, P7)."""


@dataclass(frozen=True)
class Agreement:
    """Effective terms of one agreement."""

    agreement_id: str
    retailer_id: str
    store_ids: frozenset[str]
    start: dt.date
    end: dt.date
    monthly_fee: Decimal
    threshold_pct: Decimal
    mechanic: Mechanic
    agreed_share_pct: Decimal | None
    promo_code: str


@dataclass(frozen=True)
class Deduction:
    deduction_id: str
    retailer_id: str
    date: dt.date
    period_start: dt.date
    period_end: dt.date
    amount: Decimal
    stores_cited: tuple[str, ...]
    reference_text: str


@dataclass(frozen=True)
class Visit:
    """One visit. `negative_display` and `negative_price` say the notes deny the display or price."""

    visit_id: str
    store_id: str
    date: dt.date
    display_present: bool | None
    shelf_share_pct: Decimal | None
    promo_price_seen: bool | None
    out_of_stock: bool | None
    negative_display: bool = False
    negative_price: bool = False


@dataclass(frozen=True)
class AgreementFacts:
    """Per-agreement compliance facts for the deduction period (used for tags and evidence)."""

    agreement_id: str
    stores: int
    visited: int
    complying: int
    overridden_visits: int


@dataclass(frozen=True)
class Verdict:
    deduction_id: str
    agreement_ids: tuple[str, ...]
    finding: Finding
    reason: Reason
    disputable_amount: Decimal
    facts: tuple[AgreementFacts, ...] = field(default=())


# ---------------------------------------------------------------- matching (S p2, SCHEMA.md P3 to P6)


def compact(code: str) -> str:
    """Letters and digits only, upper-cased (SCHEMA.md P3)."""
    return _NON_ALNUM.sub("", code).upper()


def _token_runs(text: str) -> list[tuple[int, int, str]]:
    """Every run of consecutive tokens as (first, last_exclusive, joined)."""
    tokens = [t.upper() for t in _TOKEN.findall(text)]
    runs: list[tuple[int, int, str]] = []
    for i in range(len(tokens)):
        joined = ""
        for j in range(i, len(tokens)):
            joined += tokens[j]
            runs.append((i, j + 1, joined))
    return runs


@dataclass(frozen=True)
class Reference:
    named: tuple[str, ...]
    unknown: tuple[str, ...]


def read_reference(
    text: str,
    retailer_agreements: Sequence[Agreement],
    code_patterns: Sequence[str] = DEFAULT_CODE_PATTERNS,
) -> Reference:
    """Agreements of the retailer that the text names, and unknown look-alike codes it names.

    A look-alike run that overlaps a span naming a known code is ignored, so "A001 2026-08" does not
    produce the unknown id "A0012026".
    """
    by_code: dict[str, str] = {}
    for ag in retailer_agreements:
        by_code[compact(ag.agreement_id)] = ag.agreement_id
        if ag.promo_code:
            by_code[compact(ag.promo_code)] = ag.agreement_id
    runs = _token_runs(text)
    named: list[str] = []
    covered: set[int] = set()
    for first, last, joined in runs:
        agreement_id = by_code.get(joined)
        if agreement_id is not None:
            if agreement_id not in named:
                named.append(agreement_id)
            covered.update(range(first, last))
    patterns = [re.compile(p) for p in code_patterns]
    unknown: list[str] = []
    for first, last, joined in runs:
        if joined in by_code or covered.intersection(range(first, last)):
            continue
        if any(p.fullmatch(joined) for p in patterns) and joined not in unknown:
            unknown.append(joined)
    return Reference(tuple(sorted(named)), tuple(unknown))


def match(
    deduction: Deduction,
    agreements: Sequence[Agreement],
    code_patterns: Sequence[str] = DEFAULT_CODE_PATTERNS,
) -> tuple[str, ...]:
    """Matched agreement ids (empty means no agreement). Raises ConventionError for P5, P6 and P7."""
    if not deduction.stores_cited:
        raise ConventionError(f"{deduction.deduction_id}: empty stores_cited (SCHEMA.md P7)")
    own = [ag for ag in agreements if ag.retailer_id == deduction.retailer_id]
    ref = read_reference(deduction.reference_text, own, code_patterns)
    if ref.named and ref.unknown:
        raise ConventionError(
            f"{deduction.deduction_id}: names known {list(ref.named)} and unknown {list(ref.unknown)} "
            "(SCHEMA.md P5)"
        )
    if ref.named:
        return ref.named
    if ref.unknown:
        return ()
    cited = set(deduction.stores_cited)
    fits = sorted(
        ag.agreement_id
        for ag in own
        if cited <= ag.store_ids and ag.start <= deduction.period_start and deduction.period_end <= ag.end
    )
    if len(fits) > 1:
        raise ConventionError(f"{deduction.deduction_id}: fallback fits {fits} (SCHEMA.md P6)")
    return tuple(fits)


# ---------------------------------------------------------------- compliance (S p2)


def shows_mechanic(visit: Visit, agreement: Agreement) -> bool:
    """Notes override one way only (true to false) and never touch shelf share. Empty never shows it."""
    if agreement.mechanic == "display":
        return visit.display_present is True and not visit.negative_display
    if agreement.mechanic == "price_cut":
        return visit.promo_price_seen is True and not visit.negative_price
    if visit.shelf_share_pct is None or agreement.agreed_share_pct is None:
        return False
    return visit.shelf_share_pct >= agreement.agreed_share_pct


def _overridden(visit: Visit, agreement: Agreement) -> bool:
    if agreement.mechanic == "display":
        return visit.display_present is True and visit.negative_display
    if agreement.mechanic == "price_cut":
        return visit.promo_price_seen is True and visit.negative_price
    return False


def period_facts(agreement: Agreement, deduction: Deduction, visits: Iterable[Visit]) -> AgreementFacts:
    """Only visits in the period to the agreement's stores count."""
    if not agreement.store_ids:
        raise ConventionError(f"{agreement.agreement_id}: agreement has no stores")
    per_store: dict[str, list[Visit]] = {}
    for v in visits:
        if v.store_id in agreement.store_ids and deduction.period_start <= v.date <= deduction.period_end:
            per_store.setdefault(v.store_id, []).append(v)
    complying = 0
    overridden = 0
    for store_visits in per_store.values():
        n = len(store_visits)
        shown = sum(1 for v in store_visits if shows_mechanic(v, agreement))
        oos = sum(1 for v in store_visits if v.out_of_stock is True)
        overridden += sum(1 for v in store_visits if _overridden(v, agreement))
        if 2 * shown > n and 2 * oos <= n:
            complying += 1
    return AgreementFacts(
        agreement.agreement_id, len(agreement.store_ids), len(per_store), complying, overridden
    )


def below_threshold(facts: AgreementFacts, threshold_pct: Decimal) -> bool:
    """SCHEMA.md P11: exact arithmetic, equal passes."""
    return facts.complying * 100 < threshold_pct * facts.visited


# ---------------------------------------------------------------- findings (S p2 rule order 1 to 7)


def _earlier_key(d: Deduction) -> tuple[dt.date, str]:
    return (d.date, d.deduction_id)


def evaluate(
    agreements: Sequence[Agreement],
    deductions: Sequence[Deduction],
    visits: Sequence[Visit],
    code_patterns: Sequence[str] = DEFAULT_CODE_PATTERNS,
) -> dict[str, Verdict]:
    """Verdict per deduction id. The first rule that applies decides."""
    ids = [a.agreement_id for a in agreements]
    if len(ids) != len(set(ids)):
        raise ConventionError("duplicate agreement_id")
    by_id = {a.agreement_id: a for a in agreements}
    matched = {d.deduction_id: match(d, agreements, code_patterns) for d in deductions}

    seen: set[tuple[tuple[str, ...], dt.date, dt.date]] = set()
    duplicates: set[str] = set()
    for d in sorted(deductions, key=_earlier_key):
        ag_ids = matched[d.deduction_id]
        if not ag_ids:
            continue
        key = (ag_ids, d.period_start, d.period_end)
        if key in seen:
            duplicates.add(d.deduction_id)
        seen.add(key)

    verdicts: dict[str, Verdict] = {}
    for d in deductions:
        verdicts[d.deduction_id] = _judge(d, [by_id[i] for i in matched[d.deduction_id]], visits, duplicates)
    return verdicts


def _judge(d: Deduction, ags: list[Agreement], visits: Sequence[Visit], duplicates: set[str]) -> Verdict:
    ag_ids = tuple(a.agreement_id for a in ags)

    def verdict(
        finding: Finding, reason: Reason, amount: Decimal, facts: tuple[AgreementFacts, ...] = ()
    ) -> Verdict:
        return Verdict(d.deduction_id, ag_ids, finding, reason, amount, facts)

    zero = Decimal(0)
    if not ags:  # rule 1
        return verdict("no_agreement", "", zero)
    if d.deduction_id in duplicates:  # rule 2
        return verdict("invalid", "duplicate", d.amount)
    if any(not (a.start <= d.period_start and d.period_end <= a.end) for a in ags):  # rule 3
        return verdict("invalid", "outside_dates", d.amount)
    combined: set[str] = set()
    for a in ags:
        combined |= a.store_ids
    if not set(d.stores_cited) <= combined:  # rule 4
        return verdict("invalid", "wrong_stores", d.amount)
    facts = tuple(period_facts(a, d, visits) for a in ags)
    if any(2 * f.visited < f.stores for f in facts):  # rule 5
        return verdict("insufficient_evidence", "", zero, facts)
    if any(below_threshold(f, a.threshold_pct) for f, a in zip(facts, ags, strict=True)):  # rule 6
        return verdict("invalid", "below_compliance", d.amount, facts)
    fee = sum((a.monthly_fee for a in ags), zero)
    if d.amount > fee:  # rule 7
        return verdict("partial", "over_fee", d.amount - fee, facts)
    return verdict("valid", "", zero, facts)
