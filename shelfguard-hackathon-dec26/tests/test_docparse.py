"""Render and parse-back tests for agreement documents (spec 01 task 1.3, DF-R4.6-4.7, DF-R13.4)."""

from __future__ import annotations

import calendar
import datetime as dt
import random
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from data.docparse import (
    ParseError,
    find_dates,
    find_money,
    find_percents,
    parse_agreement,
    parse_amendment,
    parse_document,
)
from data.render import (
    AgreementTerms,
    AmendmentTerms,
    Mechanic,
    fmt_date,
    fmt_money,
    fmt_month,
    fmt_percent,
    load_pools,
    render_agreement,
    render_amendment,
)

RETAILERS = ["MetroBasket", "Kaveri Mart", "Sahyadri Supermarkets", "UrbanCart", "Coastal Grocers"]
MECHANICS: list[Mechanic] = ["display", "shelf_placement", "price_cut"]
ROUND_TRIPS = 500


def _month_start(year: int, month: int) -> dt.date:
    year += (month - 1) // 12
    return dt.date(year, (month - 1) % 12 + 1, 1)


def _month_end(start: dt.date, months: int) -> dt.date:
    last = _month_start(start.year, start.month + months - 1)
    return last.replace(day=calendar.monthrange(last.year, last.month)[1])


def _money(rng: random.Random) -> Decimal:
    roll = rng.random()
    if roll < 0.6:
        return Decimal(rng.randrange(20, 600) * 1000)
    if roll < 0.9:
        return Decimal(rng.randrange(20000, 600000))
    return Decimal(f"{rng.randrange(20000, 600000)}.{rng.choice(['05', '25', '50', '75'])}")


def _ids(rng: random.Random, prefix: str, width: int, low: int, high: int) -> tuple[str, ...]:
    count = rng.randint(low, high)
    return tuple(sorted(f"{prefix}{n:0{width}d}" for n in rng.sample(range(1, 400), count)))


