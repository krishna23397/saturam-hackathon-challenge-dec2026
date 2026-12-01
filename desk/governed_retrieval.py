"""CH05: Governed and coverage-aware retrieval."""

import re
from datetime import date
from time import perf_counter

from desk.policy_authority import resolve_policy_authority


def is_multi_intent(question):

    return bool(re.search(
        r"\b(and|also|as well as)\b",
        question.lower()
    ))


def select_reranking(question):

    # Avoid expensive reranking for exact SKU
    # searches and compound questions.
    has_sku = bool(re.search(
        r"\bMS-[A-Z]+-\d+\b",
        question,
        re.I
    ))

    return not (
        has_sku or is_multi_intent(question)
    )


def preserve_coverage(question, ranked, hybrid_pool, top_k):

    selected = list(ranked[:top_k])
    decisions = []

    query = question.lower()

    skus = {
        sku.upper()
        for sku in re.findall(
            r"\bMS-[A-Z]+-\d+\b",
            question,
            re.I
        )
    }

    protected = []

    # Preserve exact product identifiers.
    for sku in sorted(skus):

        match = next(
            (
                c for c in hybrid_pool
                if c.get("sku") == sku
            ),
            None
        )

        if match:
            protected.append(match)

    # Preserve complementary policy evidence
    # when product and discount intents coexist.
    if skus and re.search(
        r"\b(discount|bulk|volume pricing)\b",
        query
    ):

        policy = next(
            (
                c for c in hybrid_pool
                if c.get("policy_family") == "bulk_pricing"
            ),
            None
        )

        if policy:
            protected.append(policy)

    protected_ids = {
        c["citation"] for c in protected
    }

    for chunk in protected:

        existing = {
            c["citation"] for c in selected
        }

        if chunk["citation"] in existing:
            continue

        if len(selected) < top_k:
            selected.append(chunk)
            removed = None

        else:

            replace_at = next(
                (
                    i for i in range(
                        len(selected)-1, -1, -1
                    )
                    if selected[i]["citation"]
                    not in protected_ids
                ),
                None
            )

            if replace_at is None:
                continue

            removed = selected[replace_at]["citation"]
            selected[replace_at] = chunk

        decisions.append({
            "retained": chunk["citation"],
            "removed": removed,
            "reason": "complementary_business_evidence"
        })

    return selected, decisions


def retrieve_governed(
    engine,
    question,
    configuration="A7",
    top_k=5,
    as_of=None
):

    if configuration not in (
        "A6", "A7", "A7-alt"
    ):
        raise ValueError("Invalid configuration")

    if top_k <= 0:
        raise ValueError("Invalid top_k")

    start = perf_counter()

    rerank = (
        select_reranking(question)
        if configuration == "A7-alt"
        else True
    )

    # Retrieve 20 candidates before governance
    # and final top-five selection.
    ranked, trace = engine.retrieve(
        question,
        top_k=20,
        hybrid=True,
        rerank=rerank
    )

    effective_date = as_of or date.today()

    # Exclude future-effective evidence.
    ranked = [
        c for c in ranked
        if not c.get("effective_date")
        or date.fromisoformat(
            c["effective_date"]
        ) <= effective_date
    ]

    governed, authority_decisions = (
        resolve_policy_authority(
            question,
            ranked,
            engine.chunks,
            as_of=effective_date
        )
    )

    coverage_decisions = []

    if configuration in ("A7", "A7-alt"):

        # The returned 20 candidates retain
        # evidence beyond the final top five.
        results, coverage_decisions = (
            preserve_coverage(
                question,
                governed,
                governed,
                top_k
            )
        )

    else:
        results = governed[:top_k]

    trace.update({
        "configuration": configuration,
        "reranking_applied": rerank,
        "authority_decisions": authority_decisions,
        "coverage_decisions": coverage_decisions,
        "governed_candidate_count": len(governed),
        "as_of": effective_date.isoformat(),
        "final_ranking": [
            c["citation"] for c in results
        ],
        "retrieval_seconds": round(
            perf_counter() - start, 4
        )
    })

    return results, trace
