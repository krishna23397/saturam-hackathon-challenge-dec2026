"""CH05: Evidence-driven executive KPI visualisations."""

import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

REPORT = Path("reports/ch05")
CHARTS = Path("reports/charts")

CHARTS.mkdir(parents=True, exist_ok=True)


def load(name):
    return json.loads((REPORT / name).read_text())


ablation = load("final_retrieval_ablation.json")
quality = load("answer_evaluation_summary.json")
finops = load("final_finops.json")

configs = list(ablation.values())
names = [r["configuration"] for r in configs]

baseline = ablation["a0_baseline"]
final = ablation["a7-alt"]
always = ablation["a7"]

plt.rcParams.update({
    "figure.figsize": (12, 6),
    "figure.facecolor": "#F8FAFC",
    "axes.facecolor": "#FFFFFF",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "font.size": 11,
    "axes.titleweight": "bold"
})

BLUE = "#2563EB"
GREEN = "#059669"
PURPLE = "#7C3AED"
AMBER = "#D97706"
GRAY = "#94A3B8"


def save(name, subtitle):
    fig = plt.gcf()

    fig.text(
        0.02, 0.025,
        subtitle,
        fontsize=9,
        color="#475569"
    )

    plt.tight_layout(rect=[0, 0.07, 1, 1])

    path = CHARTS / f"ch05_{name}.png"

    plt.savefig(path, dpi=180, bbox_inches="tight")
    plt.close()

    print("Generated:", path)


# 1. Architecture evolution

plt.plot(
    names,
    [r["recall_at_5"] * 100 for r in configs],
    marker="o",
    linewidth=2.5,
    color=BLUE,
    label="Recall@5"
)

plt.plot(
    names,
    [r["mrr_at_5"] * 100 for r in configs],
    marker="s",
    linewidth=2,
    color=GREEN,
    label="MRR x 100"
)

plt.axhline(
    85, linestyle="--", color=AMBER,
    label="Recall acceptance target"
)

plt.ylim(65, 105)
plt.ylabel("Score (%)")
plt.title("Architecture Evolution | Measured Intelligence")
plt.legend()
plt.grid(alpha=0.2)

save(
    "architecture_evolution",
    "Source: 40-question retrieval ablation; "
    "10 configurations."
)


# 2. Retrieval latency

values = [
    r["average_retrieval_seconds"] * 1000
    for r in configs
]

bars = plt.bar(
    names,
    values,
    color=[
        GREEN if n == "A7-alt" else BLUE
        for n in names
    ]
)

plt.bar_label(bars, fmt="%.0f", padding=3)
plt.ylabel("Average retrieval latency (ms)")
plt.title("Performance Trade-offs Across Architectures")
plt.ylim(0, max(values) * 1.18)

save(
    "retrieval_latency",
    "Retrieval only; excludes generation and rewriting. "
    "Single-run measurements."
)


# 3. Business capability improvement

categories = list(final["categories"])

labels = [
    c.replace("_", " ").title()
    for c in categories
]

x = np.arange(len(categories))

plt.bar(
    x - 0.18,
    [
        baseline["categories"][c]["recall_at_5"] * 100
        for c in categories
    ],
    0.36,
    color=GRAY,
    label="Baseline"
)

plt.bar(
    x + 0.18,
    [
        final["categories"][c]["recall_at_5"] * 100
        for c in categories
    ],
    0.36,
    color=GREEN,
    label="Final"
)

plt.xticks(x, labels, rotation=15)
plt.ylim(0, 115)
plt.ylabel("Recall@5 (%)")
plt.title("Business Capability Expansion")
plt.legend()

save(
    "business_capabilities",
    "Source: golden retrieval dataset; "
    "category sizes range from 4 to 15."
)


# 4. Answer quality

metrics = {
    "Citation validation": quality["citation_pass_rate"],
    "Faithfulness": quality["faithful_rate"],
    "Completeness": quality["complete_rate"],
    "Business correctness": quality["business_correct_rate"],
    "Appropriate abstention":
        quality["appropriate_abstention_rate"],
    "Overall quality": quality["overall_quality_pass_rate"]
}

bars = plt.barh(
    list(metrics),
    [v * 100 for v in metrics.values()],
    color=[
        GREEN if v == 1 else AMBER
        for v in metrics.values()
    ]
)

plt.bar_label(bars, fmt="%.0f%%", padding=4)
plt.xlim(0, 115)
plt.xlabel("Pass rate (%)")
plt.title("Answer Quality | Original Full Benchmark")

save(
    "answer_quality",
    "40 answers; original benchmark preserved. "
    "Semantic quality assessed by LLM judge."
)


# 5. FinOps allocation

purposes = finops["by_purpose"]

labels = [
    "Answer generation",
    "Faithfulness evaluation",
    "Query rewriting"
]

values = [
    purposes["answer_generation"]["tokens"],
    purposes["faithfulness_judge"]["tokens"],
    purposes["query_rewrite"]["tokens"]
]

