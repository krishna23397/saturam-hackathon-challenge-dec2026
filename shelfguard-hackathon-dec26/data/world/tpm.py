"""TPM: promotion agreements, the store-month occupancy grid and amendments (spec 01 task 1.5, DF-R4).

Binding rules kept here (Statement 3 p2):
- agreement and amended dates start on the 1st and end on the last day of a month (month indexes);
- two agreements never cover the same store in the same month, after amendments (occupancy grid);
- an amendment replaces the terms it states; the highest-numbered amendment wins per term.
Fees are INR, whole rupees.
"""

from __future__ import annotations

import calendar
import datetime as dt
import math
import random
from dataclasses import dataclass, field
from decimal import Decimal
from typing import cast

from data.config import GeneratorConfig
from data.render import AmendmentTerms, Mechanic
from data.world.mdm import MasterData
from data.world.rng import PlanError, Streams

MECHANICS = ("display", "shelf_placement", "price_cut")
MECHANIC_WEIGHTS = (40, 30, 30)
THRESHOLDS = (60, 65, 70, 75, 80, 85, 90)
THRESHOLD_WEIGHTS = (3, 1, 1, 4, 4, 1, 1)
SHARES = (20, 25, 30, 35, 40, 45)


@dataclass(frozen=True)
class Window:
    months: tuple[dt.date, ...]  # first day of each month, oldest first
    as_of: dt.date

    def start(self, idx: int) -> dt.date:
        return self.months[idx]

    def end(self, idx: int) -> dt.date:
        first = self.months[idx]
        return first.replace(day=calendar.monthrange(first.year, first.month)[1])

    def index_of(self, day: dt.date) -> int | None:
        first = day.replace(day=1)
        return self.months.index(first) if first in self.months else None


def build_window(cfg: GeneratorConfig, streams: Streams) -> Window:
    rng = streams.get("window")
    year, month = (int(x) for x in rng.choice(cfg.as_of_months).split("-"))
    as_of = dt.date(year, month, calendar.monthrange(year, month)[1])
    months: list[dt.date] = []
    y, m = year, month
    for _ in range(cfg.window_months):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        months.append(dt.date(y, m, 1))
    return Window(tuple(reversed(months)), as_of)


@dataclass
class Agreement:
    agreement_id: str
    retailer_id: str
    cluster: str | None  # base stores stated as a cluster
    base_stores: frozenset[str]  # base stores (cluster expanded)
    product_ids: tuple[str, ...]
    mechanic: Mechanic
    start_idx: int
    end_idx: int
    fee: Decimal
    threshold: Decimal
    share: Decimal | None
    promo_code: str
    signed: dt.date
    amendments: list[AmendmentTerms] = field(default_factory=list)
    # effective terms (after amendments)
    eff_stores: frozenset[str] = frozenset()
    eff_cluster: str | None = None
    eff_start: int = 0
    eff_end: int = 0
    eff_fee: Decimal = Decimal(0)
    eff_threshold: Decimal = Decimal(0)
    added_months: set[int] = field(default_factory=set)
    removed_months: set[int] = field(default_factory=set)
    removed_stores: set[str] = field(default_factory=set)
    amended_terms: list[str] = field(default_factory=list)  # one entry per (amendment, term)

    @property
    def months(self) -> range:
        return range(self.eff_start, self.eff_end + 1)

    @property
    def amended(self) -> bool:
        return bool(self.amendments)


@dataclass
class Tpm:
    agreements: list[Agreement]
    grid: dict[tuple[str, int], str]  # (store, month idx) -> agreement id, effective terms

    @property
    def by_id(self) -> dict[str, Agreement]:
        return {a.agreement_id: a for a in self.agreements}


@dataclass(frozen=True)
class _Draft:
    retailer: str
    cluster: str | None
    stores: frozenset[str]
    products: tuple[str, ...]
    start: int
    end: int
    tiebreak: float


def _free(grid: dict[tuple[str, int], str], stores: frozenset[str] | set[str], months: range) -> bool:
    return all((s, i) not in grid for s in stores for i in months)


def _fee_for_tier(tier: str, rng: random.Random) -> Decimal:
    if tier == "large":
        return Decimal(rng.randrange(350, 451) * 1000)
    if tier == "high":
        return Decimal(rng.randrange(200, 301) * 1000)
    return Decimal(rng.randrange(25, 181) * 1000)