def random_terms(rng: random.Random) -> AgreementTerms:
    r = rng.randint(1, 8)
    retailer_id = f"R{r:03d}"
    mechanic = rng.choice(MECHANICS)
    start = _month_start(2026, rng.randint(1, 10))
    use_cluster = rng.random() < 0.4
    city = rng.choice(["BLR", "CHE", "MDU", "HYD"])
    zone = rng.choice(["East", "West", "Central"])
    return AgreementTerms(
        agreement_id=f"A{rng.randint(1, 999):03d}",
        retailer_id=retailer_id,
        retailer_name=rng.choice(RETAILERS),
        store_ids=() if use_cluster else _ids(rng, "S", 4, 1, 30),
        cluster=f"{retailer_id}-{city}-{zone}" if use_cluster else None,
        product_ids=_ids(rng, "P", 4, 1, 6),
        mechanic=mechanic,
        start=start,
        end=_month_end(start, rng.randint(1, 6)),
        monthly_fee=_money(rng),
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
        start = _month_start(base.start.year, base.start.month + rng.randint(-1, 1))
        fields["start"], fields["end"] = start, _month_end(start, rng.randint(1, 7))
    if "stores" in kinds:
        if rng.random() < 0.3:
            fields["cluster"] = f"{base.retailer_id}-PUN-North"
        else:
            fields["store_ids"] = _ids(rng, "S", 4, 1, 25)
    if "fee" in kinds:
        fields["monthly_fee"] = _money(rng)
    if "threshold" in kinds:
        fields["threshold_pct"] = Decimal(rng.choice(["55", "60", "67.5", "70", "80"]))
    return AmendmentTerms(
        agreement_id=base.agreement_id,
        n=rng.randint(1, 4),
        issued_date=base.start + dt.timedelta(days=rng.randint(0, 60)),
        **fields,
    )


def _expected(terms: AgreementTerms) -> dict[str, Any]:
    want = asdict(terms)
    del want["retailer_name"]  # stated in the text for realism; the binding id is retailer_id
    return want


# ---------------------------------------------------------------- round trips (task 1.3 acceptance)


def test_500_agreements_render_and_parse_back_to_equal_terms() -> None:
    for i in range(ROUND_TRIPS):
        terms = random_terms(random.Random(i))
        text = render_agreement(terms, random.Random(10_000 + i))
        assert asdict(parse_agreement(text)) == _expected(terms), f"case {i}:\n{text}"


def test_500_amendments_render_and_parse_back_to_equal_terms() -> None:
    for i in range(ROUND_TRIPS):
        rng = random.Random(i)
        amendment = random_amendment(rng, random_terms(rng))
        text = render_amendment(amendment, random.Random(20_000 + i))
        assert asdict(parse_amendment(text)) == asdict(amendment), f"case {i}:\n{text}"


@pytest.mark.parametrize("layout", ["letter", "clauses", "table"])
def test_every_layout_round_trips(layout: str) -> None:
    for i in range(60):
        rng = random.Random(i)
        terms = random_terms(rng)
        amendment = random_amendment(rng, terms)
        assert asdict(parse_agreement(render_agreement(terms, random.Random(i), layout=layout))) == _expected(
            terms
        )
        assert asdict(
            parse_amendment(render_amendment(amendment, random.Random(i), layout=layout))
        ) == asdict(amendment)


def test_same_seed_gives_identical_text_and_other_seeds_differ() -> None:
    for i in range(20):
        terms = random_terms(random.Random(i))
        assert render_agreement(terms, random.Random(7)) == render_agreement(terms, random.Random(7))
        texts = {render_agreement(terms, random.Random(seed)) for seed in range(1, 6)}
        assert len(texts) >= 4, f"case {i}: only {len(texts)} distinct texts from 5 seeds"


def test_documents_vary_in_layout_and_term_order() -> None:
    terms = random_terms(random.Random(3))
    texts = [render_agreement(terms, random.Random(seed)) for seed in range(40)]
    assert any("| Term | Detail |" in t for t in texts)
    assert any("\n1. " in t for t in texts)
    assert any(t.startswith("# ") and "| Term |" not in t and "\n1. " not in t for t in texts)
    money = ("INR ", "Rs. ", "₹")  # the fee is the only money in a document
    fee_positions = {
        next(i for i, line in enumerate(t.splitlines()) if any(m in line for m in money)) for t in texts
    }
    assert len(fee_positions) >= 5  # term order varies


# ---------------------------------------------------------------- pools and written forms (DF-R4.7)


def test_pool_sizes_meet_the_minimums() -> None:
    pools = load_pools()
    assert set(pools.layouts["agreements"]) >= {"letter", "clauses", "table"}
    assert set(pools.layouts["amendments"]) >= {"letter", "clauses", "table"}
    sentences = pools.phrases["agreement"]["sentences"]
    for key in sentences:
        assert len(pools.options(f"agreement.sentences.{key}")) >= 4, key
    for key in ("dates", "stores_list", "stores_cluster", "fee", "threshold"):
        assert len(pools.options(f"amendment.sentences.{key}")) >= 3, key


@pytest.mark.parametrize("style", ["inr_grouped", "rs_plain", "rupee_grouped", "rupee_lakh"])
def test_every_money_form_parses_back(style: str) -> None:
    for text_amount in ["125000", "100000", "1000", "45500", "12345678", "999.50", "250000.05"]:
        amount = Decimal(text_amount)
        written = fmt_money(amount, style)
        if written is None:
            assert style == "rupee_lakh"
            continue
        assert find_money(f"Monthly fee: {written}.") == [amount], written
    assert fmt_money(Decimal(125000), "inr_grouped") == "INR 1,25,000"
    assert fmt_money(Decimal(125000), "rupee_lakh") == "₹1.25 lakh"


@pytest.mark.parametrize("style", ["long", "ordinal", "iso", "dmy_slash", "us_long"])
def test_every_date_form_parses_back(style: str) -> None:
    day = dt.date(2026, 1, 1)
    while day.year == 2026:
        assert find_dates(f"Term: {fmt_date(day, style)} to x.") == [("day", day)]
        day += dt.timedelta(days=1)


@pytest.mark.parametrize("style", ["long", "short"])
def test_every_month_form_parses_back(style: str) -> None:
    for month in range(1, 13):
        first = dt.date(2026, month, 1)
        assert find_dates(f"Valid for {fmt_month(first, style)}.") == [("month", first)]


@pytest.mark.parametrize("style", ["symbol", "per_cent", "percent"])
def test_every_percent_form_parses_back(style: str) -> None:
    for value in ["0", "30", "72.5", "100"]:
        assert find_percents(f"Compliance threshold: {fmt_percent(Decimal(value), style)}.") == [
            Decimal(value)
        ]


def test_parser_shares_no_code_with_the_renderer() -> None:
    source = (Path(__file__).parents[1] / "data" / "docparse.py").read_text(encoding="utf-8")
    imports = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
    assert imports and not any("render" in line or "templates" in line for line in imports)


# ---------------------------------------------------------------- malformed documents raise, never guess

BASE = (
    "# Promotion agreement A001\n\nRetailer: MetroBasket (R001).\nStores: S0001, S0002.\nProducts: P0001.\n"
    "Mechanic: secondary display at the end-cap.\nPromotion period: 1 August 2026 to 31 October 2026.\n"
    "Monthly fee: INR 1,00,000.\nCompliance threshold: 75%.\nPromo code: NV-R001-26-0001.\n"
    "Signed on 10 July 2026.\n"
)


def test_hand_written_base_parses() -> None:
    parsed = parse_agreement(BASE)
    assert parsed.agreement_id == "A001" and parsed.retailer_id == "R001"
    assert parsed.store_ids == ("S0001", "S0002") and parsed.mechanic == "display"
    assert (parsed.start, parsed.end) == (dt.date(2026, 8, 1), dt.date(2026, 10, 31))
    assert parsed.monthly_fee == Decimal(100000) and parsed.threshold_pct == Decimal(75)
    assert parsed.signed_date == dt.date(2026, 7, 10)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (("Monthly fee: INR 1,00,000.\n", ""), "monthly fee"),
        (("Compliance threshold: 75%.\n", ""), "compliance threshold"),
        (("Promo code: NV-R001-26-0001.\n", ""), "promo code"),
        (("Stores: S0001, S0002.\n", ""), "stores"),
        (("Products: P0001.\n", ""), "products"),
        (("Mechanic: secondary display at the end-cap.\n", ""), "mechanic"),
        (("Promotion period: 1 August 2026 to 31 October 2026.\n", ""), "period"),
        (("Retailer: MetroBasket (R001).\n", ""), "retailer"),
        (("Monthly fee: INR 1,00,000.\n", "Monthly fee: INR 1,00,000 or Rs. 90000.\n"), "several"),
        (("Stores: S0001, S0002.\n", "Stores: S0001 and cluster R001-BLR-East.\n"), "both"),
        (
            ("Mechanic: secondary display at the end-cap.\n", "Mechanic: end-cap display and price cut.\n"),
            "mechanic",
        ),
        (("31 October 2026", "31 July 2026"), "before start"),
        (("31 October 2026", "31 February 2026"), "impossible date"),
        (("Compliance threshold: 75%.\n", "Compliance threshold: 175%.\n"), "between 0 and 100"),
        (("Compliance threshold: 75%.\n", "Compliance threshold: 75%.\nBonus: 5%.\n"), "neither share"),
    ],
)
def test_malformed_agreements_raise(change: tuple[str, str], message: str) -> None:
    old, new = change
    assert old in BASE
    with pytest.raises(ParseError, match=message):
        parse_agreement(BASE.replace(old, new))


