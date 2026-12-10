"""Agreement and amendment documents from authoring terms (spec 01 task 1.3, DF-R4.6-4.7, design D1-7).

Deterministic: the same terms and the same seeded `random.Random` give byte-identical text. The layout
(letter, clause list or table), phrase choice, term order and the written forms of dates, money and
percentages are all drawn from `rng`, so different seeds give different documents.

`data/docparse.py` reads these documents back without importing this module (design D1-2).
"""

from __future__ import annotations

import calendar
import datetime as dt
import random
import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from string import Template
from typing import Any, Literal

TEMPLATES = Path(__file__).parent / "templates"
Mechanic = Literal["display", "shelf_placement", "price_cut"]

MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
MONTHS_SHORT = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


@dataclass(frozen=True)
class AgreementTerms:
    """Authoring terms of one agreement. `store_ids` is empty when the stores are given as a cluster."""

    agreement_id: str
    retailer_id: str
    retailer_name: str
    store_ids: tuple[str, ...]
    cluster: str | None
    product_ids: tuple[str, ...]
    mechanic: Mechanic
    start: dt.date
    end: dt.date
    monthly_fee: Decimal
    threshold_pct: Decimal
    agreed_share_pct: Decimal | None
    promo_code: str
    signed_date: dt.date


@dataclass(frozen=True)
class AmendmentTerms:
    """Only the terms an amendment changes are set. Dates change together (start and end)."""

    agreement_id: str
    n: int
    issued_date: dt.date
    start: dt.date | None = None
    end: dt.date | None = None
    store_ids: tuple[str, ...] | None = None
    cluster: str | None = None
    monthly_fee: Decimal | None = None
    threshold_pct: Decimal | None = None


@dataclass(frozen=True)
class Pools:
    phrases: dict[str, Any]
    layouts: dict[str, dict[str, Template]]

    def options(self, key: str) -> list[str]:
        node: Any = self.phrases
        for part in key.split("."):
            node = node[part]
        if not isinstance(node, list) or not all(isinstance(x, str) for x in node):
            raise ValueError(f"phrase pool {key!r} is not a list of strings")
        return list(node)


@lru_cache(maxsize=4)
def load_pools(root: Path = TEMPLATES) -> Pools:
    import yaml

    phrases = yaml.safe_load((root / "phrases.yaml").read_text(encoding="utf-8"))
    if not isinstance(phrases, dict):
        raise ValueError("phrases.yaml must be a mapping")
    layouts: dict[str, dict[str, Template]] = {}
    for kind in ("agreements", "amendments"):
        layouts[kind] = {
            path.name.removesuffix(".md.tmpl"): Template(path.read_text(encoding="utf-8"))
            for path in sorted((root / kind).glob("*.md.tmpl"))
        }
    return Pools(phrases, layouts)


# ---------------------------------------------------------------- written forms


