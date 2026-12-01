"""CH05: Generate actual rewrites without gold leakage."""

import json
import hashlib
from pathlib import Path

from desk.query_rewriter import rewrite_query

golden = Path(
    "evals/retrieval/ch05_golden.json"
)

cases = json.loads(golden.read_text())

manifest = json.loads(
    Path(
        "reports/ch05/golden_dataset_manifest.json"
    ).read_text()
)

assert hashlib.sha256(
    golden.read_bytes()
).hexdigest() == manifest["dataset_sha256"]

output = Path(
    "reports/ch05/query_rewrites.json"
)

if output.exists():
    raise FileExistsError(
        "Rewrite results already exist. "
        "Preserve them before running again."
    )

rows = []

for case in cases:

    rewritten, metrics = rewrite_query(
        question=case["question"],
        history=case["history"],
        evaluation_id=case["id"]
    )

    row = {
        "id": case["id"],
        "original_question": case["question"],
        "rewritten_question": rewritten,
        "rewrite_status": metrics["rewrite_status"],
        "rewrite_seconds": metrics["rewrite_seconds"],
        "request_id": metrics.get("request_id"),
        "provider_attempts": metrics.get("attempts", 0),
        "input_tokens": metrics.get("input_tokens"),
        "output_tokens": metrics.get("output_tokens"),
        "total_tokens": metrics.get("total_tokens"),
        "usage_complete": metrics.get("usage_complete"),
        "estimated_cost_usd": metrics.get(
            "estimated_cost_usd"
        )
    }

    rows.append(row)

    if case["history"]:

        print("\nCase:", case["id"])
        print("Original:", case["question"])
        print("Rewritten:", rewritten)
        print("Status:", row["rewrite_status"])
        print("Tokens:", row["total_tokens"])
        print("Latency:", row["rewrite_seconds"])

output.write_text(
    json.dumps(
        {
            "dataset_sha256": manifest["dataset_sha256"],
            "results": rows
        },
        indent=2
    )
)

called = [
    r for r in rows
    if r["request_id"] is not None
]

known_tokens = [
    r["total_tokens"] for r in called
    if r["total_tokens"] is not None
]

summary = {
    "questions": len(rows),
    "rewrite_requests": len(called),
    "provider_attempts": sum(
        r["provider_attempts"] for r in called
    ),
    "skipped": sum(
        r["rewrite_status"] == "skipped"
        for r in rows
    ),
    "successful_rewrites": sum(
        r["rewrite_status"] == "rewritten"
        for r in rows
    ),
    "fallbacks": sum(
        r["rewrite_status"] == "fallback_original"
        for r in rows
    ),
    "known_total_tokens": sum(known_tokens),
    "complete_usage_requests": sum(
        r["usage_complete"] is True
        for r in called
    )
}

Path(
    "reports/ch05/rewrite_summary.json"
).write_text(
    json.dumps(summary, indent=2)
)

print("\n=== REWRITE SUMMARY ===")
print(json.dumps(summary, indent=2))
