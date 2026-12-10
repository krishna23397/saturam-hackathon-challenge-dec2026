"""Field visit application: visits and rep notes (spec 01 task 1.7, DF-R6, design D1-4 and D1-5).

For every (agreement, month) a deduction is judged on, the visits are planted store by store so the
store complies or fails exactly as the plan says (Statement 3 p2: a store complies only if more than half of
its visits show the mechanic and no more than half show out_of_stock). Other store-months get ordinary
background visits. `out_of_stock` is always true or false. Ambiguous notes never sit on a true checkbox, and
a negative note sits on a true checkbox only where the plan wants a contradiction.
"""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass, field
from decimal import Decimal

from data.config import GeneratorConfig
from data.notes import NotePools, load_note_pools, vary
from data.world.mdm import MasterData
from data.world.plan import Plan
from data.world.rng import PlanError, Streams
from data.world.tpm import Agreement, Tpm, Window


@dataclass(frozen=True)
class Spec:
    """One planted visit: mode of the mechanic field, stock, and whether a note overrides a true box."""

    mode: str  # true | false | empty | share_eq
    oos: bool = False
    override: bool = False

    @property
    def shown(self) -> bool:
        return self.mode in ("true", "share_eq") and not self.override


@dataclass
class VisitRow:
    store_id: str
    day: dt.date
    display_present: bool | None
    shelf_share_pct: Decimal | None
    promo_price_seen: bool | None
    out_of_stock: bool
    note: str | None
    language: str
    category: str
    rep_id: str
    observed: dt.datetime
    ingest: dt.datetime
    origin: str  # planted:<agreement>:<recipe> or background
    visit_id: str = ""


@dataclass
class FieldData:
    visits: list[VisitRow]
    store_status: dict[tuple[str, int], bool]  # planted (store, month): complies?
    evaluated: set[tuple[str, int]] = field(default_factory=set)
    recipe_stores: dict[str, list[tuple[str, int]]] = field(default_factory=dict)


def complies(specs: list[Spec]) -> bool:
    n = len(specs)
    shown = sum(1 for s in specs if s.shown)
    oos = sum(1 for s in specs if s.oos)
    return 2 * shown > n and 2 * oos <= n


def pass_specs(rng: random.Random, recipe: str) -> list[Spec]:
    if recipe == "oos_half":
        return [Spec("true", oos=True), Spec("true")]
    if recipe == "share_equal":
        return [Spec("share_eq") for _ in range(rng.randint(1, 2))]
    if recipe == "override_soft":
        specs = [Spec("true", override=True), Spec("true"), Spec("true")]
        rng.shuffle(specs)
        return specs
    n = rng.choice([1, 2, 2, 3, 3])
    specs = [Spec("true") for _ in range(n)]
    if n == 3 and rng.random() < 0.25:
        specs[0] = Spec(rng.choice(["false", "empty"]))
    if n >= 2 and rng.random() < 0.15:
        specs[-1] = Spec(specs[-1].mode, oos=True)
    rng.shuffle(specs)
    return specs


def fail_specs(rng: random.Random, recipe: str) -> list[Spec]:
    if recipe == "mech_half":
        return [Spec("true"), Spec("false")]
    if recipe == "override_fail":
        n = rng.choice([1, 2, 3])
        k = {1: 1, 2: rng.choice([1, 2]), 3: rng.choice([2, 3])}[n]
        specs = [Spec("true", override=True) for _ in range(k)] + [Spec("true") for _ in range(n - k)]
        rng.shuffle(specs)
        return specs
    if recipe == "empty_fail":
        return [Spec("empty") for _ in range(rng.randint(1, 2))]
    n = rng.choice([1, 2, 3])
    if rng.random() < 0.75:
        shown = 0 if n == 1 else rng.randint(0, 1)
        specs = [Spec("true") for _ in range(shown)]
        specs += [Spec("empty" if rng.random() < 0.25 else "false") for _ in range(n - shown)]
    else:
        oos = {1: 1, 2: 2, 3: rng.choice([2, 3])}[n]
        specs = [Spec("true", oos=True) for _ in range(oos)] + [Spec("true") for _ in range(n - oos)]
    rng.shuffle(specs)
    return specs


