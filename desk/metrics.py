"""Metadata-only usage tracking and estimated LLM costs."""

import json
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path
from datetime import datetime, timezone


METRICS_FILE = Path("reports/llm_metrics.jsonl")


def calculate_cost(provider, input_tokens, output_tokens):
    """Return estimated USD cost or None if rates are unknown."""

    if input_tokens is None or output_tokens is None:
        return None

    prefix = provider.upper()

    input_rate = os.getenv(
        f"{prefix}_INPUT_USD_PER_1M", ""
    )

    output_rate = os.getenv(
        f"{prefix}_OUTPUT_USD_PER_1M", ""
    )

    if not input_rate or not output_rate:
        return None

    try:
        rates = [Decimal(input_rate), Decimal(output_rate)]

        if any(not rate.is_finite() or rate < 0 for rate in rates):
            return None

        cost = (
            Decimal(input_tokens) * rates[0]
            + Decimal(output_tokens) * rates[1]
        ) / Decimal("1000000")

        return float(cost)

    except (InvalidOperation, ValueError, TypeError):
        return None


def record_metrics(metrics):
    """Append operational metadata without prompts or secrets."""

    allowed_fields = {
        "request_id",
        "challenge",
        "provider",
        "model",
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "latency_seconds",
        "estimated_cost_usd",
        "attempts",
        "status",
        "error_type",
        "stop_reason",
        "simulated",
        "usage_complete",
        "ttft_seconds",
        "session_id",
        "turn",
        "estimated_input_tokens",
        "dropped_turns",
        "running_input_tokens",
        "running_output_tokens",
        "running_total_tokens",
        "unknown_usage_turns",
        "email_id",
        "repair_attempt",
        "prompt_version",
        "purpose",
        "rewrite_status",
        "rewrite_seconds",
        "evaluation_id",
        "retrieval_seconds",
        "retrieved_chunks",
        "retrieved_citations",
        "retrieved_context_tokens",
        "citation_validation",
        "citation_count",
        "citation_error",
        "abstained",
        "answer_status",
        "end_to_end_seconds",
    }

    record = {
        key: value
        for key, value in metrics.items()
        if key in allowed_fields
    }

    record["timestamp"] = datetime.now(
        timezone.utc
    ).isoformat()

    METRICS_FILE.parent.mkdir(
        parents=True, exist_ok=True
    )

    with METRICS_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")


def print_footer(metrics):
    """Display engineering metrics for success or failure."""

    print("\n--- DESK ENGINEERING METRICS ---")

    for key, value in metrics.items():
        if key == "estimated_cost_usd":
            value = (
                f"${value:.8f}"
                if value is not None
                else "Unknown - pricing or usage unavailable"
            )
        elif value is None:
            value = "Unknown"

        print(f"{key}: {value}")