def build_tpm(cfg: GeneratorConfig, streams: Streams, mdm: MasterData, window: Window) -> Tpm:
    rng = streams.get("tpm")
    last = len(window.months) - 1
    retailer_ids = [r.retailer_id for r in mdm.retailers]
    weights = [len(mdm.stores_by_retailer[r]) for r in retailer_ids]
    clusters_by_retailer = {r: sorted(c for c in mdm.clusters if c.startswith(f"{r}-")) for r in retailer_ids}
    grid_tmp: dict[tuple[str, int], int] = {}
    drafts: list[_Draft] = []
    attempts = 0
    while len(drafts) < cfg.agreements_target and attempts < 40000:
        attempts += 1
        retailer = rng.choices(retailer_ids, weights)[0]
        cluster: str | None = None
        if rng.random() < 0.25:
            cluster = rng.choice(clusters_by_retailer[retailer])
            stores = frozenset(mdm.clusters[cluster])
            if len(stores) > 12:
                continue
        else:
            stores = frozenset(rng.sample(mdm.stores_by_retailer[retailer], rng.randint(3, 6)))
        duration = rng.randint(2, 7)
        start = rng.randint(0, last - duration + 1)
        months = range(start, start + duration)
        if any((s, i) in grid_tmp for s in stores for i in months):
            continue
        for s in stores:
            for i in months:
                grid_tmp[(s, i)] = len(drafts)
        category = rng.choice(sorted(mdm.products_by_category))
        pool = mdm.products_by_category[category]
        products = tuple(sorted(rng.sample(pool, min(len(pool), rng.randint(1, 4)))))
        drafts.append(_Draft(retailer, cluster, stores, products, start, start + duration - 1, rng.random()))
    if len(drafts) < 120:
        raise PlanError(f"only {len(drafts)} agreements could be placed without store-month overlap")

    order = sorted(
        range(len(drafts)), key=lambda k: (drafts[k].start, drafts[k].retailer, drafts[k].tiebreak)
    )
    position = {old: new for new, old in enumerate(order)}
    drafts = [drafts[k] for k in order]
    grid_tmp = {cell: position[k] for cell, k in grid_tmp.items()}
    n = len(drafts)
    tiers = ["large"] * round(0.12 * n) + ["high"] * round(0.18 * n)
    tiers += ["normal"] * (n - len(tiers))
    rng.shuffle(tiers)
    serials: dict[tuple[str, int], list[int]] = {}
    agreements: list[Agreement] = []
    for i, (d, tier) in enumerate(zip(drafts, tiers, strict=True), start=1):
        mechanic = cast(Mechanic, rng.choices(MECHANICS, MECHANIC_WEIGHTS)[0])
        start_date = window.start(d.start)
        yy = start_date.year % 100
        pool_key = (d.retailer, yy)
        if pool_key not in serials:
            serials[pool_key] = rng.sample(range(1, 10000), 400)
        a = Agreement(
            agreement_id=f"A{i:03d}",
            retailer_id=d.retailer,
            cluster=d.cluster,
            base_stores=d.stores,
            product_ids=d.products,
            mechanic=mechanic,
            start_idx=d.start,
            end_idx=d.end,
            fee=_fee_for_tier(tier, rng),
            threshold=Decimal(rng.choices(THRESHOLDS, THRESHOLD_WEIGHTS)[0]),
            share=Decimal(rng.choice(SHARES)) if mechanic == "shelf_placement" else None,
            promo_code=f"NV-{d.retailer}-{yy:02d}-{serials[pool_key].pop():04d}",
            signed=start_date - dt.timedelta(days=rng.randint(5, 40)),
        )
        a.eff_stores, a.eff_cluster = a.base_stores, a.cluster
        a.eff_start, a.eff_end, a.eff_fee, a.eff_threshold = a.start_idx, a.end_idx, a.fee, a.threshold
        agreements.append(a)
    grid = {cell: agreements[idx].agreement_id for cell, idx in grid_tmp.items()}
    tpm = Tpm(agreements, grid)
    _amend(cfg, tpm, mdm, window, streams.get("amendments"))
    _check_grid(tpm)
    return tpm


# ---------------------------------------------------------------- amendments


