"""Slot plan: the intended finding of every deduction (spec 01 task 1.6, DF-R10, DF-R11, design step 5).

A slot is an (agreement, month) inside the agreement's effective dates. Every deduction that is not a
duplicate repeat gets its own matched-agreement set and period, so the only duplicates are the planted ones
(Statement 3 rule 2 compares the set of matched agreements and the period).

The plan only states intent. The generator writes the files, the oracle re-derives every finding from the
files, and any difference aborts the run (DF-R12.2). Money is INR, whole rupees.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from data.config import GeneratorConfig
from data.world.mdm import MasterData
from data.world.rng import PlanError, Streams
from data.world.tpm import Agreement, Tpm, Window

EXPECTED: dict[str, tuple[str, str]] = {
    "valid": ("valid", ""),
    "duplicate": ("invalid", "duplicate"),
    "outside_dates": ("invalid", "outside_dates"),
    "wrong_stores": ("invalid", "wrong_stores"),
    "below_compliance": ("invalid", "below_compliance"),
    "over_fee": ("partial", "over_fee"),
    "no_agreement": ("no_agreement", ""),
    "insufficient_evidence": ("insufficient_evidence", ""),
}
FULL_AMOUNT = ("duplicate", "outside_dates", "wrong_stores", "below_compliance")
NAMED_STYLES = (("clean_code", 35), ("noisy_code", 30), ("id_sentence", 35))
ANY_STYLES = (
    ("clean_code", 20),
    ("noisy_code", 20),
    ("id_sentence", 20),
    ("free_text", 20),
    ("invoice_note", 20),
)
NO_AGREEMENT_STYLES = ["unknown_id"] * 4 + ["retired_code"] * 4 + ["near_miss"] * 3 + ["free_text"] * 4


@dataclass
class CellTarget:
    """Visits to plant for one agreement in one month: how many stores visited and how many comply."""

    agreement_id: str
    month: int
    kind: str  # ok | below | insufficient | outside_below
    visited: int
    complying: int
    pass_recipes: list[str] = field(default_factory=list)
    fail_recipes: list[str] = field(default_factory=list)
    high_sales: bool = False  # sales lift despite low compliance (supporting evidence never decides)


@dataclass
class Intent:
    key: int
    group: str
    retailer_id: str
    agreement_ids: tuple[str, ...]
    month: int
    cited: tuple[str, ...]
    amount: Decimal
    disputable: Decimal
    must_name: bool = False
    style: str = ""
    boundaries: list[str] = field(default_factory=list)
    duplicate_of: int | None = None
    same_date: bool = False

    @property
    def expected(self) -> tuple[str, str]:
        return EXPECTED[self.group]


@dataclass
class Plan:
    intents: list[Intent]
    targets: dict[tuple[str, int], CellTarget]


def min_complying(threshold: Decimal, visited: int) -> int:
    """Smallest complying count with complying * 100 >= threshold * visited (SCHEMA.md P11)."""
    return math.ceil(threshold * visited / 100)


class Planner:
    def __init__(self, cfg: GeneratorConfig, streams: Streams, mdm: MasterData, tpm: Tpm, window: Window):
        self.cfg = cfg
        self.rng = streams.get("plan")
        self.mdm = mdm
        self.tpm = tpm
        self.window = window
        self.by_id = tpm.by_id
        self.limit = cfg.auto_file_limit_inr
        self.used: set[tuple[str, int]] = set()
        self.outside_used: set[tuple[str, int]] = set()
        self.intents: list[Intent] = []
        self.targets: dict[tuple[str, int], CellTarget] = {}
        self.slots = [(a.agreement_id, i) for a in tpm.agreements for i in a.months]
        self.rng.shuffle(self.slots)
        self.by_retailer: dict[str, list[Agreement]] = {}
        for a in tpm.agreements:
            self.by_retailer.setdefault(a.retailer_id, []).append(a)

    # ------------------------------------------------------------ helpers

    def count(self, group: str) -> int:
        return sum(1 for x in self.intents if x.group == group)

    def take(self, pred: Callable[[Agreement, int], bool], what: str) -> tuple[Agreement, int]:
        for aid, i in self.slots:
            if (aid, i) in self.used:
                continue
            a = self.by_id[aid]
            if pred(a, i):
                self.used.add((aid, i))
                return a, i
        raise PlanError(f"no free slot for {what}")

    def cite(self, stores: frozenset[str]) -> list[str]:
        ordered = sorted(stores)
        if self.rng.random() < 0.5:
            return ordered
        return sorted(self.rng.sample(ordered, self.rng.randint(1, len(ordered))))

    def target(
        self,
        a: Agreement,
        i: int,
        kind: str,
        *,
        visited: int | None = None,
        complying: int | None = None,
        pass_recipes: list[str] | None = None,
        fail_recipes: list[str] | None = None,
    ) -> CellTarget:
        rng = self.rng
        n = len(a.eff_stores)
        t = a.eff_threshold
        if kind == "ok":
            v = visited if visited is not None else (n if rng.random() < 0.7 else rng.randint(n // 2 + 1, n))
            low = min_complying(t, v)
            c = complying if complying is not None else (v if rng.random() < 0.6 else rng.randint(low, v))
            if c < low:
                raise PlanError(f"{a.agreement_id}: complying {c} below threshold for an ok target")
        elif kind == "below":
            v = visited if visited is not None else (n if rng.random() < 0.6 else rng.randint(n // 2 + 1, n))
            high = min_complying(t, v) - 1
            c = complying if complying is not None else rng.randint(max(0, high - 2), high)
            if c > high:
                raise PlanError(f"{a.agreement_id}: complying {c} not below threshold")
        elif kind == "insufficient":
            v = visited if visited is not None else rng.randint(0, (n - 1) // 2)
            c = complying if complying is not None else rng.randint(0, v)
            if 2 * v >= n:
                raise PlanError(f"{a.agreement_id}: {v} of {n} visited is not fewer than half")
        elif kind == "outside_below":
            v, c = n, 0
        else:
            raise ValueError(kind)
        pr, fr = list(pass_recipes or []), list(fail_recipes or [])
        if len(pr) > c or len(fr) > v - c:
            raise PlanError(f"{a.agreement_id}: recipes do not fit {c} complying of {v} visited")
        cell = CellTarget(a.agreement_id, i, kind, v, c, pr, fr)
        self.targets[(a.agreement_id, i)] = cell
        return cell

    def add(
        self,
        group: str,
        ags: list[Agreement],
        i: int,
        cited: list[str],
        amount: int,
        **kw: object,
    ) -> Intent:
        fee = sum(int(a.eff_fee) for a in ags)
        if group in FULL_AMOUNT:
            disputable = amount
        elif group == "over_fee":
            disputable = amount - fee
            if disputable <= 0:
                raise PlanError("over_fee amount must exceed the fee")
        else:
            disputable = 0
        x = Intent(
            key=len(self.intents),
            group=group,
            retailer_id=ags[0].retailer_id if ags else str(kw.pop("retailer_id")),
            agreement_ids=tuple(sorted(a.agreement_id for a in ags)),
            month=i,
            cited=tuple(sorted(set(cited))),
            amount=Decimal(amount),
            disputable=Decimal(disputable),
        )
        for name, value in kw.items():
            setattr(x, name, value)
        self.intents.append(x)
        return x

    # ------------------------------------------------------------ amounts (INR)

    def amt_valid(self, fee: int) -> int:
        return max(1000, int(fee * self.rng.uniform(0.6, 1.0)))

    def amt_full(self, fee: int, over: bool) -> int:
        x = int(fee * self.rng.uniform(0.8, 1.1))
        if over:
            return max(x, self.limit + self.rng.randint(1, 40000))
        return x if x <= self.limit else self.rng.randint(150000, self.limit)

    def amt_over_fee(self, fee: int, over: bool) -> int:
        high = int(fee * 0.6)
        if over:
            if high < self.limit + 1:
                raise PlanError("fee too small for an over-limit partial")
            return fee + self.rng.randint(self.limit + 1, high)
        high = min(high, self.limit)
        return fee + self.rng.randint(max(1, int(fee * 0.05)), max(1, high))

    # ------------------------------------------------------------ plan steps

    def build(self) -> Plan:
        self.two_promotions()
        self.boundaries()
        self.fill("below_compliance", self.cfg.over_limit.get("below_compliance", 0))
        self.fill("over_fee", self.cfg.over_limit.get("over_fee", 0) - 1)  # the 200001 boundary is one
        self.fill("insufficient_evidence", 0)
        self.wrong_stores()
        self.outside_dates()
        self.no_agreement()
        self.valid_fill()
        self.duplicates()
        self.styles()
        self.check()
        return Plan(self.intents, self.targets)

    def two_promotions(self) -> None:
        kinds = ["valid", "valid", "below_compliance", "over_fee"]
        kinds += ["valid"] * (self.cfg.two_promotions - len(kinds))
        for kind in kinds:
            pair: tuple[Agreement, Agreement, int] | None = None
            for aid, i in self.slots:
                if (aid, i) in self.used:
                    continue
                a = self.by_id[aid]
                for b in self.by_retailer[a.retailer_id]:
                    if b is not a and i in b.months and (b.agreement_id, i) not in self.used:
                        pair = (a, b, i)
                        break
                if pair:
                    break
            if pair is None:
                raise PlanError("no two agreements of one retailer share a free month")
            a, b, i = pair
            a, b = sorted((a, b), key=lambda x: x.agreement_id)
            self.used.update({(a.agreement_id, i), (b.agreement_id, i)})
            self.target(a, i, "ok")
            self.target(b, i, "below" if kind == "below_compliance" else "ok")
            fee = int(a.eff_fee) + int(b.eff_fee)
            if kind == "valid":
                amount = self.amt_valid(fee)
            elif kind == "below_compliance":
                amount = self.amt_full(fee, over=False)
            else:
                amount = self.amt_over_fee(fee, over=False)
            cited = self.cite(a.eff_stores)[:2] + self.cite(b.eff_stores)[:2]
            label = {"valid": "two_promotions_valid", "below_compliance": "two_promotions_one_fails"}
            self.add(
                kind,
                [a, b],
                i,
                cited,
                amount,
                must_name=True,
                style="two_refs",
                boundaries=[label.get(kind, "two_promotions_over_fee")],
            )

    def boundaries(self) -> None:
        rng = self.rng

        def any_slot(a: Agreement, i: int) -> bool:
            return True

        def checkbox_mechanic(a: Agreement, i: int) -> bool:
            return a.mechanic in ("display", "price_cut")

        def exact_rate_v(a: Agreement) -> int | None:
            n = len(a.eff_stores)
            for v in range(n, n // 2, -1):
                if (a.eff_threshold * v) % 100 == 0 and a.eff_threshold < 100:
                    return v
            return None

        # valid boundaries
        a, i = self.take(lambda a, i: exact_rate_v(a) is not None, "rate equal to threshold")
        v = exact_rate_v(a)
        assert v is not None
        self.target(a, i, "ok", visited=v, complying=int(a.eff_threshold * v / 100))
        self.add(
            "valid",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_valid(int(a.eff_fee)),
            boundaries=["rate_equal"],
        )
        for _ in range(2):
            a, i = self.take(lambda a, i: len(a.eff_stores) % 2 == 0, "coverage exactly half")
            half = len(a.eff_stores) // 2
            self.target(
                a, i, "ok", visited=half, complying=rng.randint(min_complying(a.eff_threshold, half), half)
            )
            self.add(
                "valid",
                [a],
                i,
                self.cite(a.eff_stores),
                self.amt_valid(int(a.eff_fee)),
                boundaries=["half_coverage"],
            )
        a, i = self.take(any_slot, "out of stock exactly half")
        self.target(a, i, "ok", pass_recipes=["oos_half"])
        self.add(
            "valid", [a], i, self.cite(a.eff_stores), self.amt_valid(int(a.eff_fee)), boundaries=["oos_half"]
        )
        a, i = self.take(lambda a, i: a.mechanic == "shelf_placement", "shelf share equal to agreed")
        self.target(a, i, "ok", pass_recipes=["share_equal"])
        self.add(
            "valid",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_valid(int(a.eff_fee)),
            boundaries=["share_equal"],
        )
        for _ in range(3):
            a, i = self.take(checkbox_mechanic, "override that does not change the result")
            self.target(a, i, "ok", pass_recipes=["override_soft"])
            self.add(
                "valid",
                [a],
                i,
                self.cite(a.eff_stores),
                self.amt_valid(int(a.eff_fee)),
                boundaries=["notes_nondecisive"],
            )
        for _ in range(5):
            a, i = self.take(any_slot, "amount equal to fee")
            self.target(a, i, "ok")
            self.add(
                "valid", [a], i, self.cite(a.eff_stores), int(a.eff_fee), boundaries=["amount_equal_fee"]
            )
        a, i = self.take(lambda a, i: i in a.added_months, "fallback match on amended dates")
        self.target(a, i, "ok")
        self.add(
            "valid",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_valid(int(a.eff_fee)),
            style="free_text",
            boundaries=["fallback_amended_dates"],
        )

        # below_compliance boundaries
        for _ in range(3):
            a, i = self.take(checkbox_mechanic, "decisive notes override")
            n = len(a.eff_stores)
            high = min_complying(a.eff_threshold, n) - 1
            c = rng.randint(max(0, high - 1), high)
            self.target(a, i, "below", visited=n, complying=c, fail_recipes=["override_fail"] * (n - c))
            self.add(
                "below_compliance",
                [a],
                i,
                self.cite(a.eff_stores),
                self.amt_full(int(a.eff_fee), over=False),
                boundaries=["notes_decisive"],
            )
        a, i = self.take(any_slot, "rate just below threshold")
        n = len(a.eff_stores)
        self.target(a, i, "below", visited=n, complying=min_complying(a.eff_threshold, n) - 1)
        self.add(
            "below_compliance",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_full(int(a.eff_fee), False),
            boundaries=["rate_just_below"],
        )
        a, i = self.take(any_slot, "mechanic exactly half")
        self.target(a, i, "below", fail_recipes=["mech_half"])
        self.add(
            "below_compliance",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_full(int(a.eff_fee), False),
            boundaries=["mech_half"],
        )
        a, i = self.take(any_slot, "empty mechanic value")
        cell = self.target(a, i, "below")
        cell.fail_recipes = ["empty_fail"] * (cell.visited - cell.complying)
        self.add(
            "below_compliance",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_full(int(a.eff_fee), False),
            boundaries=["empty_value"],
        )
        a, i = self.take(lambda a, i: a.eff_fee <= 140000, "below compliance with amount over fee")
        self.target(a, i, "below")
        self.add(
            "below_compliance",
            [a],
            i,
            self.cite(a.eff_stores),
            int(int(a.eff_fee) * rng.uniform(1.1, 1.4)),
            boundaries=["below_amount_over_fee"],
        )
        a, i = self.take(any_slot, "disputable equal to the limit")
        self.target(a, i, "below")
        self.add(
            "below_compliance",
            [a],
            i,
            self.cite(a.eff_stores),
            self.limit,
            boundaries=["disputable_at_limit"],
        )

        # over_fee boundaries
        a, i = self.take(any_slot, "fee plus one")
        self.target(a, i, "ok")
        self.add("over_fee", [a], i, self.cite(a.eff_stores), int(a.eff_fee) + 1, boundaries=["fee_plus_one"])
        a, i = self.take(
            lambda a, i: int(a.eff_fee) * 0.6 >= self.limit + 1, "disputable one above the limit"
        )
        self.target(a, i, "ok")
        self.add(
            "over_fee",
            [a],
            i,
            self.cite(a.eff_stores),
            int(a.eff_fee) + self.limit + 1,
            boundaries=["disputable_above_limit"],
        )

        # insufficient evidence boundary
        a, i = self.take(any_slot, "one store below half")
        n = len(a.eff_stores)
        self.target(a, i, "insufficient", visited=(n - 1) // 2)
        self.add(
            "insufficient_evidence",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_valid(int(a.eff_fee)),
            boundaries=["insufficient_one_below_half"],
        )

    def fill(self, group: str, over_quota: int) -> None:
        total = self.cfg.planted[group]
        over_done = 0
        while self.count(group) < total:
            over = over_done < over_quota
            if group == "over_fee":
                pred: Callable[[Agreement, int], bool] = (
                    (lambda a, i: int(a.eff_fee) * 0.6 >= self.limit + 1) if over else (lambda a, i: True)
                )
            else:
                pred = (lambda a, i: a.eff_fee >= 190000) if over else (lambda a, i: True)
            a, i = self.take(pred, f"{group} (over limit: {over})")
            fee = int(a.eff_fee)
            if group == "below_compliance":
                self.target(a, i, "below").high_sales = self.rng.random() < 0.3
                amount = self.amt_full(fee, over)
            elif group == "over_fee":
                self.target(a, i, "ok")
                amount = self.amt_over_fee(fee, over)
            else:
                self.target(a, i, "insufficient")
                amount = self.amt_valid(fee)
            self.add(group, [a], i, self.cite(a.eff_stores), amount)
            over_done += 1 if over else 0

    def wrong_stores(self) -> None:
        rng = self.rng
        a, i = self.take(
            lambda a, i: a.cluster is not None and bool(a.removed_stores),
            "cluster agreement with changed stores",
        )
        extra = sorted(rng.sample(sorted(a.removed_stores), 1))
        self.add(
            "wrong_stores",
            [a],
            i,
            self.cite(a.eff_stores)[:3] + extra,
            self.amt_full(int(a.eff_fee), False),
            must_name=True,
            boundaries=["cluster_amended_stores"],
        )
        over_quota = self.cfg.over_limit.get("wrong_stores", 0)
        over_done = 0
        while self.count("wrong_stores") < self.cfg.planted["wrong_stores"]:
            over = over_done < over_quota
            a, i = self.take(
                (lambda a, i: a.eff_fee >= 190000) if over else (lambda a, i: True), "wrong stores"
            )
            outside = [s for s in self.mdm.stores_by_retailer[a.retailer_id] if s not in a.eff_stores]
            extra = rng.sample(outside, rng.randint(1, 2))
            self.add(
                "wrong_stores",
                [a],
                i,
                self.cite(a.eff_stores)[:4] + extra,
                self.amt_full(int(a.eff_fee), over),
                must_name=True,
            )
            over_done += 1 if over else 0

    def _outside_months(self, a: Agreement) -> list[int]:
        months = [
            i
            for i in range(len(self.window.months))
            if i not in a.months
            and (a.agreement_id, i) not in self.outside_used
            and all((s, i) not in self.tpm.grid for s in a.eff_stores)
        ]
        return sorted(months, key=lambda i: min(abs(i - a.eff_start), abs(i - a.eff_end)))

    def _take_outside(
        self, pred: Callable[[Agreement, list[int]], list[int]], what: str
    ) -> tuple[Agreement, int]:
        order = list(self.tpm.agreements)
        self.rng.shuffle(order)
        for a in order:
            candidates = pred(a, self._outside_months(a))
            if candidates:
                i = candidates[0] if self.rng.random() < 0.7 else self.rng.choice(candidates[:3])
                self.outside_used.add((a.agreement_id, i))
                return a, i
        raise PlanError(f"no free outside month for {what}")

    def outside_dates(self) -> None:
        a, i = self._take_outside(
            lambda a, ms: [m for m in ms if m in a.removed_months], "month removed by amendment"
        )
        self.add(
            "outside_dates",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_full(int(a.eff_fee), False),
            must_name=True,
            boundaries=["outside_after_amendment"],
        )
        a, i = self._take_outside(lambda a, ms: ms, "outside dates and below compliance")
        self.target(a, i, "outside_below")
        self.add(
            "outside_dates",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_full(int(a.eff_fee), False),
            must_name=True,
            boundaries=["outside_also_below"],
        )
        a, i = self._take_outside(lambda a, ms: ms, "original of a duplicate")
        self.add(
            "outside_dates",
            [a],
            i,
            self.cite(a.eff_stores),
            self.amt_full(int(a.eff_fee), False),
            must_name=True,
            boundaries=["outside_original_of_duplicate"],
        )
        over_quota = self.cfg.over_limit.get("outside_dates", 0)
        over_done = 0
        while self.count("outside_dates") < self.cfg.planted["outside_dates"]:
            over = over_done < over_quota
            a, i = self._take_outside(
                (lambda a, ms: ms if a.eff_fee >= 190000 else []) if over else (lambda a, ms: ms),
                "outside dates",
            )
            self.add(
                "outside_dates",
                [a],
                i,
                self.cite(a.eff_stores),
                self.amt_full(int(a.eff_fee), over),
                must_name=True,
            )
            over_done += 1 if over else 0

    def no_agreement(self) -> None:
        rng = self.rng
        retailers = sorted(self.mdm.stores_by_retailer)
        for style in NO_AGREEMENT_STYLES:
            for _ in range(200):
                r = rng.choice(retailers)
                i = rng.randrange(len(self.window.months))
                free = [s for s in self.mdm.stores_by_retailer[r] if (s, i) not in self.tpm.grid]
                if free:
                    break
            else:
                raise PlanError("no free store-month for a no_agreement deduction")
            cited = sorted(rng.sample(free, min(len(free), rng.randint(1, 3))))
            self.add("no_agreement", [], i, cited, rng.randint(30, 180) * 1000, retailer_id=r, style=style)

    def valid_fill(self) -> None:
        target = self.cfg.deductions - sum(self.cfg.planted.values())
        while self.count("valid") < target:
            a, i = self.take(lambda a, i: True, "valid deduction")
            self.target(a, i, "ok")
            self.add("valid", [a], i, self.cite(a.eff_stores), self.amt_valid(int(a.eff_fee)))

    def duplicates(self) -> None:
        rng = self.rng
        originals = [
            x for x in self.intents if x.group == "valid" and len(x.agreement_ids) == 1 and not x.boundaries
        ]
        rng.shuffle(originals)
        plan: list[tuple[Intent, str]] = []
        outside = next(x for x in self.intents if "outside_original_of_duplicate" in x.boundaries)
        plan.append((outside, "dup_of_outside"))
        plan.append((originals.pop(), "dup_same_date"))
        over_quota = self.cfg.over_limit.get("duplicate", 0)
        rich = [x for x in originals if self.by_id[x.agreement_ids[0]].eff_fee >= 210000][:over_quota]
        if len(rich) < over_quota:
            raise PlanError("too few high-fee originals for over-limit duplicates")
        for x in rich:
            originals.remove(x)
            plan.append((x, "over"))
        while len(plan) < self.cfg.planted["duplicate"]:
            plan.append((originals.pop(), ""))
        for orig, kind in plan:
            a = self.by_id[orig.agreement_ids[0]]
            fee = int(a.eff_fee)
            if kind == "over":
                amount = rng.randint(self.limit + 1, fee)
            elif rng.random() < 0.4:
                amount = int(orig.amount) if orig.amount <= self.limit else rng.randint(100000, self.limit)
            else:
                amount = self.amt_full(fee, over=False)
            cited = list(orig.cited) if rng.random() < 0.5 else self.cite(a.eff_stores)
            boundaries = {
                "dup_of_outside": ["duplicate_also_outside"],
                "dup_same_date": ["duplicate_same_date"],
            }
            self.add(
                "duplicate",
                [a],
                orig.month,
                cited,
                amount,
                must_name=True,
                duplicate_of=orig.key,
                same_date=kind == "dup_same_date",
                boundaries=boundaries.get(kind, []),
            )

    def styles(self) -> None:
        for x in self.intents:
            if x.style:
                continue
            options = NAMED_STYLES if x.must_name else ANY_STYLES
            x.style = self.rng.choices([s for s, _ in options], [w for _, w in options])[0]

    def check(self) -> None:
        for group, total in self.cfg.planted.items():
            if self.count(group) != total:
                raise PlanError(f"{group}: planned {self.count(group)}, need {total}")
        if len(self.intents) != self.cfg.deductions:
            raise PlanError(f"planned {len(self.intents)} deductions, need {self.cfg.deductions}")
        disputable = [x for x in self.intents if x.group in (*FULL_AMOUNT, "over_fee")]
        within = sum(1 for x in disputable if x.disputable <= self.limit)
        if within < self.cfg.min_within_limit_share * len(disputable):
            raise PlanError(f"only {within} of {len(disputable)} disputable deductions are within the limit")


def build_plan(cfg: GeneratorConfig, streams: Streams, mdm: MasterData, tpm: Tpm, window: Window) -> Plan:
    return Planner(cfg, streams, mdm, tpm, window).build()


def rng_for_tests(seed: int) -> random.Random:
    return random.Random(seed)
