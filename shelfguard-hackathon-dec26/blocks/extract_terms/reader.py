"""Rules reader for agreement text (spec 03 AI-R1.5, design D3-1 to D3-3).

Pure functions. Written independently of the generator's parser (`data/docparse.py`) and of its templates:
it reads cue words and value patterns line by line, and it finds retailer, store, cluster and product ids
by looking up the values that exist in the master data, so it works on any team's id format.

Every value comes with the line it was read from (`Found.quote`, an exact substring of the text) and that
line's character span.
"""

from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

MONTHS = {
    name: i
    for i, names in enumerate(
        [
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sept", "sep"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ],
        start=1,
    )
    for name in names
}
_MON = (
    r"(?:january|february|march|april|may|june|july|august|september|october|november|december"
    r"|sept|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\.?"
)
_DATE = re.compile(
    r"(?<![\w/.-])(?:"
    r"(?P<iy>\d{4})-(?P<im>\d{1,2})-(?P<id>\d{1,2})"
    r"|(?P<nd>\d{1,2})[/.-](?P<nm>\d{1,2})[/.-](?P<ny>\d{4})"
    rf"|(?P<dd>\d{{1,2}})(?:st|nd|rd|th)?[\s-]+(?:of\s+)?(?P<dmn>{_MON})[\s,-]+(?P<dy>\d{{4}})"
    rf"|(?P<mmn>{_MON})\s+(?P<md>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<my>\d{{4}})"
    rf"|(?P<omn>{_MON})[\s'-]+(?P<oy>\d{{4}})"
    r")(?![\w-])",
    re.IGNORECASE,
)
_CURRENCY = re.compile(
    r"(?:(?:\bINR|\bRs\.?|₹)\s?(?P<a>\d[\d,]*(?:\.\d+)?)\s?(?P<au>lakhs?|lacs?|crores?|cr\b)?"
    r"|(?P<b>\d[\d,]*(?:\.\d+)?)\s?(?P<bu>lakhs?|lacs?|crores?)?\s?(?:rupees|inr)\b)",
    re.IGNORECASE,
)
_BARE = re.compile(r"(?<![\w.,/-])(\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(\d+))?(?![\w%/-])")
_PERCENT = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d+)?)\s?(?:%|per\s?cent\b|percent\b|pct\b)", re.IGNORECASE)
_TOKEN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9_-]*[A-Za-z0-9])?")
_UNITS = {"lakh": 100000, "lac": 100000, "crore": 10000000, "cr": 10000000}


@dataclass(frozen=True)
class Line:
    text: str  # the original line, used as the quote
    start: int
    end: int
    plain: str  # table pipes and list markers removed, lower case


@dataclass(frozen=True)
class Found:
    value: object
    quote: str
    start: int
    end: int


@dataclass(frozen=True)
class Cues:
    signed: tuple[str, ...]
    share: tuple[str, ...]
    threshold: tuple[str, ...]
    fee: tuple[str, ...]
    start: tuple[str, ...]
    end: tuple[str, ...]
    promo: tuple[str, ...]
    mechanics: dict[str, tuple[str, ...]]


@dataclass
class Reading:
    found: dict[str, Found] = field(default_factory=dict)
    problems: dict[str, str] = field(default_factory=dict)  # term -> why it could not be read


def split_lines(text: str) -> list[Line]:
    lines: list[Line] = []
    pos = 0
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        plain = body.strip()
        if plain.startswith("|") and plain.endswith("|"):
            cells = [c.strip() for c in plain.strip("|").split("|")]
            separator = all(set(c) <= set("-: ") for c in cells)
            plain = "" if separator else ": ".join(c for c in cells if c)
        plain = re.sub(r"^(?:[#>*-]+|\d+[.)])\s*", "", plain)
        if body.strip():
            lines.append(Line(body, pos, pos + len(body), plain.lower()))
        pos += len(raw)
    return lines