def _occupy(tpm: Tpm, a: Agreement, stores: frozenset[str] | set[str], months: range | list[int]) -> None:
    for s in stores:
        for i in months:
            tpm.grid[(s, i)] = a.agreement_id


def _release(tpm: Tpm, stores: frozenset[str] | set[str], months: range | list[int]) -> None:
    for s in stores:
        for i in months:
            tpm.grid.pop((s, i), None)


def _op(op: str, a: Agreement, tpm: Tpm, mdm: MasterData, window: Window, rng: random.Random) -> bool:
    """Apply one term change to the effective terms and the grid. False when it does not fit."""
    last = len(window.months) - 1
    if op == "extend":
        k = rng.choice([1, 2])
        new_end = min(last, a.eff_end + k)
        added = range(a.eff_end + 1, new_end + 1)
        if not added or not _free(tpm.grid, a.eff_stores, added):
            return False
        _occupy(tpm, a, a.eff_stores, added)
        a.added_months.update(added)
        a.eff_end = new_end
        a.amended_terms.append("dates")
        return True
    if op == "shorten":
        if a.eff_end - a.eff_start < 2:
            return False
        if rng.random() < 0.5:
            removed = [a.eff_end]
            a.eff_end -= 1
        else:
            removed = [a.eff_start]
            a.eff_start += 1
        _release(tpm, a.eff_stores, removed)
        a.removed_months.update(removed)
        a.amended_terms.append("dates")
        return True
    if op == "cluster_to_list":
        if a.eff_cluster is None or len(a.eff_stores) < 5:
            return False
        removed_stores = set(rng.sample(sorted(a.eff_stores), rng.randint(1, 2)))
        _release(tpm, removed_stores, a.months)
        a.eff_stores = frozenset(a.eff_stores - removed_stores)
        a.eff_cluster = None
        a.removed_stores |= removed_stores
        a.amended_terms.append("stores")
        return True
    if op == "stores_add":
        if a.eff_cluster is not None:
            return False
        candidates = [
            s
            for s in mdm.stores_by_retailer[a.retailer_id]
            if s not in a.eff_stores and _free(tpm.grid, {s}, a.months)
        ]
        if not candidates:
            return False
        added_stores = set(rng.sample(candidates, min(len(candidates), rng.randint(1, 2))))
        _occupy(tpm, a, added_stores, a.months)
        a.eff_stores = frozenset(a.eff_stores | added_stores)
        a.amended_terms.append("stores")
        return True
    if op == "stores_remove":
        if a.eff_cluster is not None or len(a.eff_stores) < 4:
            return False
        removed_store = rng.choice(sorted(a.eff_stores))
        _release(tpm, {removed_store}, a.months)
        a.eff_stores = frozenset(a.eff_stores - {removed_store})
        a.removed_stores.add(removed_store)
        a.amended_terms.append("stores")
        return True
    if op == "fee":
        new_fee = a.eff_fee
        while new_fee == a.eff_fee:
            new_fee = Decimal(max(25, round(int(a.eff_fee) * rng.uniform(0.8, 1.25) / 1000)) * 1000)
        a.eff_fee = new_fee
        a.amended_terms.append("fee")
        return True
    if op == "threshold":
        a.eff_threshold = Decimal(rng.choice([t for t in THRESHOLDS if Decimal(t) != a.eff_threshold]))
        a.amended_terms.append("threshold")
        return True
    raise ValueError(f"unknown amendment op {op!r}")


def _record(a: Agreement, ops: list[str], window: Window, rng: random.Random) -> None:
    """Write one amendment document's terms from the current effective terms."""
    changed = {"dates" if op in ("extend", "shorten") else op for op in ops}
    changed = {"stores" if c in ("cluster_to_list", "stores_add", "stores_remove") else c for c in changed}
    n = len(a.amendments) + 1
    earliest = a.signed + dt.timedelta(days=1)
    latest = min(window.end(a.eff_end), window.as_of)
    issued = earliest + dt.timedelta(days=rng.randint(0, max(0, (latest - earliest).days)))
    a.amendments.append(
        AmendmentTerms(
            agreement_id=a.agreement_id,
            n=n,
            issued_date=issued,
            start=window.start(a.eff_start) if "dates" in changed else None,
            end=window.end(a.eff_end) if "dates" in changed else None,
            store_ids=tuple(sorted(a.eff_stores)) if "stores" in changed else None,
            monthly_fee=a.eff_fee if "fee" in changed else None,
            threshold_pct=a.eff_threshold if "threshold" in changed else None,
        )
    )


