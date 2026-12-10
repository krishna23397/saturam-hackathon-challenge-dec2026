"""Reference readers and the binding resolver (spec 03 AI-R3, AI-R4, design D3-4 to D3-7).

A reader only says what a reference text *names*: which of the retailer's agreement ids or promo codes,
and which unknown look-alike codes. The resolver then applies Statement 3 p2 exactly. No reader can bend
the rules: the resolver drops named ids that are not the retailer's, and an unknown code must still look
like an id or a code.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

_TOKEN = re.compile(r"[A-Za-z0-9]+")
_NON_ALNUM = re.compile(r"[^A-Za-z0-9]")
_CONFUSABLE = str.maketrans({"O": "0", "I": "1", "L": "1"})


def compact(code: str) -> str:
    return _NON_ALNUM.sub("", code).upper()


def signature(compacted: str) -> str:
    """Shape of a code: digits become 9, letters stay (`A001` -> `A999`, `AG0042` -> `AG9999`)."""
    return re.sub(r"\d", "9", compacted)


@dataclass(frozen=True)
class Candidate:
    agreement_id: str
    retailer_id: str
    store_ids: frozenset[str]
    start: dt.date | None
    end: dt.date | None
    codes: tuple[str, ...]  # compact agreement id and promo code


@dataclass
class Reading:
    named: dict[str, str] = field(default_factory=dict)  # agreement id -> quoted span
    unknown: dict[str, str] = field(default_factory=dict)  # compact code -> quoted span
    ambiguous: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    confidence: float | None = None
    reader: str = "exact"


@dataclass(frozen=True)
class Run:
    first: int
    last: int  # exclusive token index
    joined: str
    start: int  # character span in the text
    end: int


def token_runs(text: str, max_tokens: int = 8) -> list[Run]:
    tokens = list(_TOKEN.finditer(text))
    runs: list[Run] = []
    for i in range(len(tokens)):
        joined = ""
        for j in range(i, min(len(tokens), i + max_tokens)):
            joined += tokens[j].group(0).upper()
            runs.append(Run(i, j + 1, joined, tokens[i].start(), tokens[j].end()))
    return runs


@dataclass(frozen=True)
class LookAlike:
    signatures: frozenset[str]
    patterns: tuple[re.Pattern[str], ...]

    def __call__(self, compacted: str) -> bool:
        return signature(compacted) in self.signatures or any(p.fullmatch(compacted) for p in self.patterns)


def make_lookalike(all_codes: Iterable[str], patterns: Iterable[str]) -> LookAlike:
    return LookAlike(frozenset(signature(c) for c in all_codes), tuple(re.compile(p) for p in patterns))


def read_exact(text: str, candidates: list[Candidate], looks_like: LookAlike) -> Reading:
    by_code = {code: c.agreement_id for c in candidates for code in c.codes}
    runs = token_runs(text)
    reading = Reading(reader="exact")
    covered: set[int] = set()
    for r in runs:
        aid = by_code.get(r.joined)
        if aid is not None:
            reading.named.setdefault(aid, text[r.start : r.end])
            covered.update(range(r.first, r.last))
    for r in runs:
        if r.joined in by_code or covered.intersection(range(r.first, r.last)):
            continue
        if looks_like(r.joined):
            reading.unknown.setdefault(r.joined, text[r.start : r.end])
    _drop_nested_unknown(reading)
    return reading


def _drop_nested_unknown(reading: Reading) -> None:
    """Keep the longest unknown runs only (`A999` inside `A9992026` is the same mention)."""
    keys = sorted(reading.unknown, key=len, reverse=True)
    kept: dict[str, str] = {}
    for k in keys:
        span = reading.unknown[k]
        if not any(span in other for other in kept.values()):
            kept[k] = span
    reading.unknown = kept


def levenshtein(a: str, b: str) -> int:
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def read_fuzzy(
    text: str,
    candidates: list[Candidate],
    looks_like: LookAlike,
    *,
    max_edits: int,
    min_similarity: float,
    min_length: int,
) -> Reading:
    """Exact first; then malformed runs (shape of no known code) close to one of the retailer's codes."""
    reading = read_exact(text, candidates, looks_like)
    reading.reader = "fuzzy"
    taken = set(reading.named.values()) | set(reading.unknown.values())
    folded = [(c.agreement_id, code, code.translate(_CONFUSABLE)) for c in candidates for code in c.codes]
    for r in token_runs(text, max_tokens=6):
        span = text[r.start : r.end]
        if len(r.joined) < min_length or looks_like(r.joined) or any(span in t or t in span for t in taken):
            continue
        probe = r.joined.translate(_CONFUSABLE)
        best: dict[str, float] = {}
        for aid, _code, fold in folded:
            if abs(len(fold) - len(probe)) > max_edits:
                continue
            distance = levenshtein(probe, fold)
            similarity = 1 - distance / max(len(fold), len(probe))
            if distance <= max_edits and similarity >= min_similarity:
                best[aid] = max(best.get(aid, 0.0), similarity)
        if not best:
            continue
        top = max(best.values())
        winners = sorted(a for a, s in best.items() if s == top)
        if len(winners) > 1:
            reading.ambiguous.append(span)
            continue
        reading.named.setdefault(winners[0], span)
        reading.scores[winners[0]] = top
        taken.add(span)
    return reading


@dataclass
class Resolution:
    agreement_ids: list[str]
    basis: str  # named | fallback | none
    needs_analyst: bool
    reasons: list[str]
    violations: list[str]


def resolve(
    reading: Reading,
    *,
    cited: list[str],
    period_start: dt.date | None,
    period_end: dt.date | None,
    candidates: list[Candidate],
    looks_like: LookAlike,
    incomplete: set[str],
) -> Resolution:
    """Statement 3 p2 matching, applied to any reader's output. Deterministic and pure."""
    own = {c.agreement_id: c for c in candidates}
    own_codes = {code for c in candidates for code in c.codes}
    violations = [f"named {a} is not an agreement of this retailer" for a in reading.named if a not in own]
    named = sorted(a for a in reading.named if a in own)
    unknown = sorted(u for u in reading.unknown if u not in own_codes and looks_like(u))
    violations += [
        f"unknown {u} does not look like an id or code" for u in reading.unknown if u not in unknown
    ]
    reasons: list[str] = []
    if named and unknown:
        ids, basis = named, "named"
        reasons.append("mixed_known_unknown")  # mentor M1: never generated; the analyst decides
    elif named:
        ids, basis = named, "named"
    elif unknown:
        ids, basis = [], "none"
    else:
        fits = sorted(
            c.agreement_id
            for c in candidates
            if cited
            and set(cited) <= c.store_ids
            and c.start is not None
            and c.end is not None
            and period_start is not None
            and period_end is not None
            and c.start <= period_start
            and period_end <= c.end
        )
        if len(fits) == 1:
            ids, basis = fits, "fallback"
        elif fits:
            ids, basis = [], "none"
            reasons.append("fallback_ambiguous")  # mentor M2
        else:
            ids, basis = [], "none"
    if reading.ambiguous:
        reasons.append("fuzzy_tie")
    if not cited:
        reasons.append("empty_stores_cited")  # mentor M3
    if any(a in incomplete for a in ids):
        reasons.append("incomplete_terms")  # mentor M13
    return Resolution(ids, basis, bool(reasons), reasons, violations)