def test_shelf_placement_needs_an_agreed_share() -> None:
    text = BASE.replace("secondary display at the end-cap", "shelf placement at eye level")
    with pytest.raises(ParseError, match="agreed shelf share"):
        parse_agreement(text)
    parsed = parse_agreement(text.replace("Promo code", "Agreed shelf share: 30%.\nPromo code"))
    assert parsed.mechanic == "shelf_placement" and parsed.agreed_share_pct == Decimal(30)


def test_amendment_rules() -> None:
    ok = "# Amendment 2 to agreement A001\n\nNew monthly fee: Rs. 120000.\nIssued on 2026-08-05.\n"
    parsed = parse_amendment(ok)
    assert (parsed.n, parsed.monthly_fee, parsed.issued_date) == (2, Decimal(120000), dt.date(2026, 8, 5))
    assert parsed.start is None and parsed.store_ids is None and parsed.threshold_pct is None
    with pytest.raises(ParseError, match="changes no term"):
        parse_amendment("# Amendment 2 to agreement A001\n\nIssued on 2026-08-05.\n")
    with pytest.raises(ParseError, match="mechanic"):
        parse_amendment(ok + "Mechanic: price cut.\n")
    with pytest.raises(ParseError, match="amendment number"):
        parse_amendment(ok.replace("Amendment 2", "Amendment"))
    with pytest.raises(ParseError, match="not an agreement"):
        parse_agreement(BASE.replace("# Promotion agreement A001", "# Amendment 1 to agreement A001"))


def test_parse_document_checks_the_file_name() -> None:
    assert parse_document("A001", BASE).agreement_id == "A001"
    with pytest.raises(ParseError, match="names agreement A001"):
        parse_document("A002", BASE)
    amendment = "# Amendment 2 to agreement A001\n\nNew monthly fee: Rs. 120000.\n"
    assert parse_document("A001_amend_2", amendment).agreement_id == "A001"
    with pytest.raises(ParseError, match="amendment 2 to A001"):
        parse_document("A001_amend_3", amendment)


def test_rendered_shelf_placement_keeps_share_and_cluster() -> None:
    terms = replace(
        random_terms(random.Random(1)),
        mechanic="shelf_placement",
        agreed_share_pct=Decimal("32.5"),
        store_ids=(),
        cluster="R001-BLR-East",
        retailer_id="R001",
        promo_code="NV-R001-26-0007",
    )
    for seed in range(30):
        assert asdict(parse_agreement(render_agreement(terms, random.Random(seed)))) == _expected(terms)
