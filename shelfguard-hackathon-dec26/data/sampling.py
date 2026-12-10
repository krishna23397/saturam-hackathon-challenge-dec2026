"""Random authoring terms for round-trip tests (shared by generator and spec 03 tests). Money is INR."""

from __future__ import annotations

import calendar
import datetime as dt
import random
from decimal import Decimal
from typing import Any

from data.render import AgreementTerms, AmendmentTerms, Mechanic

RETAILERS = ["MetroBasket", "Kaveri Mart", "Sahyadri Supermarkets", "UrbanCart", "Coastal Grocers"]
MECHANICS: list[Mechanic] = ["display", "shelf_placement", "price_cut"]


def month_start(year: int, month: int) -> dt.date:
    year += (month - 1) // 12
    return dt.date(year, (month - 1) % 12 + 1, 1)


def month_end(start: dt.date, months: int) -> dt.date:
    last = month_start(start.year, start.month + months - 1)
    return last.replace(day=calendar.monthrange(last.year, last.month)[1])


def money(rng: random.Random) -> Decimal:
    roll = rng.random()
    if roll < 0.6:
        return Decimal(rng.randrange(20, 600) * 1000)
    if roll < 0.9:
        return Decimal(rng.randrange(20000, 600000))
    return Decimal(f"{rng.randrange(20000, 600000)}.{rng.choice(['05', '25', '50', '75'])}")


def ids(rng: random.Random, prefix: str, width: int, low: int, high: int) -> tuple[str, ...]:
    count = rng.randint(low, high)
    return tuple(sorted(f"{prefix}{n:0{width}d}" for n in rng.sample(range(1, 400), count)))


def random_terms(rng: random.Random) -> AgreementTerms:
    retailer_id = f"R{rng.randint(1, 8):03d}"
    mechanic = rng.choice(MECHANICS)
    start = month_start(2026, rng.randint(1, 10))
    use_cluster = rng.random() < 0.4
    city = rng.choice(["BLR", "CHE", "MDU", "HYD"])
    zone = rng.choice(["East", "West", "Central"])
    return AgreementTerms(
        agreement_id=f"A{rng.randint(1, 999):03d}",
        retailer_id=retailer_id,
        retailer_name=rng.choice(RETAILERS),
        store_ids=() if use_cluster else ids(rng, "S", 4, 1, 30),
        cluster=f"{retailer_id}-{city}-{zone}" if use_cluster else None,
        product_ids=ids(rng, "P", 4, 1, 6),
        mechanic=mechanic,
        start=start,
        end=month_end(start, rng.randint(1, 6)),
        monthly_fee=money(rng),
        threshold_pct=Decimal(rng.choice(["60", "65", "70", "72.5", "75", "80", "85", "90", "100"])),
        agreed_share_pct=Decimal(rng.choice(["20", "25", "30", "32.5", "35", "40"]))
        if mechanic == "shelf_placement"
        else None,
        promo_code=f"NV-{retailer_id}-26-{rng.randint(1, 9999):04d}",
        signed_date=start - dt.timedelta(days=rng.randint(5, 40)),
    )


def random_amendment(rng: random.Random, base: AgreementTerms) -> AmendmentTerms:
    kinds = [k for k in ("dates", "stores", "fee", "threshold") if rng.random() < 0.45] or [
        rng.choice(["dates", "stores", "fee", "threshold"])
    ]
    fields: dict[str, Any] = {}
    if "dates" in kinds:
        start = month_start(base.start.year, base.start.month + rng.randint(-1, 1))
        fields["start"], fields["end"] = start, month_end(start, rng.randint(1, 7))
    if "stores" in kinds:
        if rng.random() < 0.3:
            fields["cluster"] = f"{base.retailer_id}-PUN-North"
        else:
            fields["store_ids"] = ids(rng, "S", 4, 1, 25)
    if "fee" in kinds:
        fields["monthly_fee"] = money(rng)
    if "threshold" in kinds:
        fields["threshold_pct"] = Decimal(rng.choice(["55", "60", "67.5", "70", "80"]))
    return AmendmentTerms(
        agreement_id=base.agreement_id,
        n=rng.randint(1, 4),
        issued_date=base.start + dt.timedelta(days=rng.randint(0, 60)),
        **fields,
    )