def has_cue(line: Line, cues: tuple[str, ...]) -> bool:
    return any(re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", line.plain) for c in cues)


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text)


# ---------------------------------------------------------------- value readers


def find_dates(text: str) -> list[tuple[str, dt.date]]:
    """("day" | "month", date) for every date in text, left to right. Impossible dates raise ValueError."""
    out: list[tuple[str, dt.date]] = []
    for m in _DATE.finditer(text):
        g = m.groupdict()

        def month(name: str) -> int:
            return MONTHS[name.lower().rstrip(".")]

        if g["iy"]:
            out.append(("day", dt.date(int(g["iy"]), int(g["im"]), int(g["id"]))))
        elif g["ny"]:
            out.append(("day", dt.date(int(g["ny"]), int(g["nm"]), int(g["nd"]))))  # day first
        elif g["dy"]:
            out.append(("day", dt.date(int(g["dy"]), month(g["dmn"]), int(g["dd"]))))
        elif g["my"]:
            out.append(("day", dt.date(int(g["my"]), month(g["mmn"]), int(g["md"]))))
        else:
            out.append(("month", dt.date(int(g["oy"]), month(g["omn"]), 1)))
    return out


def _amount(number: str, unit: str | None) -> Decimal:
    value = Decimal(number.replace(",", ""))
    if unit:
        key = unit.lower().rstrip("s")
        value *= _UNITS["lakh" if key in ("lakh", "lac") else ("crore" if key == "crore" else "cr")]
    return value


def find_money(text: str) -> list[Decimal]:
    out: list[Decimal] = []
    for m in _CURRENCY.finditer(text):
        try:
            if m.group("a"):
                out.append(_amount(m.group("a").rstrip(",."), m.group("au")))
            else:
                out.append(_amount(m.group("b").rstrip(",."), m.group("bu")))
        except InvalidOperation:
            continue
    return out


def find_percents(text: str) -> list[Decimal]:
    return [Decimal(m.group(1)) for m in _PERCENT.finditer(text)]


def bare_numbers(text: str) -> list[Decimal]:
    """Numbers on a labelled line that are not dates or percentages (for `Fee: 100000`, `Threshold: 80`)."""
    blank = _DATE.sub(" ", text)
    blank = _PERCENT.sub(" ", blank)
    out: list[Decimal] = []
    for m in _BARE.finditer(blank):
        number = m.group(1) + (f".{m.group(2)}" if m.group(2) else "")
        out.append(Decimal(number.replace(",", "")))
    return out


def month_end(day: dt.date) -> dt.date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


# ---------------------------------------------------------------- term readers


def _one(values: list[Found], term: str, reading: Reading) -> None:
    distinct: dict[str, Found] = {}
    for f in values:
        distinct.setdefault(str(f.value), f)
    if len(distinct) == 1:
        reading.found[term] = next(iter(distinct.values()))
    elif len(distinct) > 1:
        reading.problems[term] = f"stated with different values: {sorted(distinct)}"


