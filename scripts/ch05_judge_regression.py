"""CH05: Targeted evaluation context regression."""

import json

from pathlib import Path

from desk.faithfulness import evaluate_answer


report = Path("reports/ch05")

destination = (
    report / "judge_context_regression.json"
)

if destination.exists():
    raise SystemExit(
        "Regression report already exists."
    )

rows = [
    json.loads(line)
    for line in (
        report / "answer_evaluation.jsonl"
    ).read_text().splitlines()
    if line.strip()
]

assert len(rows) == 40

cases = {r["id"]: r for r in rows}

selected = [
    "G11", "G12",
    "G33", "G34",
    "G35", "G36"
]

results = []

for case_id in selected:

    row = cases[case_id]

    result, metrics = evaluate_answer(
        question=row["rewritten_question"],
        answer=row["answer"],
        retrieved=row["retrieved_evidence"],
        expected_facts=row["expected_facts"],
        evaluation_id=f"REG-{case_id}",
        as_of=row["retrieval_trace"]["as_of"]
    )

    passed = (
        result is not None
        and all(
            result[k]
            for k in [
                "faithful",
                "complete",
                "business_correct",
                "appropriate_abstention"
            ]
        )
    )

    results.append({
        "id": case_id,
        "type": "saved_answer_regression",
        "answer": row["answer"],
        "original_pass": row["quality_pass"],
        "new_pass": passed,
        "judge_result": result,
        "metrics": metrics
    })

    print(
        case_id,
        "BEFORE:", row["quality_pass"],
        "AFTER:", passed
    )

    print(json.dumps(result, indent=2))


# Negative controls ensure that trusted metadata
# does not become a blanket exception.

row = cases["G33"]

controls = [
    (
        "NEG-DATE",
        "As of December 15, 2026, opened items "
        "may be returned within 14 days. "
        "[returns_2026.md#1]"
    ),
    (
        "NEG-POLICY",
        "As of December 1, 2026, opened items "
        "may be returned within 60 days. "
        "[returns_2026.md#1]"
    )
]

for case_id, answer in controls:

    result, metrics = evaluate_answer(
        question=row["rewritten_question"],
        answer=answer,
        retrieved=row["retrieved_evidence"],
        expected_facts=row["expected_facts"],
        evaluation_id=case_id,
        as_of=row["retrieval_trace"]["as_of"]
    )

    passed = (
        result is not None
        and result["faithful"] is False
    )

    results.append({
        "id": case_id,
        "type": "negative_control",
        "answer": answer,
        "new_pass": passed,
        "judge_result": result,
        "metrics": metrics
    })

    print("\n", case_id)
    print(json.dumps(result, indent=2))
    print("PASS" if passed else "FAIL")


destination.write_text(
    json.dumps(results, indent=2)
)

print("\n=== REGRESSION SUMMARY ===")

print(
    "Passed:",
    sum(r["new_pass"] for r in results),
    "/", len(results)
)

print(
    "Known tokens:",
    sum(
        r["metrics"]["total_tokens"] or 0
        for r in results
    )
)

print(
    "Provider attempts:",
    sum(
        r["metrics"]["attempts"]
        for r in results
    )
)

assert all(
    r["new_pass"] for r in results
), "Regression requires review"

