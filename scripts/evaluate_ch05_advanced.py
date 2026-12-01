"""CH05: Incremental retrieval ablation evaluation."""

import json
import hashlib
from pathlib import Path
from statistics import mean
from collections import defaultdict

from desk.advanced_retrieval import (
    AdvancedRetriever,
    get_reranker
)

folder = Path("reports/ch05")

golden = Path("evals/retrieval/ch05_golden.json")

manifest = json.loads(
    (folder / "golden_dataset_manifest.json").read_text()
)

assert hashlib.sha256(
    golden.read_bytes()
).hexdigest() == manifest["dataset_sha256"]

for filename, expected_hash in manifest["source_hashes"].items():

    actual_hash = hashlib.sha256(
        Path(filename).read_bytes()
    ).hexdigest()

    assert actual_hash == expected_hash, filename

cases = json.loads(golden.read_text())

assert len(cases) == 40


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
            mean(r["hit_at_1"] for r in rows), 4
        ),
        "hit_at_5": round(
            mean(r["rr"] > 0 for r in rows), 4
        ),
        "complete_coverage": sum(
            r["recall"] == 1 for r in rows
        ),
        "average_retrieval_seconds": round(
            mean(r["latency"] for r in rows), 4
        )
    }


policy_engine = AdvancedRetriever(
    include_catalog=False
)

full_engine = AdvancedRetriever(
    include_catalog=True
)

# Load model before timing warm reranking.
get_reranker()

configs = [
    (
        "A1",
        "Structure-aware policy chunks",
        policy_engine,
        False,
        False
    ),
    (
        "A2",
        "Add catalog coverage",
        full_engine,
        False,
        False
    ),
    (
        "A3",
        "Add BM25 and RRF",
        full_engine,
        True,
        False
    ),
    (
        "A4",
        "Add cross-encoder reranking",
        full_engine,
        True,
        True
    )
]

summaries = []

for name, description, engine, hybrid, rerank in configs:

    print(f"\n=== {name}: {description} ===")

    # Warm-up outside measured evaluation.
    engine.retrieve(
        "What is the warranty period?",
        hybrid=hybrid,
        rerank=rerank
    )

    rows = []
    groups = defaultdict(list)

    for case in cases:

        results, trace = engine.retrieve(
            case["question"],
            top_k=5,
            hybrid=hybrid,
            rerank=rerank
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
            "expected": case["expected"],
            "retrieved": retrieved,
            "missing": sorted(expected - matched),
            "recall": len(matched) / len(expected),
            "rr": 1 / min(ranks) if ranks else 0.0,
            "hit_at_1": int(
                bool(retrieved)
                and retrieved[0] in expected
            ),
            "latency": trace["retrieval_seconds"],
            "trace": trace
        }

        rows.append(row)
        groups[case["category"]].append(row)

        print(
            case["id"],
            f"Recall={row['recall']:.2f}",
            f"RR={row['rr']:.2f}"
        )

    summary = {
        "configuration": name,
        "description": description,
        **summarize(rows),
        "indexed_chunks": len(engine.chunks),
        "index_build_seconds": engine.build_seconds,
        "categories": {
            key: summarize(group)
            for key, group in groups.items()
        },
        "external_llm_api_calls": 0
    }

    summaries.append(summary)

    (folder / f"{name.lower()}_details.json").write_text(
        json.dumps(rows, indent=2)
    )

    (folder / f"{name.lower()}_summary.json").write_text(
        json.dumps(summary, indent=2)
    )

baseline = json.loads(
    (folder / "a0_baseline_summary.json").read_text()
)

all_results = [baseline] + summaries

(folder / "ablation_intermediate.json").write_text(
    json.dumps(all_results, indent=2)
)

print("\n=== INTERMEDIATE ABLATION TABLE ===")

print(
    f"{'Config':<8}"
    f"{'Recall@5':<14}"
    f"{'MRR@5':<12}"
    f"{'Hit@1':<12}"
    f"{'Avg ms':<12}"
)

for row in all_results:

    print(
        f"{row['configuration']:<8}"
        f"{row['recall_at_5']:<14.2%}"
        f"{row['mrr_at_5']:<12.4f}"
        f"{row['hit_at_1']:<12.2%}"
        f"{row['average_retrieval_seconds']*1000:<12.1f}"
    )

print("\nExternal LLM API calls: 0")