def read_period(lines: list[Line], cues: Cues, reading: Reading, *, required: bool) -> None:
    labelled_start: list[Found] = []
    labelled_end: list[Found] = []
    hits: list[tuple[str, dt.date, Line]] = []
    for line in lines:
        if has_cue(line, cues.signed):
            continue
        try:
            dates = find_dates(line.text)
        except ValueError as exc:
            reading.problems["start_date"] = f"impossible date on line {line.text!r}: {exc}"
            return
        if not dates:
            continue
        is_start, is_end = has_cue(line, cues.start), has_cue(line, cues.end)
        if len(dates) == 1 and is_start != is_end:
            kind, day = dates[0]
            value = day if is_start or kind == "day" else month_end(day)
            target = labelled_start if is_start else labelled_end
            target.append(Found(value, line.text, line.start, line.end))
            continue
        hits.extend((kind, day, line) for kind, day in dates)
    if labelled_start or labelled_end:
        if len(labelled_start) == 1 and len(labelled_end) == 1 and not hits:
            start, end = labelled_start[0], labelled_end[0]
        else:
            reading.problems["start_date"] = "start and end dates are not each stated once"
            return
    elif not hits:
        if required:
            reading.problems["start_date"] = "no promotion period found"
        return
    else:
        kinds = {k for k, _, _ in hits}
        if kinds == {"day"} and len(hits) == 2:
            (_, d1, l1), (_, d2, l2) = hits
        elif kinds == {"month"} and len(hits) in (1, 2):
            (_, d1, l1), (_, last, l2) = hits[0], hits[-1]
            d2 = month_end(last)
        else:
            reading.problems["start_date"] = f"period unclear: {[d.isoformat() for _, d, _ in hits]}"
            return
        start = Found(d1, l1.text, l1.start, l1.end)
        end = Found(d2, l2.text, l2.start, l2.end)
    if end.value < start.value:  # type: ignore[operator]
        reading.problems["start_date"] = f"end {end.value} is before start {start.value}"
        return
    reading.found["start_date"], reading.found["end_date"] = start, end


def read_signed(lines: list[Line], cues: Cues, reading: Reading, term: str) -> None:
    values: list[Found] = []
    for line in lines:
        if has_cue(line, cues.signed):
            try:
                values += [
                    Found(d, line.text, line.start, line.end) for k, d in find_dates(line.text) if k == "day"
                ]
            except ValueError:
                continue
    _one(values, term, reading)


def read_fee(lines: list[Line], cues: Cues, reading: Reading) -> None:
    values: list[Found] = []
    for line in lines:
        money = find_money(line.text)
        if not money and has_cue(line, cues.fee) and not has_cue(line, cues.signed):
            money = [n for n in bare_numbers(line.plain) if n >= 100]  # plain: list numbers removed
        values += [Found(m, line.text, line.start, line.end) for m in money]
    _one(values, "monthly_fee", reading)
    fee = reading.found.get("monthly_fee")
    if fee is not None and not (isinstance(fee.value, Decimal) and fee.value > 0):
        reading.problems["monthly_fee"] = f"fee {fee.value} is not positive"
        del reading.found["monthly_fee"]


def read_percents(lines: list[Line], cues: Cues, reading: Reading) -> None:
    shares: list[Found] = []
    thresholds: list[Found] = []
    for line in lines:
        is_share, is_threshold = has_cue(line, cues.share), has_cue(line, cues.threshold)
        values = find_percents(line.text)
        if not values and (is_share or is_threshold) and not find_money(line.text):
            values = [n for n in bare_numbers(line.plain) if n <= 100]  # plain: list numbers removed
        if not values:
            continue
        found = [Found(v, line.text, line.start, line.end) for v in values]
        if is_share:
            shares += found
        elif is_threshold:
            thresholds += found
        else:
            reading.problems.setdefault("percent", f"percentage on a line naming no term: {line.text!r}")
    _one(shares, "agreed_share_pct", reading)
    _one(thresholds, "threshold_pct", reading)
    for term in ("agreed_share_pct", "threshold_pct"):
        f = reading.found.get(term)
        if f is not None and not (isinstance(f.value, Decimal) and 0 <= f.value <= 100):
            reading.problems[term] = f"{f.value} is not between 0 and 100"
            del reading.found[term]


def read_mechanic(lines: list[Line], cues: Cues, reading: Reading) -> None:
    families: dict[str, Line] = {}
    for line in lines:
        for mechanic, words in cues.mechanics.items():
            if mechanic not in families and has_cue(line, words):
                families[mechanic] = line
    if len(families) == 1:
        mechanic, line = next(iter(families.items()))
        reading.found["mechanic"] = Found(mechanic, line.text, line.start, line.end)
    elif len(families) > 1:
        reading.problems["mechanic"] = f"several mechanics named: {sorted(families)}"


