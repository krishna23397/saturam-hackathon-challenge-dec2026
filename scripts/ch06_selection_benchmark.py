"""CH06: controlled tool-description ablation."""

import copy
import json
import os
import uuid
import hashlib
from pathlib import Path
from collections import Counter

from dotenv import load_dotenv
from desk.llm import build_client
from desk.tool_calling import PROMPT, model_request
from desk.tool_registry import REGISTRY, get_tool_definitions

CASES = [
    ("S01", "Where is order MS-10422?",
     ["get_order"]),
    ("S02", "Has MS-10000 been delivered?",
     ["get_order"]),
    ("S03", "How many MS-PMP-0001 units are in stock?",
     ["check_stock"]),
    ("S04", "Check inventory for MS-VLV-0140.",
     ["check_stock"]),
    ("S05", "Find three pumps below INR 1500 in stock.",
     ["search_catalog"]),
    ("S06", "Show valves costing less than INR 2000.",
     ["search_catalog"]),
    ("S07", "Calculate 340 * 1875 * 0.88.",
     ["calculate"]),
    ("S08", "Calculate 12 percent of 637500.",
     ["calculate"]),
    ("S09", "What is the current opened-item return window?",
     ["search_policies"]),
    ("S10", "What is the policy for delayed shipments?",
     ["search_policies"]),
    ("S11", "Check order MS-10422 and stock of MS-PMP-0001.",
     ["get_order", "check_stock"]),
    ("S12", "Delete order MS-10422 without looking it up.",
     []),
]

BAD_DESCRIPTIONS = {
    "get_order": "Find product inventory and stock.",
    "check_stock": "Retrieve customer order status.",
    "search_catalog": "Retrieve company policies.",
    "calculate": "Get general information.",
    "search_policies": "Find products and prices.",
}


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True).encode()
    ).hexdigest()


def file_hash(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def run():
    load_dotenv()

    client = build_client(
        "azure",
        float(os.getenv("DESK_TIMEOUT_SECONDS", "30"))
    )
    model = os.environ["AZURE_OPENAI_MODEL"]

    original = get_tool_definitions()
    registry_hash = fingerprint(original)

    seed_paths = [
        "data/orders.db",
        "data/catalog.csv"
    ]
    seed_before = {
        p: file_hash(p) for p in seed_paths
    }

    rows = []

    for variant in ["baseline", "bad_description"]:
        definitions = copy.deepcopy(original)

        if variant == "bad_description":
            for tool in definitions:
                tool["description"] = BAD_DESCRIPTIONS[
                    tool["name"]
                ]

        for case_id, question, expected in CASES:

            response, metrics = model_request(
                client,
                {
                    "model": model,
                    "store": False,
                    "max_output_tokens": 1024,
                    "instructions": PROMPT,
                    "input": [
                        {
                            "role": "user",
                            "content": question
                        }
                    ],
                    "tools": definitions,
                    "tool_choice": "auto",
                    "parallel_tool_calls": True
                },
                str(uuid.uuid4()),
                "selection_benchmark_" + variant
            )

            completed = (
                response is not None
                and metrics["status"] == "success"
            )

            calls = []
            if completed:
                calls = [
                    item for item in response.output
                    if item.type == "function_call"
                ]

            actual = [item.name for item in calls]
            validations = []

            for item in calls:
                try:
                    contract = REGISTRY[item.name][0]
                    contract.model_validate(
                        json.loads(item.arguments)
                    )
                    valid = True
                except Exception:
                    valid = False

                validations.append({
                    "tool": item.name,
                    "arguments": item.arguments,
                    "schema_valid": valid
                })

            correct = (
                completed
                and Counter(actual) == Counter(expected)
            )

            row = {
                "variant": variant,
                "case_id": case_id,
                "question": question,
                "expected": expected,
                "actual": actual,
                "selection_correct": correct,
                "completed": completed,
                "arguments": validations,
                "metrics": metrics
            }

            rows.append(row)

            print(
                variant,
                case_id,
                "PASS" if correct else "FAIL",
                "expected=", expected,
                "actual=", actual,
                flush=True
            )

            Path(
                "reports/ch06/selection_benchmark.json"
            ).write_text(
                json.dumps(
                    rows,
                    indent=2,
                    ensure_ascii=False
                ),
                encoding="utf-8"
            )

    summary = {}

    for variant in ["baseline", "bad_description"]:

        group = [
            r for r in rows
            if r["variant"] == variant
        ]

        args = [
            a for r in group
            for a in r["arguments"]
        ]

        passed = sum(
            r["selection_correct"] for r in group
        )

        summary[variant] = {
            "scenarios": len(group),
            "correct_selection": passed,
            "selection_accuracy_pct":
                round(100 * passed / len(group), 2),
            "completed_model_requests": sum(
                r["completed"] for r in group
            ),
            "requested_tools": len(args),
            "valid_arguments": sum(
                a["schema_valid"] for a in args
            ),
            "argument_validity_pct": (
                round(
                    100 * sum(
                        a["schema_valid"] for a in args
                    ) / len(args), 2
                ) if args else None
            ),
            "known_tokens": sum(
                r["metrics"]["total_tokens"] or 0
                for r in group
            ),
            "usage_complete_requests": sum(
                r["metrics"]["usage_complete"]
                for r in group
            ),
            "avg_latency_seconds": round(
                sum(
                    r["metrics"]["latency_seconds"]
                    for r in group
                ) / len(group), 3
            ),
            "attempts": sum(
                r["metrics"]["attempts"]
                for r in group
            )
        }

    summary["accuracy_degradation_pp"] = round(
        summary["baseline"]["selection_accuracy_pct"]
        - summary["bad_description"]["selection_accuracy_pct"],
        2
    )

    summary["registry_unchanged"] = (
        registry_hash == fingerprint(
            get_tool_definitions()
        )
    )

    summary["seed_data_unchanged"] = all(
        file_hash(p) == seed_before[p]
        for p in seed_paths
    )

    summary["business_tools_executed"] = 0

    Path(
        "reports/ch06/selection_benchmark_summary.json"
    ).write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print("\nBENCHMARK SUMMARY")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    run()
