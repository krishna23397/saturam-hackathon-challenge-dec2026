"""CH03: Deterministic KPI and chart generation."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path("reports/ch03")
EXP = Path("reports/experiments/ch03")
CHARTS = Path("reports/charts")

CHARTS.mkdir(parents=True, exist_ok=True)


def load(path):
    return json.loads(path.read_text())


def load_jsonl(path):
    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]


batch = load(ROOT / "batch_summary.json")
quality = load(ROOT / "evaluation_summary.json")
regression = load(EXP / "prompt_v1_1_regression.summary.json")
returns = load(EXP / "return_positive_validation.json")
policy = load(EXP / "br02_policy_without_rag_summary.json")

records = (
    load_jsonl(ROOT / "results.jsonl")
    + load_jsonl(ROOT / "needs_review.jsonl")
)

assert batch["batch_complete"]
assert len(records) == 30
assert len(returns) == 2
assert all(r["passed"] for r in returns)

BLUE = "#3568A8"
GREEN = "#26966B"
AMBER = "#D6A34C"

plt.rcParams.update({
    "figure.dpi": 140,
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def save(name):
    plt.tight_layout()
    plt.savefig(
        CHARTS / f"ch03_{name}.png",
        bbox_inches="tight",
    )
    plt.close()


def bar(name, title, labels, values, ylabel, maximum):

    plt.figure(figsize=(10, 5))

    bars = plt.bar(labels, values, color=BLUE)

    plt.title(title)
    plt.ylabel(ylabel)
    plt.ylim(0, maximum)
    plt.bar_label(bars, fmt="%.2f", padding=3)
    plt.xticks(rotation=15, ha="right")

    save(name)


# Chart 1: Field accuracy

fields = quality["field_accuracy"]

plt.figure(figsize=(10, 5))

values = [
    item["accuracy_pct"]
    for item in fields.values()
]

bars = plt.barh(
    [key.replace("_", " ").title() for key in fields],
    values,
    color=[
        GREEN if v == 100 else AMBER
        for v in values
    ],
)

plt.xlim(0, 115)
plt.xlabel("Accuracy (%)")
plt.title("CH03 | Baseline field-level accuracy")
plt.bar_label(bars, fmt="%.2f%%", padding=4)
plt.gca().invert_yaxis()

save("field_accuracy")


# Chart 2: Validation outcomes

bar(
    "validation_outcomes",
    "CH03 | Batch validation outcomes",
    ["First pass", "Repaired", "Needs review"],
    [
        batch["first_pass_valid"],
        batch["repaired_successfully"],
        batch["needs_review"],
    ],
    "Emails",
    35,
)


# Chart 3: Extraction quality

bar(
    "extraction_quality",
    "CH03 | Baseline extraction quality",
    [
        "Field accuracy",
        "Exact records",
        "Precision",
        "Recall",
        "Multi-intent",
    ],
    [
        quality["overall_field_accuracy_pct"],
        quality["exact_record_accuracy_pct"],
        quality["line_item_precision_pct"],
        quality["line_item_recall_pct"],
        quality["multi_intent_accuracy_pct"],
    ],
    "Percentage",
    115,
)


# Chart 4: Prompt improvement

count = regression["emails_tested"]

bar(
    "prompt_improvement",
    "CH03 | Targeted prompt regression",
    ["v1.0 baseline", "v1.1 improved"],
    [
        100 * regression["baseline_passed"] / count,
        100 * regression["improved_passed"] / count,
    ],
    "Pass rate (%)",
    115,
)


# Chart 5: Token consumption

plt.figure(figsize=(12, 5))

ids = [r["email_id"] for r in records]
inputs = [r["input_tokens"] for r in records]
outputs = [r["output_tokens"] for r in records]

plt.bar(ids, inputs, label="Input", color=BLUE)

plt.bar(
    ids,
    outputs,
    bottom=inputs,
    label="Output",
    color=GREEN,
)

plt.title("CH03 | Baseline tokens per email")
plt.ylabel("Tokens")
plt.xticks(rotation=90)
plt.legend()

save("token_consumption")


# Chart 6: Latency distribution

plt.figure(figsize=(10, 5))

plt.hist(
    [r["latency_seconds"] for r in records],
    bins=8,
    color=BLUE,
    edgecolor="white",
)

plt.axvline(
    batch["average_latency_seconds"],
    color=GREEN,
    linestyle="--",
    label="Mean",
)

plt.axvline(
    quality["p95_latency_seconds"],
    color=AMBER,
    linestyle="--",
    label="P95",
)

plt.title("CH03 | Batch latency distribution")
plt.xlabel("Seconds")
plt.ylabel("Emails")
plt.legend()

save("latency_distribution")


# Chart 7: SKU grounding

bar(
    "sku_grounding",
    "CH03 | SKU grounding checks",
    [
        "Checked SKUs",
        "Invalid SKUs",
        "Unsupported SKUs",
        "Invented SKUs",
    ],
    [
        quality["sku_references_checked"],
        len(quality["invalid_catalog_skus"]),
        len(quality["unsupported_source_skus"]),
        quality["description_only_sku_inventions"],
    ],
    "Count",
    12,
)


# Chart 8: Engineering maturity

bar(
    "engineering_maturity",
    "Desk | Cumulative passing automated tests",
    ["CH01", "CH02", "CH03"],
    [14, 32, 61],
    "Passing tests",
    70,
)


# Reconcile actual API consumption

ledger = load_jsonl(
    Path("reports/llm_metrics.jsonl")
)

policy_ids = {
    policy["request_id"],
    policy["initial_cli_input_issue"]["request_id"],
}

selected = {}

for row in ledger:

    if row.get("simulated"):
        continue

    if (
        row.get("challenge") == "ch03"
        or row.get("request_id") in policy_ids
    ):

        request_id = row.get("request_id")

        if request_id:
            selected[request_id] = row

calls = list(selected.values())

summary = {
    "challenge": "ch03",
    "baseline_batch": batch,
    "baseline_quality": quality,
    "prompt_regression": regression,
    "positive_return_tests_passed": sum(
        r["passed"] for r in returns
    ),
    "positive_return_tests_total": len(returns),
    "policy_experiment": policy,
    "automated_tests_passed": 61,
    "automated_tests_total": 61,
    "test_count_source": "Observed terminal result",
    "repair_test_method": "Mocked provider responses",
    "ledger_api_attempts": sum(
        r.get("attempts", 1) for r in calls
    ),
    "ledger_known_input_tokens": sum(
        r.get("input_tokens") or 0 for r in calls
    ),
    "ledger_known_output_tokens": sum(
        r.get("output_tokens") or 0 for r in calls
    ),
    "ledger_known_total_tokens": sum(
        r.get("total_tokens") or 0 for r in calls
    ),
    "ledger_usage_complete_pct": (
        round(
            100 * sum(
                bool(r.get("usage_complete"))
                for r in calls
            ) / len(calls),
            2,
        )
        if calls else None
    ),
    "estimated_cost_usd": None,
    "report_generation_llm_calls": 0,
}

Path("reports/CH03_KPI_SUMMARY.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print("PASS: Eight CH03 KPI charts generated")
print("PASS: Consolidated KPI summary generated")

print(json.dumps({
    "ledger_api_attempts": summary["ledger_api_attempts"],
    "ledger_known_total_tokens": summary["ledger_known_total_tokens"],
    "ledger_usage_complete_pct": summary["ledger_usage_complete_pct"],
    "report_generation_llm_calls": 0,
}, indent=2))