def read_promo(lines: list[Line], cues: Cues, reading: Reading, pattern: re.Pattern[str] | None) -> None:
    values: list[Found] = []
    for line in lines:
        if pattern is not None:
            values += [
                Found(m.group(0), line.text, line.start, line.end) for m in pattern.finditer(line.text)
            ]
    if not values:
        for line in lines:
            if not has_cue(line, cues.promo):
                continue
            after = line.text
            for cue in cues.promo:
                m = re.search(re.escape(cue), line.text, re.IGNORECASE)
                if m:
                    after = line.text[m.end() :]
                    break
            code = next((t for t in tokens(after) if any(ch.isdigit() for ch in t)), None)
            if code:
                values.append(Found(code, line.text, line.start, line.end))
    _one(values, "promo_code", reading)


def read_ids(
    lines: list[Line],
    reading: Reading,
    *,
    retailers: dict[str, str],
    store_retailer: dict[str, str],
    clusters: dict[str, list[str]],
    products: set[str],
    cues: Cues,
    base: bool,
) -> None:
    """Retailer, stores, cluster and products by lookup of known master-data values (D3-1)."""
    retailer_hits: list[Found] = []
    store_hits: dict[str, Line] = {}
    cluster_hits: list[Found] = []
    product_hits: dict[str, Line] = {}
    names = {name.lower(): rid for rid, name in retailers.items() if name}
    for line in lines:
        if has_cue(line, cues.signed):
            continue
        toks = tokens(line.text)
        for t in toks:
            if t in retailers:
                retailer_hits.append(Found(t, line.text, line.start, line.end))
            if t in store_retailer:
                store_hits.setdefault(t, line)
            if t in clusters:
                cluster_hits.append(Found(t, line.text, line.start, line.end))
            if t in products:
                product_hits.setdefault(t, line)
        if not any(t in retailers for t in toks):
            for name, rid in names.items():
                if re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", line.text.lower()):
                    retailer_hits.append(Found(rid, line.text, line.start, line.end))
    if base:
        _one(retailer_hits, "retailer_id", reading)
    _one(cluster_hits, "cluster", reading)
    cluster = reading.found.get("cluster")
    if store_hits:
        stores = sorted(store_hits)
        if cluster is not None and not set(stores) <= set(clusters[str(cluster.value)]):
            reading.problems["store_ids"] = (
                f"both cluster {cluster.value} and other stores {stores} are stated"
            )
            del reading.found["cluster"]
        elif cluster is None:
            reading.found["store_ids"] = _list_found(stores, store_hits)
    if base and product_hits:
        reading.found["product_ids"] = _list_found(sorted(product_hits), product_hits)


def _list_found(ids: list[str], hits: dict[str, Line]) -> Found:
    """A list term quoted by the line that holds most of its ids (always an exact substring)."""
    counts: dict[Line, int] = {}
    for i in ids:
        counts[hits[i]] = counts.get(hits[i], 0) + 1
    line = max(counts, key=lambda ln: (counts[ln], -ln.start))
    return Found(ids, line.text, line.start, line.end)


def read_document(
    text: str,
    *,
    kind: str,
    cues: Cues,
    promo_pattern: re.Pattern[str] | None,
    retailers: dict[str, str],
    store_retailer: dict[str, str],
    clusters: dict[str, list[str]],
    products: set[str],
) -> Reading:
    lines = split_lines(text)
    reading = Reading()
    base = kind == "base"
    read_ids(
        lines,
        reading,
        retailers=retailers,
        store_retailer=store_retailer,
        clusters=clusters,
        products=products,
        cues=cues,
        base=base,
    )
    read_period(lines, cues, reading, required=base)
    read_fee(lines, cues, reading)
    read_percents(lines, cues, reading)
    if base:
        read_mechanic(lines, cues, reading)
        read_promo(lines, cues, reading, promo_pattern)
        read_signed(lines, cues, reading, "signed_date")
    else:
        read_signed(lines, cues, reading, "issued_date")
    return reading
