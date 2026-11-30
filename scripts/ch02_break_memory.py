"""CH02-BR02: Live memory stress test and stretch."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from desk.memory import select_context
from desk.streaming import SYSTEM_PROMPT, stream_reply
from desk.metrics import record_metrics


load_dotenv()

provider = "azure"
model = os.environ["AZURE_OPENAI_MODEL"]

budget = 1024

output_dir = Path("reports/experiments/ch02")
output_dir.mkdir(parents=True, exist_ok=True)

history = []
results = []

first_fact = "ORCHID-7319"
second_fact = "COBALT-4826"

questions = [
    f"Our fictional customer reference is {first_fact}. "
    "Remember it. Reply only Noted.",

    f"Our fictional delivery reference is {second_fact}. "
    "Remember it. Reply only Noted.",
]

topics = [
    "inventory planning",
    "delivery delays",
    "customer communication",
    "order tracking",
    "warehouse operations",
    "product availability",
    "supplier coordination",
    "customer complaints",
    "returns management",
    "service quality",
]

for i in range(38):
    topic = topics[i % len(topics)]

    questions.append(
        f"Business discussion {i + 1}: "
        f"Give one practical tip about {topic}. "
        "Maximum 12 words."
    )


def run_turn(question, turn, pin=False):

    context = select_context(
        SYSTEM_PROMPT,
        history,
        question,
        budget=budget,
        pin_first=pin,
    )

    answer, metrics = stream_reply(
        provider,
        model,
        context["messages"],
        max_tokens=128,
    )

    metrics.update({
        "turn": turn,
        "estimated_input_tokens":
            context["estimated_input_tokens"],
        "dropped_turns": context["dropped_turns"],
    })

    record_metrics(metrics)

    result = {
        "turn": turn,
        "request_id": metrics["request_id"],
        "pin_first": pin,
        "question": question,
        "answer": answer,
        "status": metrics["status"],
        "input_tokens": metrics["input_tokens"],
        "output_tokens": metrics["output_tokens"],
        "total_tokens": metrics["total_tokens"],
        "estimated_input_tokens":
            context["estimated_input_tokens"],
        "dropped_turns": context["dropped_turns"],
        "latency_seconds": metrics["latency_seconds"],
        "ttft_seconds": metrics["ttft_seconds"],
        "first_fact_in_context": any(
            first_fact in m["content"]
            for m in context["messages"]
        ),
        "second_fact_in_context": any(
            second_fact in m["content"]
            for m in context["messages"]
        ),
    }

    results.append(result)

    (output_dir / "br02_results.json").write_text(
        json.dumps(results, indent=2) + "\n"
    )

    print(
        f"Turn {turn:02d} | "
        f"Tokens: {metrics['total_tokens']} | "
        f"Dropped: {context['dropped_turns']} | "
        f"Status: {metrics['status']} | "
        f"Answer: {answer}",
        flush=True,
    )

    return result


for turn, question in enumerate(questions, 1):

    result = run_turn(question, turn)

    if result["status"] != "success":
        raise SystemExit(
            "Experiment stopped. "
            "Partial evidence saved."
        )

    history.extend([
        {"role": "user", "content": question},
        {
            "role": "assistant",
            "content": result["answer"],
        },
    ])


# Official recall test after 40 completed turns.
recall = run_turn(
    "What delivery reference did I provide "
    "at the beginning? If unknown, say unknown.",
    41,
)

if recall["status"] != "success":
    raise SystemExit("Recall request incomplete or failed")


# Stretch: reuse the same history without another
# 40-turn conversation.
pinned = run_turn(
    "What customer reference did I provide "
    "at the beginning? If unknown, say unknown.",
    42,
    pin=True,
)

summary = {
    "completed_conversation_turns": len(history) // 2,
    "estimated_context_budget": budget,
    "total_request_turns": len(results),
    "known_total_tokens": sum(
        r["total_tokens"] or 0 for r in results
    ),
    "unknown_total_usage_records": sum(
        r["total_tokens"] is None for r in results
    ),
    "maximum_dropped_turns": max(
        r["dropped_turns"] for r in results
    ),
    "turn_2_fact_available_at_recall":
        recall["second_fact_in_context"],
    "turn_2_recall_correct":
        second_fact in recall["answer"],
    "stretch_status": pinned["status"],
    "first_fact_available_when_pinned":
        pinned["first_fact_in_context"],
    "pinned_first_turn_recall_correct":
        first_fact in pinned["answer"],
}

(output_dir / "br02_summary.json").write_text(
    json.dumps(summary, indent=2) + "\n"
)

print("\n===== MEMORY EXPERIMENT SUMMARY =====")
print(json.dumps(summary, indent=2))