class FieldSim:
    def __init__(self, cfg: GeneratorConfig, streams: Streams, mdm: MasterData, tpm: Tpm, window: Window):
        self.cfg = cfg
        self.rng = streams.get("field")
        self.notes_rng = streams.get("notes")
        self.mdm = mdm
        self.tpm = tpm
        self.window = window
        self.pools: NotePools = load_note_pools()
        self.langs = list(cfg.notes_mix)
        self.weights = [cfg.notes_mix[x] for x in self.langs]
        self.decisive = [x for x in self.langs if x in cfg.decisive_notes_languages]
        self.reps = {
            r.retailer_id: [f"REP-{r.retailer_id}-{k:02d}" for k in range(1, 7)] for r in mdm.retailers
        }
        self.visits: list[VisitRow] = []

    def days(self, i: int) -> list[dt.date]:
        first = self.window.start(i)
        last = min(self.window.end(i), self.window.as_of)
        return [first + dt.timedelta(days=d) for d in range((last - first).days + 1)]

    def language(self, decisive: bool) -> str:
        if decisive:
            weights = [self.cfg.notes_mix[x] for x in self.decisive]
            return self.notes_rng.choices(self.decisive, weights)[0]
        return self.notes_rng.choices(self.langs, self.weights)[0]

    def note(
        self, mechanic: str | None, display: bool | None, promo: bool | None, spec: Spec
    ) -> tuple[str | None, str, str]:
        rng = self.notes_rng
        if spec.override:
            category = "negative_display" if mechanic == "display" else "negative_price"
            lang = self.language(decisive=True)
            return vary(rng.choice(self.pools.options(lang, category)), rng), lang, category
        if rng.random() < self.cfg.notes_missing_share:
            return None, "", ""
        options: list[tuple[str, float]] = [("unrelated", 3)]
        if mechanic is not None and spec.shown:
            options.append(("positive", 4))
        if spec.oos:
            options.append(("stock", 6))
        if display is not True and promo is not True:
            options.append(("ambiguous", 1))
        if display is not True:
            options.append(("negative_display", 4 if mechanic == "display" and not spec.shown else 0.5))
        if promo is not True:
            options.append(("negative_price", 4 if mechanic == "price_cut" and not spec.shown else 0.5))
        category = rng.choices([c for c, _ in options], [w for _, w in options])[0]
        lang = self.language(decisive=False)
        return vary(rng.choice(self.pools.options(lang, category)), rng), lang, category

    def make_visit(
        self, store: str, day: dt.date, mechanic: str | None, share: Decimal | None, spec: Spec, origin: str
    ) -> VisitRow:
        rng = self.rng
        flag = {"true": True, "false": False, "empty": None, "share_eq": True}[spec.mode]

        def other() -> bool | None:
            return rng.choices([True, False, None], [2, 5, 3])[0]

        display, promo = other(), other()
        share_value: Decimal | None = Decimal(f"{rng.uniform(5, 60):.1f}") if rng.random() < 0.7 else None
        if mechanic == "display":
            display = flag
        elif mechanic == "price_cut":
            promo = flag
        elif mechanic == "shelf_placement":
            if share is None:
                raise PlanError("shelf_placement agreement without an agreed share")
            if spec.mode == "share_eq":
                share_value = share
            elif spec.mode == "true":
                share_value = min(Decimal(100), share + Decimal(f"{rng.uniform(0.5, 20):.1f}"))
            elif spec.mode == "false":
                share_value = max(Decimal(0), share - Decimal(f"{rng.uniform(0.5, 15):.1f}"))
            else:
                share_value = None
        if spec.override and mechanic not in ("display", "price_cut"):
            raise PlanError("notes can only override a display or price checkbox")
        note, lang, category = self.note(mechanic, display, promo, spec)
        observed = dt.datetime.combine(day, dt.time(rng.randint(9, 19), rng.randint(0, 59)))
        delay = dt.timedelta(minutes=rng.randint(5, 240))
        if rng.random() < 0.06:
            delay += dt.timedelta(days=rng.randint(1, 4))
        ingest = min(observed + delay, dt.datetime.combine(self.window.as_of, dt.time(23, 59)))
        retailer = self.mdm.store_retailer[store]
        return VisitRow(
            store_id=store,
            day=day,
            display_present=display,
            shelf_share_pct=share_value,
            promo_price_seen=promo,
            out_of_stock=spec.oos,
            note=note,
            language=lang,
            category=category,
            rep_id=rng.choice(self.reps[retailer]),
            observed=observed,
            ingest=ingest,
            origin=origin,
        )

    def plant_store(self, a: Agreement, i: int, store: str, specs: list[Spec], origin: str) -> None:
        days = sorted(self.rng.sample(self.days(i), len(specs)))
        for day, spec in zip(days, specs, strict=True):
            self.visits.append(self.make_visit(store, day, a.mechanic, a.share, spec, origin))

    def build(self, plan: Plan) -> FieldData:
        rng = self.rng
        status: dict[tuple[str, int], bool] = {}
        evaluated: set[tuple[str, int]] = set()
        recipe_stores: dict[str, list[tuple[str, int]]] = {}
        by_id = self.tpm.by_id
        for (aid, i), cell in sorted(plan.targets.items()):
            a = by_id[aid]
            stores = sorted(a.eff_stores)
            evaluated.update((s, i) for s in stores)
            visited = rng.sample(stores, cell.visited)
            passing = set(rng.sample(visited, cell.complying))
            pass_recipes, fail_recipes = list(cell.pass_recipes), list(cell.fail_recipes)
            for store in sorted(visited):
                ok = store in passing
                recipe = (
                    (pass_recipes.pop() if pass_recipes else "")
                    if ok
                    else (fail_recipes.pop() if fail_recipes else "")
                )
                specs = pass_specs(rng, recipe) if ok else fail_specs(rng, recipe)
                if complies(specs) != ok:
                    raise PlanError(f"visit recipe {recipe or 'generic'} gave the wrong store result")
                self.plant_store(a, i, store, specs, f"planted:{aid}:{recipe or 'generic'}")
                status[(store, i)] = ok
                if recipe:
                    recipe_stores.setdefault(recipe, []).append((store, i))
        self.background(evaluated)
        return FieldData(self.visits, status, evaluated, recipe_stores)

    def background(self, evaluated: set[tuple[str, int]]) -> None:
        rng = self.rng
        cells = [
            (s.store_id, i)
            for s in self.mdm.stores
            for i in range(len(self.window.months))
            if (s.store_id, i) not in evaluated
        ]
        rng.shuffle(cells)
        by_id = self.tpm.by_id
        wanted = self.cfg.background_cells
        for n, (store, i) in enumerate(cells):
            if n >= wanted and len(self.visits) >= self.cfg.visits_min:
                break
            owner = self.tpm.grid.get((store, i))
            days = sorted(rng.sample(self.days(i), rng.randint(1, 2)))
            for day in days:
                if owner is not None:
                    a = by_id[owner]
                    spec = rng.choice(pass_specs(rng, ""))
                    spec = Spec(spec.mode, oos=False)
                    self.visits.append(self.make_visit(store, day, a.mechanic, a.share, spec, "background"))
                else:
                    spec = Spec("true" if rng.random() < 0.2 else "false", oos=rng.random() < 0.08)
                    self.visits.append(self.make_visit(store, day, None, None, spec, "background"))
        if len(self.visits) < self.cfg.visits_min:
            raise PlanError(f"only {len(self.visits)} visits; need {self.cfg.visits_min}")

    def assign_ids(self) -> None:
        rng = self.rng
        keyed = sorted(self.visits, key=lambda v: (v.day, v.store_id, v.observed, rng.random()))
        for n, v in enumerate(keyed, start=1):
            v.visit_id = f"V{n:05d}"
        self.visits = keyed


def build_field(
    cfg: GeneratorConfig, streams: Streams, mdm: MasterData, tpm: Tpm, window: Window, plan: Plan
) -> FieldData:
    sim = FieldSim(cfg, streams, mdm, tpm, window)
    data = sim.build(plan)
    sim.assign_ids()
    data.visits = sim.visits
    return data
