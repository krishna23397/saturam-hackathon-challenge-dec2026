"""CH05: Deterministic policy authority controls."""

import re
from datetime import date


def resolve_policy_authority(
    question,
    ranked_chunks,
    corpus,
    as_of=None
):

    as_of = as_of or date.today()
    query = question.lower()

    # Explicit historical intent must be preserved.
    years = set(
        re.findall(r"\b20\d{2}\b", query)
    )

    comparison = (
        len(years) > 1
        or bool(re.search(
            r"\b(compare|comparison|changed|change|difference|versus|vs)\b",
            query
        ))
    )

    decisions = []
    output = []

    for chunk in ranked_chunks:

        family = chunk.get("policy_family")

        if not family or comparison:
            output.append(chunk)
            continue

        versions = [
            c for c in corpus
            if c.get("policy_family") == family
            and c.get("effective_date")
        ]

        if len({
            c["effective_date"] for c in versions
        }) < 2:
            output.append(chunk)
            continue

        applicable = [
            c for c in versions
            if date.fromisoformat(
                c["effective_date"]
            ) <= as_of
        ]

        if len(years) == 1:

            requested_year = next(iter(years))

            historical = [
                c for c in applicable
                if c["effective_date"].startswith(
                    requested_year
                )
            ]

            if historical:
                applicable = historical

        if not applicable:
            decisions.append({
                "family": family,
                "decision": "no_applicable_version"
            })
            continue

        latest = max(
            applicable,
            key=lambda c: c["effective_date"]
        )

        old_year = (
            chunk.get("effective_date") or ""
        )[:4]

        explicit_supersession = bool(
            re.search(
                r"supersedes\s+the\s+"
                + re.escape(old_year)
                + r"\s+returns policy",
                latest["text"].lower()
            )
        )

        historical_requested = (
            len(years) == 1
            and latest["effective_date"][:4]
            in years
        )

        if (
            latest["citation"] != chunk["citation"]
            and (
                explicit_supersession
                or historical_requested
            )
        ):

            output.append({
                **latest,
                "similarity": None,
                "rrf_score": None,
                "rerank_score": None,
                "authority_selected": True
            })

            decisions.append({
                "family": family,
                "original": chunk["citation"],
                "selected": latest["citation"],
                "reason": (
                    "explicit_historical_intent"
                    if historical_requested
                    else "explicit_supersession"
                )
            })

        else:
            output.append(chunk)

    unique = {}

    for chunk in output:
        unique.setdefault(
            chunk["citation"], chunk
        )

    return list(unique.values()), decisions
