"""Dispute management events (spec 01 task 1.14, DF-R8). Optional, off by default.

These events are derived from the answer key, so they are truth-bearing: they live only in the raw folder
and are never an input to the system. Settlement amounts are explicit synthetic events, never a claim of
real recovery. Money is INR.
"""

from __future__ import annotations

import datetime as dt
import random
from typing import Any


def dispute_events(
    key: dict[str, Any], deduction_dates: dict[str, dt.date], as_of: dt.date, rng: random.Random
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in key["records"]["deductions"]:
        if record["finding"] not in ("invalid", "partial"):
            continue
        did = record["deduction_id"]
        day = deduction_dates[did]
        steps = [("opened", 2), ("evidence_requested", 5), ("retailer_response", 12)]
        for name, lag in steps:
            day = day + dt.timedelta(days=lag + rng.randint(0, 3))
            if day > as_of:
                break
            events.append({"event": name, "deduction_id": did, "event_time": day.isoformat()})
        else:
            day = day + dt.timedelta(days=rng.randint(3, 15))
            if day <= as_of:
                outcome = rng.choices(["accepted", "rejected", "partially_settled"], [6, 2, 2])[0]
                share = {"accepted": 1.0, "rejected": 0.0, "partially_settled": rng.uniform(0.3, 0.8)}[
                    outcome
                ]
                events.append(
                    {
                        "event": outcome,
                        "deduction_id": did,
                        "event_time": day.isoformat(),
                        "synthetic_settlement_inr": int(float(record["disputable_amount"]) * share),
                    }
                )
    return events


def labelling_sample(key: dict[str, Any], rng: random.Random, size: int = 100) -> list[str]:
    """A stratified blind-labelling sample: ids only, at least 3 per finding, the rest proportional."""
    by_finding: dict[str, list[str]] = {}
    for record in key["records"]["deductions"]:
        by_finding.setdefault(record["finding"], []).append(record["deduction_id"])
    total = sum(len(v) for v in by_finding.values())
    picked: list[str] = []
    for _finding, ids in sorted(by_finding.items()):
        share = max(3, round(size * len(ids) / total))
        picked += rng.sample(sorted(ids), min(len(ids), share))
    rng.shuffle(picked)
    if len(picked) > size:
        picked = picked[:size]
    return sorted(picked)
