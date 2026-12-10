"""`make fixtures`: robustness fixtures with expected outcomes (spec 01 task 1.13, DF-R16, DF-R19.3).

Written to data/fixtures/robustness/, never into a `make data` folder:
- malformed/: agreement documents with one mandatory term missing, repeated or contradictory, each with the
  expected ParseError (no term is ever guessed);
- amendments_1_to_10/: one agreement with ten fee amendments, to prove amendments are applied in numeric
  order (`_amend_10` after `_amend_9`, not after `_amend_1`); the effective fee must be amendment 10's.
All money is INR.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

OUT = Path(__file__).parent / "fixtures" / "robustness"

BASE = (
    "# Promotion agreement A900\n\n"
    "Retailer: MetroBasket (R001).\n"
    "Stores: S0001, S0002, S0003.\n"
    "Products: P0001.\n"
    "Mechanic: secondary display at the end-cap.\n"
    "Promotion period: 1 August 2026 to 31 October 2026.\n"
    "Monthly fee: INR 1,00,000.\n"
    "Compliance threshold: 75%.\n"
    "Promo code: NV-R001-26-0900.\n"
    "Signed on 10 July 2026.\n"
)

# name -> (text change (old, new), expected ParseError message fragment)
MALFORMED: dict[str, tuple[tuple[str, str], str]] = {
    "missing_fee": (("Monthly fee: INR 1,00,000.\n", ""), "monthly fee: not stated"),
    "missing_threshold": (("Compliance threshold: 75%.\n", ""), "compliance threshold: not stated"),
    "missing_promo_code": (("Promo code: NV-R001-26-0900.\n", ""), "promo code: not stated"),
    "missing_period": (("Promotion period: 1 August 2026 to 31 October 2026.\n", ""), "period: not stated"),
    "missing_stores": (("Stores: S0001, S0002, S0003.\n", ""), "stores: not stated"),
    "missing_products": (("Products: P0001.\n", ""), "products: not stated"),
    "missing_mechanic": (("Mechanic: secondary display at the end-cap.\n", ""), "mechanic"),
    "missing_retailer": (("Retailer: MetroBasket (R001).\n", ""), "retailer: not stated"),
    "two_fees": (("Monthly fee: INR 1,00,000.\n", "Monthly fee: INR 1,00,000 or Rs. 90000.\n"), "several"),
    "cluster_and_list": (
        ("Stores: S0001, S0002, S0003.\n", "Stores: S0001 and cluster R001-BLR-East.\n"),
        "both",
    ),
    "two_mechanics": (
        ("Mechanic: secondary display at the end-cap.\n", "Mechanic: end-cap display and price cut.\n"),
        "mechanic",
    ),
    "end_before_start": (("31 October 2026", "31 July 2026"), "before start"),
    "impossible_date": (("31 October 2026", "31 February 2026"), "impossible date"),
    "threshold_over_100": (
        ("Compliance threshold: 75%.\n", "Compliance threshold: 175%.\n"),
        "between 0 and 100",
    ),
    "shelf_without_share": (
        ("Mechanic: secondary display at the end-cap.\n", "Mechanic: shelf placement at eye level.\n"),
        "agreed shelf share",
    ),
    "unlabelled_percentage": (
        ("Compliance threshold: 75%.\n", "Compliance threshold: 75%.\nBonus: 5%.\n"),
        "neither",
    ),
}

AMENDMENT_FEES = [110000, 120000, 130000, 140000, 150000, 160000, 170000, 180000, 190000, 95000]


def build(out: Path = OUT) -> Path:
    if out.exists():
        shutil.rmtree(out)
    malformed = out / "malformed"
    malformed.mkdir(parents=True)
    expected: dict[str, dict[str, str]] = {}
    for name, ((old, new), message) in MALFORMED.items():
        if old not in BASE:
            raise ValueError(f"fixture {name}: {old!r} is not in the base text")
        (malformed / f"{name}.md").write_text(BASE.replace(old, new), encoding="utf-8")
        expected[name] = {"outcome": "ParseError", "match": message}
    (malformed / "expected.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")

    ten = out / "amendments_1_to_10"
    (ten / "agreements").mkdir(parents=True)
    (ten / "agreements" / "A900.md").write_text(BASE, encoding="utf-8")
    for n, fee in enumerate(AMENDMENT_FEES, start=1):
        text = (
            f"# Amendment {n} to agreement A900\n\n"
            f"New monthly fee: Rs. {fee}.\nIssued on 2026-07-{10 + n:02d}.\n"
        )
        (ten / "agreements" / f"A900_amend_{n}.md").write_text(text, encoding="utf-8")
    (ten / "expected.json").write_text(
        json.dumps({"A900": {"monthly_fee": AMENDMENT_FEES[-1], "amendments": len(AMENDMENT_FEES)}}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return out


def main() -> int:
    out = build()
    print(f"robustness fixtures written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
