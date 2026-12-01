"""CH05: End-to-end answer quality benchmark."""

import json
import hashlib

from pathlib import Path
from datetime import date
from collections import defaultdict
from statistics import mean
from time import perf_counter

from desk.advanced_rag import ask_advanced
from desk.faithfulness import evaluate_answer
from desk.metrics import record_metrics


REPORT_DIR = Path("reports/ch05")

GOLDEN_FILE = Path(
    "evals/retrieval/ch05_golden.json"
)

EXPECTED_HASH = (
    "b4d52e6cd103b6ac6954f565e5e513162e"
    "20d48b98a94a91fe627e7dd08debe5"
)

RESULT_FILE = REPORT_DIR / "answer_evaluation.jsonl"
SUMMARY_FILE = REPORT_DIR / "answer_evaluation_summary.json"

METRICS = [
    "faithful",
    "complete",
    "business_correct",
    "appropriate_abstention"
]


def sha256(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def summarize(rows):

    total = len(rows)

    def rate(predicate):
        return round(
            sum(predicate(r) for r in rows) / total,
            4
        ) if total else None

    generation = [
        r["generation_metrics"]
        for r in rows
    ]

    judge = [
        r["judge_metrics"]
        for r in rows
        if r["judge_metrics"] is not None
    ]

    all_requests = generation + judge

    summary = {
        "questions_evaluated": total,

        "citation_pass_rate": rate(
            lambda r: r["generation_metrics"].get(
                "citation_validation"
            ) == "pass"
        ),

        "judge_valid_rate": rate(
            lambda r: r["judge_result"] is not None
        ),

        "overall_quality_pass_rate": rate(
            lambda r: r["quality_pass"]
        ),

        "overall_quality_pass_count": sum(
            r["quality_pass"] for r in rows
        ),

        "generation_tokens": sum(
            m.get("total_tokens") or 0
            for m in generation
        ),

        "judge_tokens": sum(
            m.get("total_tokens") or 0
            for m in judge
        ),

        "total_known_tokens": sum(
            m.get("total_tokens") or 0
            for m in all_requests
        ),

        "logical_requests": len(all_requests),

        "provider_attempts": sum(
            m.get("attempts", 0)
            for m in all_requests
        ),

        "usage_complete_requests": sum(
            bool(m.get("usage_complete"))
            for m in all_requests
        ),

        "average_retrieval_seconds": round(
            mean(
                m["retrieval_seconds"]
                for m in generation
            ), 4
        ) if generation else None,

        "average_generation_seconds": round(
            mean(
                m["latency_seconds"]
                for m in generation
            ), 4
        ) if generation else None,

        "average_end_to_end_seconds": round(
            mean(
                m["end_to_end_seconds"]
                for m in generation
            ), 4
        ) if generation else None,

        "average_judge_seconds": round(
            mean(
                m["latency_seconds"]
                for m in judge
            ), 4
        ) if judge else None
    }

    for metric in METRICS:

        summary[metric + "_rate"] = rate(
            lambda r: (
                r["judge_result"] is not None
                and r["judge_result"][metric]
            )
        )

    costs = [
        m.get("estimated_cost_usd")
        for m in all_requests
    ]

    summary["estimated_cost_usd"] = (
        round(sum(costs), 8)
        if costs
        and all(c is not None for c in costs)
        else None
    )

    return summary


def main():

    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    if RESULT_FILE.exists() or SUMMARY_FILE.exists():

        raise SystemExit(
            "Existing evaluation found. "
            "Preserve it before starting another run."
        )

    dataset_hash = sha256(GOLDEN_FILE)

    assert dataset_hash == EXPECTED_HASH, (
        "Golden dataset has changed"
    )

    cases = json.loads(
        GOLDEN_FILE.read_text()
    )

    assert len(cases) == 40

    rewrite_cache = json.loads(
        (REPORT_DIR / "query_rewrites.json").read_text()
    )

    assert rewrite_cache["dataset_sha256"] == dataset_hash

    rewrites = {
        row["id"]: row
        for row in rewrite_cache["results"]
    }

    assert len(rewrites) == 40

    assert set(rewrites) == {
        case["id"] for case in cases
    }

    for case in cases:

        cached = rewrites[case["id"]]

        assert cached["original_question"] == case["question"]

        assert cached["rewrite_status"] in {
            "skipped", "rewritten", "unchanged"
        }

        assert cached["rewritten_question"].strip()

    start = perf_counter()
    rows = []

    with RESULT_FILE.open("x") as output:

        for index, case in enumerate(cases, 1):

            case_id = case["id"]

            answer, generation, retrieved, trace = (
                ask_advanced(
                    question=case["question"],
                    history=case.get("history", []),
                    cached_rewrite=rewrites[
                        case_id
                    ]["rewritten_question"],
                    evaluation_id=case_id,
                    as_of=date(2026, 12, 1)
                )
            )

            record_metrics(generation)

            judge_result = None
            judge_metrics = None

            if generation["answer_status"] in {
                "answered", "abstained"
            }:

                judge_result, judge_metrics = (
                    evaluate_answer(
                        question=trace[
                            "rewritten_question"
                        ],
                        answer=answer,
                        retrieved=retrieved,
                        expected_facts=case[
                            "expected_facts"
                        ],
                        evaluation_id=case_id,
                        as_of=trace["as_of"]
                    )
                )

            quality_pass = (
                generation["citation_validation"]
                == "pass"
                and judge_result is not None
                and all(
                    judge_result[key]
                    for key in METRICS
                )
            )

            row = {
                "id": case_id,
                "category": case["category"],
                "question": case["question"],
                "rewritten_question": trace[
                    "rewritten_question"
                ],
                "expected_facts": case[
                    "expected_facts"
                ],
                "expected_citations": case["expected"],
                "answer": answer,
                "retrieved_evidence": [
                    {
                        "citation": c["citation"],
                        "text": c["text"]
                    }
                    for c in retrieved
                ],
                "generation_metrics": generation,
                "judge_result": judge_result,
                "judge_metrics": judge_metrics,
                "quality_pass": quality_pass,
                "retrieval_trace": trace
            }

            rows.append(row)

            output.write(
                json.dumps(row) + "\n"
            )

            output.flush()

            print(
                f"[{index:02d}/40] "
                f"{case_id} | "
                f"{case['category']} | "
                f"{'PASS' if quality_pass else 'FAIL'}",
                flush=True
            )

            if not quality_pass:

                print(
                    "  Answer:",
                    answer,
                    flush=True
                )

                print(
                    "  Judge:",
                    json.dumps(judge_result),
                    flush=True
                )

            # Stop on infrastructure or evaluator failure.
            # Business-quality failures remain in the benchmark.
            if (
                generation["status"] != "success"
                or (
                    generation["answer_status"]
                    in {"answered", "abstained"}
                    and judge_result is None
                )
            ):

                print(
                    "Evaluation stopped for "
                    "provider/evaluator review."
                )

                break

    summary = summarize(rows)

    summary["dataset_sha256"] = dataset_hash
    summary["benchmark_complete"] = len(rows) == 40

    summary["wall_clock_seconds"] = round(
        perf_counter() - start,
        4
    )

    summary["retrieval_configuration"] = "A7-alt"
    summary["cached_query_rewrites"] = True

    groups = defaultdict(list)

    for row in rows:
        groups[row["category"]].append(row)

    summary["by_category"] = {
        category: summarize(group)
        for category, group in groups.items()
    }

    summary["failed_cases"] = [
        r["id"]
        for r in rows
        if not r["quality_pass"]
    ]

    SUMMARY_FILE.write_text(
        json.dumps(summary, indent=2)
    )

    print("\n=== ANSWER QUALITY SUMMARY ===")
    print(json.dumps(summary, indent=2))

    if not summary["benchmark_complete"]:
        raise SystemExit(
            "Incomplete benchmark. Review saved results."
        )


if __name__ == "__main__":
    main()
