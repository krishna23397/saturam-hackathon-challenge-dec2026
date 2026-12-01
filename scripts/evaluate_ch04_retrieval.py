"""CH04: Deterministic retrieval quality evaluation."""

import json
from pathlib import Path
from statistics import mean

from desk.vector_store import retrieve

cases = json.loads(
    Path("evals/retrieval/ch04_baseline.json").read_text()
)

assert len(cases) == 15
assert len({c["id"] for c in cases}) == 15

details = []

print("=" * 65)
print("DESK - CH04 RETRIEVAL EVALUATION")
print("=" * 65)

for case in cases:

    results, latency = retrieve(
        case["question"],
        top_k=4
    )

    retrieved = [
        chunk["citation"] for chunk in results
    ]

    expected = set(case["expected"])
    assert expected, "Missing expected sources"

    hits = expected.intersection(retrieved)
    recall = len(hits) / len(expected)

    ranks = [
        rank
        for rank, citation in enumerate(retrieved, 1)
        if citation in expected
    ]

    rr = 1 / min(ranks) if ranks else 0

    details.append({
        "id": case["id"],
        "question": case["question"],
        "expected": sorted(expected),
        "retrieved": retrieved,
        "similarities": [
            chunk["similarity"] for chunk in results
        ],
        "recall_at_4": recall,
        "hit_at_1": int(
            bool(retrieved) and retrieved[0] in expected
        ),
        "hit_at_4": int(bool(hits)),
        "all_sources_found": recall == 1,
        "reciprocal_rank": rr,
        "retrieval_seconds": latency
    })

    print(
        case["id"],
        f"Recall@4={recall:.2f}",
        f"RR={rr:.2f}",
        "PASS" if recall == 1 else "MISS"
    )

summary = {
    "questions": len(details),
    "recall_at_4": round(
        mean(d["recall_at_4"] for d in details), 4
    ),
    "hit_at_1": round(
        mean(d["hit_at_1"] for d in details), 4
    ),
    "hit_at_4": round(
        mean(d["hit_at_4"] for d in details), 4
    ),
    "mrr_at_4": round(
        mean(d["reciprocal_rank"] for d in details), 4
    ),
    "complete_source_coverage": sum(
        d["all_sources_found"] for d in details
    ),
    "average_retrieval_seconds": round(
        mean(d["retrieval_seconds"] for d in details), 4
    ),
    "warm_retrieval_seconds": round(
        mean(d["retrieval_seconds"] for d in details[1:]), 4
    ),
    "external_llm_api_calls": 0
}

directory = Path("reports/ch04")

(directory / "retrieval_evaluation_details.json").write_text(
    json.dumps(details, indent=2)
)

(directory / "retrieval_evaluation_summary.json").write_text(
    json.dumps(summary, indent=2)
)

print("\n=== RETRIEVAL EVALUATION SUMMARY ===")
print(json.dumps(summary, indent=2))

print("\n=== MISSED SOURCES ===")

misses = 0

for detail in details:
    if not detail["all_sources_found"]:
        misses += 1

        print(
            detail["id"],
            sorted(
                set(detail["expected"])
                - set(detail["retrieved"])
            )
        )

if misses == 0:
    print("No missed sources")

print("\nEVALUATION COMPLETED")
