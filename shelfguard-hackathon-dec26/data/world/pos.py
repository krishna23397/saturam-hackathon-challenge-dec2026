"""Retail POS: daily sales aggregated to the prescribed weekly table (spec 01 task 1.8, DF-R7).

Grain: every store x product in the store's assortment x Monday week, from at least 8 weeks before the
window to the last full week on or before as_of (SCHEMA.md P13). Daily units have baseline demand, weekday
seasonality, uplift for compliant promotions (weak uplift otherwise, except some "high sales despite low
compliance" cells), dips after out-of-stock visits and a post-promotion decline. Prices are INR held in
paise. Weekly price = units-weighted average daily price, rounded half up; shelf price when no units sold
(SCHEMA.md P12). Sales never decide a finding.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from data.config import GeneratorConfig
from data.world.field import FieldData
from data.world.mdm import MasterData
from data.world.plan import Plan
from data.world.rng import Streams
from data.world.tpm import Tpm, Window

WEEKDAY = (0.9, 0.85, 0.9, 0.95, 1.1, 1.25, 1.2)  # Monday..Sunday


@dataclass
class PosData:
    weekly: list[tuple[dt.date, str, str, int, int]]  # week, store, product, units, price (paise)
    daily: list[tuple[dt.date, str, str, int, int]]  # day, store, product, units, price (paise)
    weeks: list[dt.date]


def weekly_price(units: int, revenue_paise: int, shelf_paise: int) -> int:
    """Units-weighted average price in paise, rounded half up; the shelf price for a zero-unit week."""
    if units == 0:
        return shelf_paise
    return (2 * revenue_paise + units) // (2 * units)


def sales_weeks(cfg: GeneratorConfig, window: Window) -> list[dt.date]:
    first = window.months[0] - dt.timedelta(weeks=cfg.baseline_weeks)
    first -= dt.timedelta(days=first.weekday())
    weeks: list[dt.date] = []
    week = first
    while week + dt.timedelta(days=6) <= window.as_of:
        weeks.append(week)
        week += dt.timedelta(weeks=1)
    return weeks


def build_pos(
    cfg: GeneratorConfig,
    streams: Streams,
    mdm: MasterData,
    tpm: Tpm,
    window: Window,
    plan: Plan,
    field: FieldData,
) -> PosData:
    rng = streams.get("pos")
    weeks = sales_weeks(cfg, window)
    products = mdm.product_by_id

    # Every agreement's products are carried by every store it covers (base or amended).
    # Sets are always iterated sorted: string hashing differs per process, so set order would make the
    # random draws (and the files) differ between runs of the same seed.
    for a in tpm.agreements:
        for s in sorted(a.base_stores | a.eff_stores):
            mdm.assortments[s].update(a.product_ids)

    high_sales = {(cell.agreement_id, cell.month) for cell in plan.targets.values() if cell.high_sales}
    shelf_factor = {s.store_id: rng.uniform(0.95, 1.02) for s in mdm.stores}
    promo: dict[
        tuple[str, str], dict[int, tuple[float, bool]]
    ] = {}  # (store, product) -> month -> (uplift, price cut)
    decline: dict[tuple[str, str], tuple[dt.date, dt.date]] = {}
    for a in tpm.agreements:
        after_end = window.end(a.eff_end) + dt.timedelta(days=1)
        for s in sorted(a.eff_stores):
            for p in a.product_ids:
                months = promo.setdefault((s, p), {})
                for i in a.months:
                    ok = field.store_status.get((s, i), True)
                    strong = ok or (a.agreement_id, i) in high_sales
                    uplift = rng.uniform(1.35, 1.8) if strong else rng.uniform(1.0, 1.12)
                    months[i] = (uplift, a.mechanic == "price_cut" and ok)
                decline[(s, p)] = (after_end, after_end + dt.timedelta(days=13))
    discount = {key: rng.uniform(0.10, 0.20) for key in promo}
    dips: dict[str, set[dt.date]] = {}
    for v in field.visits:
        if v.out_of_stock:
            dips.setdefault(v.store_id, set()).update(v.day + dt.timedelta(days=k) for k in range(3))

    days: list[tuple[dt.date, float, int | None]] = []
    for week in weeks:
        for k in range(7):
            day = week + dt.timedelta(days=k)
            days.append((day, WEEKDAY[k], window.index_of(day)))
    promo_weeks: dict[tuple[str, str], set[dt.date]] = {}
    if cfg.pos_daily_raw == "promoted_only":
        for a in tpm.agreements:
            lo = window.start(a.eff_start) - dt.timedelta(weeks=4)
            hi = window.end(a.eff_end) + dt.timedelta(weeks=4)
            span = {w for w in weeks if lo <= w <= hi}
            for s in sorted(a.eff_stores):
                for p in a.product_ids:
                    promo_weeks.setdefault((s, p), set()).update(span)

    weekly: list[tuple[dt.date, str, str, int, int]] = []
    daily: list[tuple[dt.date, str, str, int, int]] = []
    gauss = rng.gauss
    for store in mdm.stores:
        s = store.store_id
        store_dips = dips.get(s, set())
        for p in sorted(mdm.assortments[s]):
            product = products[p]
            shelf = int(round(float(product.list_price) * 100 * shelf_factor[s]))
            base = product.demand * rng.uniform(0.6, 1.4)
            months = promo.get((s, p), {})
            cut_price = int(round(shelf * (1 - discount.get((s, p), 0.0))))
            post = decline.get((s, p))
            keep_daily = promo_weeks.get((s, p), set())
            for w, week in enumerate(weeks):
                units_sum = 0
                revenue = 0
                record = week in keep_daily
                for day, weekday, idx in days[7 * w : 7 * w + 7]:
                    mu = base * weekday
                    price = shelf
                    if idx is not None and idx in months:
                        uplift, cut = months[idx]
                        mu *= uplift
                        if cut:
                            price = cut_price
                        if day in store_dips:
                            mu *= 0.3
                    elif post is not None and post[0] <= day <= post[1]:
                        mu *= 0.9
                    units = int(max(0.0, mu + (mu**0.5) * gauss(0.0, 1.0)) + 0.5)
                    units_sum += units
                    revenue += units * price
                    if record:
                        daily.append((day, s, p, units, price))
                weekly.append((week, s, p, units_sum, weekly_price(units_sum, revenue, shelf)))
    weekly.sort(key=lambda r: (r[0], r[1], r[2]))
    daily.sort(key=lambda r: (r[0], r[1], r[2]))
    return PosData(weekly, daily, weeks)
