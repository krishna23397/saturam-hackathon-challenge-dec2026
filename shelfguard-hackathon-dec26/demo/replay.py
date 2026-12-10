"""Accelerated business-event replay (spec 08 EI-R7).

Visits and deductions of one run are replayed in date order on a simulated clock. The state at a clock
date is recomputed from the run outputs filtered by `date <= clock`, so it is deterministic and nothing
is mutated. A store-month's compliance result is revealed only once its month has closed, because before
that the month's visits are incomplete.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from demo.views import Row, Tables, classify_store, dec, money


def _day(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def month_end(month: str) -> date:
    year, mon = (int(p) for p in month.split("-"))
    return date(year, mon, calendar.monthrange(year, mon)[1])


def _months(start: date, end: date) -> list[str]:
    out, (y, m) = [], (start.year, start.month)
    while (y, m) <= (end.year, end.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


@dataclass
class ReplayIndex:
    visits: list[tuple[date, str, str, str]] = field(default_factory=list)  # date, visit, store, month
    deductions: list[tuple[date, Row]] = field(default_factory=list)
    store_months: list[tuple[str, str, str, str]] = field(default_factory=list)  # aid, retailer, month, store
    verdicts: dict[tuple[str, str, str], str | None] = field(default_factory=dict)  # (aid, month, store)
    first: date | None = None
    last: date | None = None


def build_index(t: Tables) -> ReplayIndex:
    idx = ReplayIndex()
    for v in t.visits:
        seen_on = _day(v.get("date"))
        if seen_on is not None:
            idx.visits.append((seen_on, str(v.get("visit_id")), str(v.get("store_id")), str(v.get("month"))))
    idx.visits.sort()
    findings = {str(f["deduction_id"]): f for f in t.findings}
    for ded in t.deductions:
        day = _day(ded.get("date"))
        if day is None:
            continue
        f = findings.get(str(ded["deduction_id"]), {})
        event = {
            "deduction_id": ded["deduction_id"],
            "retailer_id": ded.get("retailer_id"),
            "amount": dec(ded.get("amount")),
            "route": f.get("route"),
            "finding": f.get("finding"),
        }
        idx.deductions.append((day, event))
    idx.deductions.sort(key=lambda x: (x[0], str(x[1]["deduction_id"])))
    for term in t.terms:
        start, end = _day(term.get("start_date")), _day(term.get("end_date"))
        if start is None or end is None:
            continue
        for month in _months(start, end):
            for store in sorted(set(term.get("store_ids") or [])):
                idx.store_months.append(
                    (str(term["agreement_id"]), str(term.get("retailer_id")), month, store)
                )
    for s in t.store_compliance:
        idx.verdicts[(str(s["agreement_id"]), str(s["month"]), str(s["store_id"]))] = classify_store(s)
    days = [v[0] for v in idx.visits] + [d[0] for d in idx.deductions]
    idx.first, idx.last = (min(days), max(days)) if days else (None, None)
    return idx


def state_at(idx: ReplayIndex, clock: date, recent: int = 15) -> Row:
    """Monitoring state at `clock` (inclusive). Cumulative counts never decrease as the clock moves on."""
    seen = {(store, month) for d, _, store, month in idx.visits if d <= clock}
    visits_so_far = sum(1 for d, *_ in idx.visits if d <= clock)
    current = f"{clock.year:04d}-{clock.month:02d}"
    kinds = {
        "cpg_monitoring_gap": 0,
        "stockout_unresolved": 0,
        "retailer_execution_gap": 0,
        "not_computable": 0,
    }
    open_unvisited = 0
    alerts: list[tuple[date, Row]] = []
    for aid, rid, month, store in idx.store_months:
        if month > current:
            continue
        closed = month_end(month) <= clock
        if not closed:
            open_unvisited += (store, month) not in seen  # still time to visit this month
            continue
        # no visited store row for a closed month means nobody visited: a CPG monitoring gap
        kind = idx.verdicts.get((aid, month, store), "cpg_monitoring_gap")
        if kind is None:
            continue
        kinds[kind] += 1
        alerts.append(
            (
                month_end(month),
                {"agreement_id": aid, "retailer_id": rid, "month": month, "store_id": store, "kind": kind},
            )
        )
    deds = [d for day, d in idx.deductions if day <= clock]
    routes: dict[str, int] = {}
    for d in deds:
        routes[str(d["route"])] = routes.get(str(d["route"]), 0) + 1
    alerts.sort(key=lambda a: (a[0], a[1]["agreement_id"], a[1]["store_id"]))
    return {
        "clock": clock.isoformat(),
        "first": idx.first.isoformat() if idx.first else None,
        "last": idx.last.isoformat() if idx.last else None,
        "visits_received": visits_so_far,
        "store_months_visited": len(seen),
        "open_unvisited_this_month": open_unvisited,
        "closed_month_gaps": kinds,
        "deductions_received": len(deds),
        "claimed_received_inr": money(sum((d["amount"] for d in deds), dec(0))),
        "deductions_by_final_route": dict(sorted(routes.items())),
        "recent_alerts": [a for _, a in alerts[-recent:]][::-1],
        "note": "Simulated clock over this run's events. Gap results appear when a month closes.",
    }


def step(clock: date, days: int) -> date:
    return clock + timedelta(days=days)