plt.pie(
    values,
    labels=labels,
    autopct="%1.2f%%",
    colors=[BLUE, PURPLE, AMBER],
    wedgeprops={"width": 0.40, "edgecolor": "white"}
)

plt.text(
    0, 0,
    f'{finops["total_tokens"]:,}\ntokens',
    ha="center",
    va="center",
    fontsize=18,
    fontweight="bold"
)

plt.title("AI FinOps | Token Allocation")

save(
    "finops_allocation",
    "Cumulative CH05 development and evaluation usage; "
    "monetary cost unknown."
)


# 6. Selective reranking

values = [
    always["average_retrieval_seconds"] * 1000,
    final["average_retrieval_seconds"] * 1000
]

reduction = (1 - values[1] / values[0]) * 100

bars = plt.bar(
    ["Always-on reranking", "Selective reranking"],
    values,
    color=[GRAY, GREEN],
    width=0.5
)

plt.bar_label(bars, fmt="%.1f ms", padding=5)
plt.ylim(0, max(values) * 1.25)
plt.ylabel("Retrieval latency (ms)")

plt.title(
    f"Selective Reranking | {reduction:.2f}% Lower Latency"
)

save(
    "selective_reranking",
    "A7 vs A7-alt: both achieved 100% recall "
    "and 0.9875 MRR."
)


# 7. Ranking quality vs latency

for r in configs:
    selected = r["configuration"] == "A7-alt"

    plt.scatter(
        r["average_retrieval_seconds"] * 1000,
        r["mrr_at_5"],
        color=GREEN if selected else BLUE,
        s=150 if selected else 70
    )

    plt.annotate(
        r["configuration"],
        (
            r["average_retrieval_seconds"] * 1000,
            r["mrr_at_5"]
        ),
        xytext=(5, 6),
        textcoords="offset points"
    )

plt.xlabel("Average retrieval latency (ms)")
plt.ylabel("Mean reciprocal rank")
plt.title("Architecture Decision | Ranking Quality vs Latency")
plt.grid(alpha=0.2)

save(
    "quality_latency_tradeoff",
    "A7-alt selected for ranking, coverage and governance; "
    "not minimum latency."
)


# 8. Evidence coverage

values = [
    baseline["complete_coverage"],
    final["complete_coverage"]
]

bars = plt.bar(
    ["Baseline", "Final governed RAG"],
    values,
    color=[GRAY, GREEN],
    width=0.5
)

plt.bar_label(bars, padding=5)
plt.ylim(0, 46)
plt.ylabel("Questions with complete evidence")
plt.title("Complete Evidence Coverage | 40 Questions")

save(
    "evidence_coverage",
    "Complete coverage requires every expected citation "
    "to appear in the retrieved set."
)


# 9. Engineering maturity

regression = (
    REPORT / "final_regression.txt"
).read_text()

match = re.search(
    r"Ran (\d+) tests in",
    regression
)

assert match, "Regression test count unavailable"

assert re.search(
    r"^OK\s*$",
    regression,
    re.MULTILINE
), "Regression suite not confirmed successful"

test_count = int(match.group(1))

bars = plt.bar(
    ["CH01", "CH02", "CH03", "CH04", "CH05"],
    [14, 32, 61, 73, test_count],
    color=[BLUE, BLUE, BLUE, BLUE, GREEN]
)

plt.bar_label(bars, padding=4)
plt.ylabel("Automated tests")
plt.ylim(0, max(96, test_count) * 1.18)
plt.title("Progressive Engineering Maturity")

save(
    "engineering_maturity",
    "CH01-04 historical release counts; "
    "CH05 from final regression log."
)


# Machine-readable executive KPI summary

summary = {
    "challenge": "CH05",
    "retrieval_configurations": len(configs),
    "golden_questions": final["questions"],
    "baseline_recall": baseline["recall_at_5"],
    "final_recall": final["recall_at_5"],
    "recall_improvement_percentage_points": round(
        (
            final["recall_at_5"]
            - baseline["recall_at_5"]
        ) * 100, 2
    ),
    "final_mrr": final["mrr_at_5"],
    "final_complete_coverage":
        final["complete_coverage"],
    "selective_reranking_latency_reduction_pct":
        round(reduction, 2),
    "original_answer_quality":
        quality["overall_quality_pass_rate"],
    "original_faithfulness":
        quality["faithful_rate"],
    "judge_assessed_business_correctness":
        quality["business_correct_rate"],
    "citation_pass_rate":
        quality["citation_pass_rate"],
    "automated_tests_passed": test_count,
    "finops": finops
}

destination = Path(
    "reports/CH05_KPI_SUMMARY.json"
)

destination.write_text(
    json.dumps(summary, indent=2)
)

print("\n=== EXECUTIVE KPI SUMMARY ===")
print(json.dumps(summary, indent=2))
print("\nExternal LLM calls: 0")
