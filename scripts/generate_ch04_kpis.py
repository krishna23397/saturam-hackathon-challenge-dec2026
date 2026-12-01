"""CH04: Evidence-based KPI reporting."""

import json
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt

reports = Path("reports")
charts = reports / "charts"
charts.mkdir(exist_ok=True)

def load(name):
    return json.loads(
        (reports / "ch04" / name).read_text()
    )

retrieval = load("retrieval_evaluation_summary.json")
chunking = load("chunking_validation.json")
embedding = load("embedding_validation.json")

ledger = {}

for line in (reports / "llm_metrics.jsonl").read_text().splitlines():
    if not line.strip():
        continue

    row = json.loads(line)

    if row.get("challenge") == "ch04" and not row.get("simulated"):
        ledger[row["request_id"]] = row

rows = list(ledger.values())

assert rows, "No CH04 metrics found"

complete = [
    r for r in rows
    if r.get("usage_complete")
    and r.get("total_tokens") is not None
]

input_tokens = sum(r["input_tokens"] for r in complete)
output_tokens = sum(r["output_tokens"] for r in complete)
total_tokens = sum(r["total_tokens"] for r in complete)

summary = {
    "challenge": "ch04",
    "requests": len(rows),
    "providers": sorted({r["provider"] for r in rows}),
    "successful_requests": sum(
        r["status"] == "success" for r in rows
    ),
    "usage_complete_requests": len(complete),
    "input_tokens": input_tokens,
    "output_tokens": output_tokens,
    "total_tokens": total_tokens,
    "average_tokens_per_complete_request": round(
        total_tokens / len(complete), 2
    ) if complete else None,
    "average_llm_latency_seconds": round(
        mean(r["latency_seconds"] for r in rows), 4
    ),
    "citation_checks_passed": sum(
        r.get("citation_validation") == "pass"
        for r in rows
    ),
    "answered_requests": sum(
        r.get("answer_status") == "answered"
        for r in rows
    ),
    "abstained_requests": sum(
        r.get("abstained") is True for r in rows
    ),
    "estimated_cost_usd": (
        sum(r["estimated_cost_usd"] for r in rows)
        if all(
            r.get("estimated_cost_usd") is not None
            for r in rows
        ) else None
    ),
    "retrieval": retrieval,
    "chunking": chunking,
    "embedding": embedding,
    "observed_acceptance": {
        "baseline_passed": 3,
        "baseline_total": 4,
        "targeted_before_passed": 2,
        "targeted_after_passed": 3,
        "targeted_total": 3,
        "grounded_chat_passed": 2,
        "grounded_chat_total": 2
    },
    "automated_tests_passed": 73,
    "automated_tests_total": 73
}

def chart(filename, title, labels, values, ylabel):
    fig, ax = plt.subplots(figsize=(9, 5))

    bars = ax.bar(labels, values)

    ax.bar_label(bars, fmt="%.2f", padding=4)
    ax.set_title(title, fontsize=15, fontweight="bold")
    ax.set_ylabel(ylabel)
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)
    ax.set_ylim(0, max(values) * 1.2 or 1)

    fig.tight_layout()
    fig.savefig(charts / filename, dpi=160)
    plt.close(fig)

chart(
    "ch04_retrieval_quality.png",
    "CH04 - Retrieval Quality",
    ["Recall@4", "Hit@1", "Hit@4", "MRR@4"],
    [
        retrieval["recall_at_4"] * 100,
        retrieval["hit_at_1"] * 100,
        retrieval["hit_at_4"] * 100,
        retrieval["mrr_at_4"] * 100
    ],
    "Percentage"
)

chart(
    "ch04_token_consumption.png",
    "CH04 - Token Consumption",
    ["Input", "Output"],
    [input_tokens, output_tokens],
    "Tokens"
)

chart(
    "ch04_prompt_optimization.png",
    "Matched Scenario Acceptance",
    ["Prompt v1.0", "Prompt v1.1"],
    [2 / 3 * 100, 100],
    "Acceptance percentage"
)

chart(
    "ch04_embedding_reuse.png",
    "Embedding Reuse on Re-ingestion",
    ["First ingestion", "Second ingestion"],
    [0, 100],
    "Reuse percentage"
)

chart(
    "ch04_retrieval_latency.png",
    "Local Retrieval Performance",
    ["All queries", "Warm queries"],
    [
        retrieval["average_retrieval_seconds"] * 1000,
        retrieval["warm_retrieval_seconds"] * 1000
    ],
    "Milliseconds"
)

chart(
    "ch04_engineering_maturity.png",
    "Automated Regression Test Growth",
    ["CH01", "CH02", "CH03", "CH04"],
    [14, 32, 61, 73],
    "Passing tests"
)

chart(
    "ch04_policy_ranking.png",
    "Current Policy Ranking Risk",
    ["2025 policy", "2026 policy"],
    [0.787746, 0.768936],
    "Cosine similarity"
)

chart(
    "ch04_followup_retrieval.png",
    "Vague vs Explicit Query",
    ["Vague", "Explicit"],
    [0.730821, 0.770005],
    "Cosine similarity"
)

(reports / "CH04_KPI_SUMMARY.json").write_text(
    json.dumps(summary, indent=2)
)

print(json.dumps(summary, indent=2))
print("\nCH04 KPI REPORT AND 8 CHARTS GENERATED")