def _num(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _indian(n: int) -> str:
    """Indian digit grouping: 125000 -> 1,25,000."""
    digits = str(n)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join([*groups, tail])


def fmt_money(amount: Decimal, style: str) -> str | None:
    """Money in one written form, or None when the form cannot state the amount exactly."""
    if amount <= 0:
        raise ValueError(f"money must be positive: {amount}")
    cents = amount.quantize(Decimal("0.01"))
    if cents != amount:
        raise ValueError(f"money has more than 2 decimals: {amount}")
    whole = amount == amount.to_integral_value()
    units = int(cents)
    paise = "" if whole else "." + f"{cents:.2f}".split(".")[1]
    if style == "inr_grouped":
        return f"INR {_indian(units)}{paise}"
    if style == "rs_plain":
        return f"Rs. {units}{paise}"
    if style == "rupee_grouped":
        return f"₹{_indian(units)}{paise}"
    if style == "rupee_lakh":
        if whole and units % 1000 == 0:
            return f"₹{_num(amount / Decimal(100000))} lakh"
        return None
    raise ValueError(f"unknown money style {style!r}")


def fmt_percent(value: Decimal, style: str) -> str:
    text = _num(value)
    if style == "symbol":
        return f"{text}%"
    if style == "per_cent":
        return f"{text} per cent"
    if style == "percent":
        return f"{text} percent"
    raise ValueError(f"unknown percent style {style!r}")


def _suffix(day: int) -> str:
    if 11 <= day <= 13:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def fmt_date(value: dt.date, style: str) -> str:
    if style == "long":
        return f"{value.day} {MONTHS[value.month - 1]} {value.year}"
    if style == "ordinal":
        return f"{value.day}{_suffix(value.day)} {MONTHS_SHORT[value.month - 1]} {value.year}"
    if style == "iso":
        return value.isoformat()
    if style == "dmy_slash":
        return f"{value.day:02d}/{value.month:02d}/{value.year}"
    if style == "us_long":
        return f"{MONTHS[value.month - 1]} {value.day}, {value.year}"
    raise ValueError(f"unknown date style {style!r}")


def fmt_month(value: dt.date, style: str) -> str:
    if style == "long":
        return f"{MONTHS[value.month - 1]} {value.year}"
    if style == "short":
        return f"{MONTHS_SHORT[value.month - 1]} {value.year}"
    raise ValueError(f"unknown month style {style!r}")


def _join(ids: tuple[str, ...], style: str) -> str:
    if style == "comma_and" and len(ids) > 1:
        return ", ".join(ids[:-1]) + " and " + ids[-1]
    return ", ".join(ids)


def _month_aligned(start: dt.date, end: dt.date) -> bool:
    return start.day == 1 and end.day == calendar.monthrange(end.year, end.month)[1]


@dataclass(frozen=True)
class _Style:
    date: str
    month: str
    money: str
    percent: str
    period: str
    join: str


def _style(rng: random.Random, pools: Pools, amount: Decimal | None, months_ok: bool) -> _Style:
    money = [m for m in pools.options("formats.money") if amount is None or fmt_money(amount, m) is not None]
    period = pools.options("formats.period") if months_ok else ["dates"]
    return _Style(
        date=rng.choice(pools.options("formats.date")),
        month=rng.choice(pools.options("formats.month")),
        money=rng.choice(money),
        percent=rng.choice(pools.options("formats.percent")),
        period=rng.choice(period),
        join=rng.choice(pools.options("formats.join")),
    )


# ---------------------------------------------------------------- documents


def _fill(phrase: str, values: dict[str, str]) -> str:
    return Template(phrase).substitute(values)


def _sentence(pools: Pools, rng: random.Random, kind: str, key: str, values: dict[str, str]) -> str:
    return _fill(rng.choice(pools.options(f"{kind}.sentences.{key}")), values)


def _row(pools: Pools, rng: random.Random, kind: str, key: str, values: dict[str, str]) -> str:
    label = rng.choice(pools.options(f"{kind}.table.{key}.labels"))
    value = _fill(rng.choice(pools.options(f"{kind}.table.{key}.values")), values)
    return f"| {label} | {value} |"


def _tidy(text: str) -> str:
    lines = [line.rstrip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip("\n") + "\n"


def _period_values(start: dt.date, end: dt.date, st: _Style) -> dict[str, str]:
    return {
        "start": fmt_date(start, st.date),
        "end": fmt_date(end, st.date),
        "start_month": fmt_month(start, st.month),
        "end_month": fmt_month(end, st.month),
    }


def render_agreement(
    terms: AgreementTerms, rng: random.Random, pools: Pools | None = None, layout: str | None = None
) -> str:
    p = pools or load_pools()
    layout = layout or rng.choice(sorted(p.layouts["agreements"]))
    st = _style(rng, p, terms.monthly_fee, _month_aligned(terms.start, terms.end))
    fee = fmt_money(terms.monthly_fee, st.money)
    assert fee is not None  # _style only offers forms that can state the amount
    values = {
        "agreement_id": terms.agreement_id,
        "retailer_id": terms.retailer_id,
        "retailer_name": terms.retailer_name,
        "stores": _join(terms.store_ids, st.join),
        "cluster": terms.cluster or "",
        "products": _join(terms.product_ids, st.join),
        "fee": fee,
        "threshold": fmt_percent(terms.threshold_pct, st.percent),
        "share": "" if terms.agreed_share_pct is None else fmt_percent(terms.agreed_share_pct, st.percent),
        "promo_code": terms.promo_code,
        "signed": fmt_date(terms.signed_date, st.date),
        **_period_values(terms.start, terms.end, st),
    }
    same_month = (terms.start.year, terms.start.month) == (terms.end.year, terms.end.month)
    period = (
        "period_dates" if st.period == "dates" else ("period_one_month" if same_month else "period_months")
    )
    keys = {
        "retailer": "retailer",
        "mechanic": f"mechanic_{terms.mechanic}",
        "stores": "stores_cluster" if terms.cluster else "stores_list",
        "products": "products",
        "period": period,
        "fee": "fee",
        "threshold": "threshold",
    }
    if terms.agreed_share_pct is not None:
        keys["share"] = "share"
    keys["promo"] = "promo"
    keys["signed"] = "signed"
    blocks = {
        "title": _fill(rng.choice(p.options("agreement.title")), values),
        "intro": rng.choice(p.options("agreement.intro")),
        "closing": rng.choice(p.options("agreement.closing")),
    }
    if layout == "table":
        rows = [_row(p, rng, "agreement", key, values) for key in keys.values()]
        rng.shuffle(rows)
        blocks["rows"] = "\n".join(rows)
    else:
        lines = {term: _sentence(p, rng, "agreement", key, values) for term, key in keys.items()}
        blocks["signed"] = lines.pop("signed")
        if layout == "letter":
            blocks["retailer"] = lines.pop("retailer")
            blocks["promo"] = lines.pop("promo")
            core = list(lines.values())
            rng.shuffle(core)
            blocks["terms"] = "\n".join(core)
        else:
            items = list(lines.values())
            rng.shuffle(items)
            blocks["clauses"] = "\n".join(f"{i}. {item}" for i, item in enumerate(items, 1))
    return _tidy(p.layouts["agreements"][layout].substitute(blocks))


def render_amendment(
    terms: AmendmentTerms, rng: random.Random, pools: Pools | None = None, layout: str | None = None
) -> str:
    if (terms.start is None) != (terms.end is None):
        raise ValueError("an amendment changes start and end together")
    if terms.store_ids is not None and terms.cluster is not None:
        raise ValueError("an amendment gives stores as a list or a cluster, not both")
    changes: list[str] = []
    if terms.start is not None:
        changes.append("dates")
    if terms.store_ids is not None or terms.cluster is not None:
        changes.append("stores")
    if terms.monthly_fee is not None:
        changes.append("fee")
    if terms.threshold_pct is not None:
        changes.append("threshold")
    if not changes:
        raise ValueError("an amendment must change at least one term")
    p = pools or load_pools()
    layout = layout or rng.choice(sorted(p.layouts["amendments"]))
    months_ok = (
        terms.start is not None
        and terms.end is not None
        and _month_aligned(terms.start, terms.end)
        and (terms.start.year, terms.start.month) != (terms.end.year, terms.end.month)
    )
    st = _style(rng, p, terms.monthly_fee, months_ok)
    values = {
        "agreement_id": terms.agreement_id,
        "n": str(terms.n),
        "issued": fmt_date(terms.issued_date, st.date),
        "stores": _join(terms.store_ids or (), st.join),
        "cluster": terms.cluster or "",
        "fee": "" if terms.monthly_fee is None else (fmt_money(terms.monthly_fee, st.money) or ""),
        "threshold": "" if terms.threshold_pct is None else fmt_percent(terms.threshold_pct, st.percent),
    }
    if terms.start is not None and terms.end is not None:
        values.update(_period_values(terms.start, terms.end, st))
    keys: dict[str, str] = {}
    for change in changes:
        if change == "dates":
            keys[change] = "dates_months" if st.period == "months" else "dates"
        elif change == "stores":
            keys[change] = "stores_cluster" if terms.cluster else "stores_list"
        else:
            keys[change] = change
    blocks = {
        "title": _fill(rng.choice(p.options("amendment.title")), values),
        "intro": _fill(rng.choice(p.options("amendment.intro")), values),
        "closing": rng.choice(p.options("amendment.closing")),
    }
    if layout == "table":
        rows = [_row(p, rng, "amendment", key, values) for key in [*keys.values(), "issued"]]
        rng.shuffle(rows)
        blocks["rows"] = "\n".join(rows)
    else:
        lines = [_sentence(p, rng, "amendment", key, values) for key in keys.values()]
        rng.shuffle(lines)
        blocks["issued"] = _sentence(p, rng, "amendment", "issued", values)
        if layout == "letter":
            blocks["changes"] = "\n".join(lines)
        else:
            blocks["clauses"] = "\n".join(f"{i}. {line}" for i, line in enumerate(lines, 1))
    return _tidy(p.layouts["amendments"][layout].substitute(blocks))
