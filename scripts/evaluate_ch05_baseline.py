"""Measure unchanged CH04 retrieval on CH05 golden questions."""

import json
from pathlib import Path
from statistics import mean
from collections import defaultdict

from desk.vector_store import retrieve

cases = json.loads(
    Path("evals/retrieval/ch05_golden.json").read_text()
)

assert len(cases) == 40

details = []
groups = defaultdict(list)

print("=== CH05 A0: NAIVE RETRIEVAL BASELINE ===")

for case in cases:

    results, latency = retrieve(
        case["question"],
        top_k=5
    )

    expected = set(case["expected"])

    retrieved = [
        item["citation"] for item in results
    ]

    matched = expected.intersection(retrieved)

    ranks = [
        rank
        for rank, citation in enumerate(retrieved, 1)
        if citation in expected
    ]

    recall = len(matched) / len(expected)

    reciprocal_rank = (
        1 / min(ranks) if ranks else 0.0
    )

    result = {
        "id": case["id"],
        "category": case["category"],
        "question": case["question"],
        "expected": case["expected"],
        "retrieved": retrieved,
        "missing": sorted(expected - matched),
        "recall_at_5": recall,
        "reciprocal_rank": reciprocal_rank,
        "hit_at_1": int(
            bool(retrieved) and retrieved[0] in expected
        ),
        "hit_at_5": int(bool(matched)),
        "complete_coverage": int(recall == 1.0),
        "retrieval_seconds": latency
    }

    details.append(result)
    groups[case["category"]].append(result)

    print(
        case["id"],
        case["category"],
        f"Recall={recall:.2f}",
        f"RR={reciprocal_rank:.2f}",
        "PASS" if recall == 1 else "MISS"
    )


def summarize(rows):

    return {
        "questions": len(rows),
        "recall_at_5": round(
            mean(r["recall_at_5"] for r in rows), 4
        ),
        "mrr_at_5": round(
            mean(r["reciprocal_rank"] for r in rows), 4
        ),
        "hit_at_1": round(
            mean(r["hit_at_1"] for r in rows), 4
        ),
        "hit_at_5": round(
            mean(r["hit_at_5"] for r in rows), 4
        ),
        "complete_coverage": sum(
            r["complete_coverage"] for r in rows
        ),
        "average_retrieval_seconds": round(
            mean(r["retrieval_seconds"] for r in rows), 4
        )
    }


summary = {
    "configuration": "A0",
    "description": "CH04 dense retrieval, top 5",
    **summarize(details),
    "warm_retrieval_seconds": round(
        mean(r["retrieval_seconds"] for r in details[1:]), 4
    ),
    "categories": {
        name: summarize(rows)
        for name, rows in groups.items()
    },
    "external_llm_api_calls": 0
}

folder = Path("reports/ch05")

(folder / "a0_baseline_details.json").write_text(
    json.dumps(details, indent=2)
)

(folder / "a0_baseline_summary.json").write_text(
    json.dumps(summary, indent=2)
)

print("\n=== BASELINE SUMMARY ===")
print(json.dumps(summary, indent=2))

print("\n=== MISSING EVIDENCE ===")

for row in details:
    if row["missing"]:
        print(row["id"], row["missing"])

print("\nBASELINE EVALUATION COMPLETED")
