"""Which deterministic findings are unclear enough for the agent (spec 05 AG-R1, design D5-2).

Pure. A case is unclear when any signal below fires; every other case keeps its deterministic result and
never reaches a model (handbook §6: rules settle the clear cases).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

MECHANIC_BOX = {"display": "display_present", "price_cut": "promo_price_seen"}


def signals(
    finding: Mapping[str, Any],
    match: Mapping[str, Any] | None,
    terms: Mapping[str, Mapping[str, Any]],
    visits: Iterable[Mapping[str, Any]],
    month: str,
) -> list[str]:
    out: list[str] = []
    if match and match.get("needs_analyst"):
        out.append("match_needs_analyst:" + ",".join(match.get("reasons") or []))
    if (
        finding.get("route_reason")
        and finding.get("route") == "analyst"
        and finding.get("finding")
        in (
            "invalid",
            "partial",
            "valid",
        )
    ):
        reason = str(finding["route_reason"])
        if reason not in ("over auto-filing limit",):
            out.append("undecided:" + reason)
    facts: Sequence[Mapping[str, Any]] = finding.get("facts") or []
    if finding.get("reason") == "below_compliance" and any(f.get("overridden_visits") for f in facts):
        out.append("decided_by_notes_override")
    for f in facts:
        terms_row = terms.get(str(f["agreement_id"]), {})
        threshold = terms_row.get("threshold_pct")
        visited, complying, stores = int(f["visited"]), int(f["complying"]), int(f["stores"])
        if 2 * visited == stores:
            out.append(f"coverage_exactly_half:{f['agreement_id']}")
        if threshold is not None and visited:
            # one store either way crosses the threshold
            lo, hi = (complying - 1) * 100, (complying + 1) * 100
            if lo < threshold * visited <= hi:
                out.append(f"compliance_near_threshold:{f['agreement_id']}")
    stores_of: dict[str, tuple[set[str], str | None]] = {
        a: (set(t.get("store_ids") or []), t.get("mechanic")) for a, t in terms.items()
    }
    for a in finding.get("agreement_ids") or []:
        covered, mechanic = stores_of.get(str(a), (set(), None))
        box = MECHANIC_BOX.get(str(mechanic))
        for v in visits:
            if v.get("store_id") not in covered or v.get("month") != month or not v.get("rep_notes"):
                continue
            if v.get("note_needs_review"):
                out.append(f"note_needs_review:{v.get('_evidence_id')}")
            elif box and v.get(box) is True and "unmatched" in (v.get("note_signals") or []):
                out.append(f"unread_note_on_true_box:{v.get('_evidence_id')}")
    return sorted(set(out))


ARITHMETIC = ("compliance_near_threshold", "coverage_exactly_half")  # exact in code: context, not triggers
NOTE_SIGNALS = ("unread_note_on_true_box", "note_needs_review")


def decision_relevant(case: Sequence[str], changes: Callable[[list[str]], bool]) -> list[str]:
    """Keep a case for the agent only if a model could change its result (spec 05, measured 10 Dec).

    Structural signals (match needs analyst, undecided, decided by a notes override) always count.
    Note signals count only when reading every flagged note as negative changes the deterministic result:
    notes can only turn a true checkbox false, so compliance is monotone and, if the all-negative reading
    changes nothing, no subset of readings can. Arithmetic signals alone never count: the engine computes
    coverage and thresholds exactly. Returns the full signal list (for context) or [].
    """
    kinds = {c.split(":", 1)[0] for c in case}
    if kinds - set(ARITHMETIC) - set(NOTE_SIGNALS):
        return list(case)
    visits = sorted({c.split(":", 1)[1] for c in case if c.split(":", 1)[0] in NOTE_SIGNALS})
    return list(case) if visits and changes(visits) else []
