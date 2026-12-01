"""Evaluate context-aware retrieval configurations."""

import json
import hashlib
from pathlib import Path
from statistics import mean
from collections import defaultdict

from desk.advanced_retrieval import (
    AdvancedRetriever,
    get_reranker
)

from desk.governed_retrieval import retrieve_governed
from datetime import date

folder = Path("reports/ch05")

golden = Path("evals/retrieval/ch05_golden.json")

cases = json.loads(golden.read_text())

manifest = json.loads(
    (folder / "golden_dataset_manifest.json").read_text()
)

assert hashlib.sha256(
    golden.read_bytes()
).hexdigest() == manifest["dataset_sha256"]

for filename, expected_hash in manifest["source_hashes"].items():
    assert hashlib.sha256(
        Path(filename).read_bytes()
    ).hexdigest() == expected_hash, filename


cached = json.loads(
    (folder / "query_rewrites.json").read_text()
)

assert hashlib.sha256(
    golden.read_bytes()
).hexdigest() == cached["dataset_sha256"]

rewrites = {
    row["id"]: row
    for row in cached["results"]
}

assert set(rewrites) == {
    case["id"] for case in cases
}

engine = AdvancedRetriever(
    include_catalog=True
)

get_reranker()


def summarize(rows):

    return {
        "questions": len(rows),
        "recall_at_5": round(
            mean(r["recall"] for r in rows), 4
        ),
        "mrr_at_5": round(
            mean(r["rr"] for r in rows), 4
        ),
        "hit_at_1": round(
            mean(r["rr"] == 1 for r in rows), 4
        ),
        "complete_coverage": sum(
            r["recall"] == 1 for r in rows
        ),
        "average_retrieval_seconds": round(
            mean(r["latency"] for r in rows), 4
        ),
        "average_rewrite_seconds": round(
            mean(r["rewrite_seconds"] for r in rows), 4
        ),
        "average_combined_seconds": round(
            mean(
                r["latency"] + r["rewrite_seconds"]
                for r in rows
            ), 4
        )
    }


for config in ["A6", "A7", "A7-alt"]:

    print("\n===", config, "===")

    retrieve_governed(
        engine,
        "What is the warranty period?",
        configuration=config,
        as_of=date(2026, 12, 1)
    )

    rows = []
    groups = defaultdict(list)

    for case in cases:

        rewrite = rewrites[case["id"]]

        results, trace = retrieve_governed(
            engine,
            rewrite["rewritten_question"],
            configuration=config,
            top_k=5,
            as_of=date(2026, 12, 1)
        )

        expected = set(case["expected"])

        retrieved = [
            c["citation"] for c in results
        ]

        matched = expected.intersection(retrieved)

        ranks = [
            rank
            for rank, citation in enumerate(retrieved, 1)
            if citation in expected
        ]

        row = {
            "id": case["id"],
            "category": case["category"],
            "original_question": case["question"],
            "rewritten_question": (
                rewrite["rewritten_question"]
            ),
            "expected": case["expected"],
            "retrieved": retrieved,
            "missing": sorted(expected - matched),
            "recall": len(matched) / len(expected),
            "rr": 1 / min(ranks) if ranks else 0.0,
            "latency": trace["retrieval_seconds"],
            "rewrite_seconds": rewrite["rewrite_seconds"],
            "trace": trace
        }

        rows.append(row)
        groups[case["category"]].append(row)

        if case["history"] or row["missing"]:

            print(
                case["id"],
                f"Recall={row['recall']:.2f}",
                f"RR={row['rr']:.2f}",
                "Missing:", row["missing"]
            )

    summary = {
        "configuration": config,
        **summarize(rows),
        "categories": {
            name: summarize(group)
            for name, group in groups.items()
        },
        "new_external_llm_api_calls": 0,
        "rewrite_source": "Cached actual model outputs"
    }

    (folder / f"{config.lower()}_details.json").write_text(
        json.dumps(rows, indent=2)
    )

    (folder / f"{config.lower()}_summary.json").write_text(
        json.dumps(summary, indent=2)
    )

    print(json.dumps(summary, indent=2))