# One entry per amended agreement: the amendments it receives, each a list of term ops. Every type appears
# at least twice, one agreement changes the same term twice, and one cluster agreement changes its stores.
AMENDMENT_PLAN: list[list[list[str]]] = [
    [["fee"], ["fee"]],
    [["fee"]],
    [["threshold"]],
    [["threshold"]],
    [["extend"]],
    [["extend"]],
    [["shorten"]],
    [["shorten"]],
    [["cluster_to_list"]],
    [["cluster_to_list"]],
    [["stores_add"]],
    [["stores_remove"]],
    [["fee", "threshold"]],
    [["extend", "fee"]],
    [["stores_add", "threshold"], ["fee"]],
]
EXTRA_OPS = ["fee", "threshold", "extend", "shorten", "stores_add"]


def _amend(cfg: GeneratorConfig, tpm: Tpm, mdm: MasterData, window: Window, rng: random.Random) -> None:
    plan = list(AMENDMENT_PLAN)
    target = max(len(plan), math.ceil(cfg.amended_share * len(tpm.agreements)))
    while len(plan) < target:
        plan.append([[rng.choice(EXTRA_OPS)]])
    order = list(tpm.agreements)
    rng.shuffle(order)
    used: set[str] = set()
    for amendments in plan:
        done = False
        for a in order:
            if a.agreement_id in used:
                continue
            snapshot = _snapshot(a, tpm)
            ok = True
            for ops in amendments:
                if not all(_op(op, a, tpm, mdm, window, rng) for op in ops):
                    ok = False
                    break
                _record(a, ops, window, rng)
            if ok:
                used.add(a.agreement_id)
                done = True
                break
            _restore(a, tpm, snapshot)
        if not done:
            raise PlanError(f"no agreement can take amendments {amendments}")


@dataclass(frozen=True)
class _Snapshot:
    stores: frozenset[str]
    cluster: str | None
    start: int
    end: int
    fee: Decimal
    threshold: Decimal
    added: frozenset[int]
    removed: frozenset[int]
    removed_stores: frozenset[str]
    terms: tuple[str, ...]
    amendments: tuple[AmendmentTerms, ...]
    cells: dict[tuple[str, int], str]


def _snapshot(a: Agreement, tpm: Tpm) -> _Snapshot:
    return _Snapshot(
        a.eff_stores,
        a.eff_cluster,
        a.eff_start,
        a.eff_end,
        a.eff_fee,
        a.eff_threshold,
        frozenset(a.added_months),
        frozenset(a.removed_months),
        frozenset(a.removed_stores),
        tuple(a.amended_terms),
        tuple(a.amendments),
        {cell: aid for cell, aid in tpm.grid.items() if aid == a.agreement_id},
    )


def _restore(a: Agreement, tpm: Tpm, snap: _Snapshot) -> None:
    for cell in [c for c, aid in tpm.grid.items() if aid == a.agreement_id]:
        del tpm.grid[cell]
    a.eff_stores, a.eff_cluster = snap.stores, snap.cluster
    a.eff_start, a.eff_end, a.eff_fee, a.eff_threshold = snap.start, snap.end, snap.fee, snap.threshold
    a.added_months, a.removed_months = set(snap.added), set(snap.removed)
    a.removed_stores, a.amended_terms = set(snap.removed_stores), list(snap.terms)
    a.amendments = list(snap.amendments)
    tpm.grid.update(snap.cells)


def _check_grid(tpm: Tpm) -> None:
    """Every effective (store, month) belongs to exactly one agreement, and the grid matches the terms."""
    seen: dict[tuple[str, int], str] = {}
    for a in tpm.agreements:
        for s in a.eff_stores:
            for i in a.months:
                if (s, i) in seen:
                    raise PlanError(f"store {s} month {i} in {seen[(s, i)]} and {a.agreement_id}")
                seen[(s, i)] = a.agreement_id
    if seen != tpm.grid:
        raise PlanError("occupancy grid does not match the effective terms")
