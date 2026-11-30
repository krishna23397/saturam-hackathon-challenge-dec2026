"""Generate deterministic AI engineering KPIs."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


parser = argparse.ArgumentParser()
parser.add_argument("--challenge", default="ch02")
args = parser.parse_args()

challenge = args.challenge.lower()

reports = Path("reports")
charts = reports / "charts"
charts.mkdir(parents=True, exist_ok=True)

ledger = reports / "llm_metrics.jsonl"

records = [
    json.loads(line)
    for line in ledger.read_text().splitlines()
    if line.strip()
]

# Filter challenge and exclude simulated requests.
records = [
    r for r in records
    if r.get("challenge") == challenge
    and not r.get("simulated", False)
]

# Prevent duplicate request IDs from inflating KPIs.
unique = {}

for r in records:
    unique[r["request_id"]] = r

records = list(unique.values())

if not records:
    raise SystemExit("No matching live metrics found")


def values(rows, key):
    return [
        r[key] for r in rows
        if isinstance(r.get(key), (int, float))
        and not isinstance(r[key], bool)
    ]


def average(rows, key):
    nums = values(rows, key)
    return round(mean(nums), 3) if nums else None


def summarize(rows):
    counts = Counter(r.get("status") for r in rows)

    known = values(rows, "total_tokens")
    costs = values(rows, "estimated_cost_usd")

    return {
        "requests": len(rows),
        "api_attempts": sum(
            r.get("attempts", 1) for r in rows
        ),
        "complete": counts["success"],
        "incomplete": counts["incomplete"],
        "failed": counts["failed"],
        "completion_rate_pct": round(
            counts["success"] / len(rows) * 100, 2
        ),
        "input_tokens": sum(
            values(rows, "input_tokens")
        ),
        "output_tokens": sum(
            values(rows, "output_tokens")
        ),
        "known_total_tokens": sum(known),
        "usage_complete_pct": round(
            sum(
                r.get("usage_complete") is True
                for r in rows
            ) / len(rows) * 100, 2
        ),
        "average_latency_seconds":
            average(rows, "latency_seconds"),
        "average_ttft_seconds":
            average(rows, "ttft_seconds"),
        "estimated_cost_usd":
            round(sum(costs), 6)
            if len(costs) == len(rows) else None,
    }


providers = sorted({
    r["provider"] for r in records
})

summary = {
    "challenge": challenge,
    "overall": summarize(records),
    "providers": {
        p: summarize([
            r for r in records
            if r["provider"] == p
        ])
        for p in providers
    },
}

plt.rcParams.update({
    "figure.dpi": 140,
    "font.size": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def save_chart(name):
    plt.tight_layout()
    plt.savefig(
        charts / f"{challenge}_{name}.png",
        bbox_inches="tight"
    )
    plt.close()


# Chart 1: Response reliability.
overall = summary["overall"]

plt.figure(figsize=(7, 4))
labels = ["Complete", "Incomplete", "Failed"]

counts = [
    overall["complete"],
    overall["incomplete"],
    overall["failed"],
]

bars = plt.bar(
    labels, counts,
    color=["#16857A", "#D99A28", "#C94C4C"]
)

plt.bar_label(bars)
plt.title("Desk | Response Reliability")
plt.ylabel("Request turns")
save_chart("reliability")


# Chart 2: Provider latency.
plt.figure(figsize=(7, 4))

for i, provider in enumerate(providers):

    data = summary["providers"][provider]

    for offset, key, color, label in [
        (-0.18, "average_ttft_seconds",
         "#3678B5", "TTFT"),
        (0.18, "average_latency_seconds",
         "#16857A", "Total latency"),
    ]:
        value = data[key]

        if value is not None:
            bar = plt.bar(
                i + offset, value,
                width=0.32,
                color=color,
                label=label if i == 0 else None
            )
            plt.bar_label(bar, fmt="%.2f")

plt.xticks(range(len(providers)), providers)
plt.ylabel("Seconds")
plt.title("Desk | Provider Performance")
plt.legend()
save_chart("model_performance")


# Chart 3: Token consumption by request.
plt.figure(figsize=(10, 4))

for key, label, color in [
    ("input_tokens", "Input tokens", "#3678B5"),
    ("output_tokens", "Output tokens", "#16857A"),
]:
    plt.plot(
        range(1, len(records) + 1),
        [r.get(key) for r in records],
        label=label,
        color=color,
        linewidth=1.8,
    )

plt.xlabel("Recorded request")
plt.ylabel("Tokens")
plt.title("Desk | Token Consumption")
plt.legend()
save_chart("token_consumption")


# Challenge 2 experiment-specific extensions.
if challenge == "ch02":

    folder = reports / "experiments/ch02"

    br01 = json.loads(
        (folder / "br01_results.json").read_text()
    )

    br02 = json.loads(
        (folder / "br02_results.json").read_text()
    )

    memory_summary = json.loads(
        (folder / "br02_summary.json").read_text()
    )

    trials = br01["trials"]

    parsed = sum(
        t["json_parseable"] for t in trials
    )

    summary["format_experiment"] = {
        "trials": len(trials),
        "json_parseable": parsed,
        "json_parse_rate_pct":
            round(parsed / len(trials) * 100, 2),
        "observed_formats": dict(Counter(
            t["detected_format"] for t in trials
        )),
        "known_total_tokens": sum(
            values(trials, "total_tokens")
        ),
        "average_latency_seconds":
            average(trials, "latency_seconds"),
    }

    summary["memory_experiment"] = memory_summary

    turns = [r for r in br02 if r["turn"] <= 40]

    # Chart 4: Context growth.
    plt.figure(figsize=(10, 4))

    plt.plot(
        [r["turn"] for r in turns],
        [r["input_tokens"] for r in turns],
        label="Actual input tokens",
        color="#3678B5",
    )

    plt.plot(
        [r["turn"] for r in turns],
        [r["estimated_input_tokens"] for r in turns],
        label="Estimated input tokens",
        color="#16857A",
    )

    plt.axhline(
        memory_summary["estimated_context_budget"],
        linestyle="--",
        color="#C94C4C",
        label="Estimated context budget",
    )

    plt.xlabel("Conversation turn")
    plt.ylabel("Tokens")
    plt.title("Desk | Context Growth and Stabilization")
    plt.legend()
    save_chart("context_growth")

    # Chart 5: Context eviction.
    plt.figure(figsize=(9, 4))

    plt.plot(
        [r["turn"] for r in br02],
        [r["dropped_turns"] for r in br02],
        color="#D99A28",
        linewidth=2,
    )

    plt.xlabel("Request turn")
    plt.ylabel("Excluded historical turns")
    plt.title("Desk | Context Eviction")
    save_chart("context_eviction")

    # Chart 6: Output format usability.
    plt.figure(figsize=(7, 4))

    complete = sum(
        t["status"] == "success" for t in trials
    )

    bars = plt.bar(
        ["Complete responses", "JSON parseable"],
        [complete, parsed],
        color=["#16857A", "#C94C4C"],
    )

    plt.bar_label(bars)
    plt.ylim(0, len(trials) + 1)
    plt.ylabel("Trials")
    plt.title("Desk | Output Usability Baseline")
    save_chart("format_consistency")


# Machine-readable report.
prefix = challenge.upper()

json_path = reports / f"{prefix}_KPI_SUMMARY.json"

json_path.write_text(
    json.dumps(summary, indent=2) + "\n"
)


# Human-readable GitHub report.
lines = [
    f"# {prefix} - AI Engineering KPI Report",
    "",
    "Generated from recorded live metrics.",
    "",
    "## Overall KPIs",
    "",
    "| Metric | Value |",
    "|---|---:|",
]

for key, value in overall.items():
    label = key.replace("_", " ").title()
    display = value if value is not None else "Unknown"
    lines.append(f"| {label} | {display} |")

lines.extend([
    "",
    "## Provider Comparison",
    "",
    "| Provider | Requests | Tokens | Avg TTFT | Avg latency |",
    "|---|---:|---:|---:|---:|",
])

for p, data in summary["providers"].items():
    lines.append(
        f"| {p} | {data['requests']} | "
        f"{data['known_total_tokens']} | "
        f"{data['average_ttft_seconds']} | "
        f"{data['average_latency_seconds']} |"
    )

if challenge == "ch02":
    lines.extend([
        "",
        "## Break-it Evidence",
        "",
        f"- JSON parse success: {parsed}/{len(trials)}.",
        "- Memory experiment:",
        f"  {memory_summary['completed_conversation_turns']}"
        " completed conversation turns.",
        "- Turn 2 recall correct: "
        f"{memory_summary['turn_2_recall_correct']}.",
        "- Pinned first-turn recall correct: "
        f"{memory_summary['pinned_first_turn_recall_correct']}.",
        "- Detailed evidence: [experiments](experiments/ch02/).",
    ])

lines.extend(["", "## Visual Evidence", ""])

for path in sorted(charts.glob(f"{challenge}_*.png")):
    lines.extend([
        f"![{path.stem}](charts/{path.name})",
        "",
    ])

lines.extend([
    "## Interpretation and Limitations",
    "",
    "- Simulated requests excluded.",
    "- Duplicate request IDs counted once.",
    "- Token totals represent recorded usage.",
    "- Provider workloads and sample sizes differ.",
    "- TTFT measures first visible text chunk.",
    "- Missing monetary cost is reported as unknown.",
    "- Context budget uses approximate token estimation.",
    "- No unbounded-history control run was performed.",
    "- KPI generation uses zero LLM API calls.",
])

md_path = reports / f"{prefix}_KPI_REPORT.md"

md_path.write_text("\n".join(lines) + "\n")

print(json.dumps(summary, indent=2))
print(f"\nGenerated: {json_path}")
print(f"Generated: {md_path}")
print(f"Charts: {charts}")
