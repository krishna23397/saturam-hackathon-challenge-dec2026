"""CH03: Deterministic extraction quality evaluation."""

import csv
import json
import hashlib

from pathlib import Path
from collections import Counter
from math import ceil

from desk.schemas import OrderRequest


ROOT = Path("reports/ch03")

GROUND_TRUTH = Path(
    "evals/ground_truth/ch03_order_requests.json"
)

FIELDS = [
    "customer",
    "intent",
    "additional_intents",
    "other_request_types",
    "line_items",
    "order_references",
    "requested_date",
    "urgency",
]

LINE_FIELDS = [
    "sku",
    "description",
    "quantity",
    "unit",
    "request_type",
]


def percentage(numerator, denominator):

    if not denominator:
        return None

    return round(
        100 * numerator / denominator, 2
    )


def normalize(value):

    if isinstance(value, str):
        return " ".join(
            value.strip().casefold().split()
        )

    return value


def line_key(item):

    return tuple(
        normalize(item.get(field))
        for field in LINE_FIELDS
    )


def normalize_field(field, value):

    if field == "line_items":
        return Counter(
            line_key(item) for item in value
        )

    if field in {
        "additional_intents",
        "other_request_types",
        "order_references",
    }:
        return {
            normalize(item) for item in value
        }

    return normalize(value)


def load_jsonl(path):

    return [
        json.loads(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]


def evaluate():

    truth = json.loads(
        GROUND_TRUTH.read_text()
    )

    assert truth["review_status"] == "approved"
    assert len(truth["records"]) == 15

    valid = load_jsonl(
        ROOT / "results.jsonl"
    )

    review = load_jsonl(
        ROOT / "needs_review.jsonl"
    )

    all_results = valid + review

    actual = {
        row["email_id"]: row
        for row in all_results
    }

    expected_ids = {
        path.stem
        for path in Path("data/emails").glob("*.txt")
    }

    assert len(all_results) == 30
    assert len(actual) == 30
    assert set(actual) == expected_ids

    for row in valid:

        assert row["status"] == "valid"

        OrderRequest.model_validate(
            row["data"]
        )

    for row in review:
        assert row["status"] == "needs_review"

    correct = Counter()
    line_correct = Counter()
    line_denominator = 0

    exact_records = 0

    multi_total = 0
    multi_correct = 0

    true_positive = 0
    predicted_lines = 0
    expected_lines = 0

    mismatches = []
    details = []

    for record in truth["records"]:

        email_id = record["email_id"]

        source = Path("data/emails") / (
            email_id + ".txt"
        )

        fingerprint = hashlib.sha256(
            source.read_bytes()
        ).hexdigest()

        assert fingerprint == record["source_sha256"], (
            f"Source changed: {email_id}"
        )

        expected = record["expected"]

        result = actual[email_id]

        observed = (
            result["data"]
            if result["status"] == "valid"
            else None
        )

        field_results = {}

        for field in FIELDS:

            match = (
                observed is not None
                and normalize_field(
                    field, expected[field]
                )
                == normalize_field(
                    field, observed[field]
                )
            )

            field_results[field] = match

            correct[field] += int(match)

            if not match:

                mismatches.append({
                    "email_id": email_id,
                    "field": field,
                    "expected": expected[field],
                    "actual": (
                        observed[field]
                        if observed is not None
                        else None
                    ),
                })

        exact_records += int(
            all(field_results.values())
        )

        if expected["additional_intents"]:

            multi_total += 1

            multi_correct += int(
                field_results["intent"]
                and field_results["additional_intents"]
                and field_results["other_request_types"]
            )

        expected_items = expected["line_items"]

        observed_items = (
            observed["line_items"]
            if observed is not None
            else []
        )

        expected_counter = Counter(
            line_key(item)
            for item in expected_items
        )

        observed_counter = Counter(
            line_key(item)
            for item in observed_items
        )

        true_positive += sum(
            (expected_counter & observed_counter).values()
        )

        expected_lines += len(expected_items)
        predicted_lines += len(observed_items)

        # Current labelled dataset has at most one
        # product line per email. Field scoring below
        # intentionally uses that dataset assumption.
        assert len(expected_items) <= 1

        if expected_items:

            line_denominator += 1

            for field in LINE_FIELDS:

                match = (
                    len(observed_items) == 1
                    and normalize(
                        expected_items[0][field]
                    )
                    == normalize(
                        observed_items[0][field]
                    )
                )

                line_correct[field] += int(match)

        details.append({
            "email_id": email_id,
            "field_matches": field_results,
            "exact_record_match": all(
                field_results.values()
            ),
        })

    # Catalog validation across all 30 emails.

    with Path("data/catalog.csv").open() as file:

        catalog = {
            row["sku"].strip().upper()
            for row in csv.DictReader(file)
        }

    sku_count = 0
    invalid_skus = []
    unsupported_skus = []

    description_email_ids = {
        "email_05",
        "email_11",
        "email_17",
        "email_23",
        "email_29",
    }

    description_valid = 0
    description_sku_inventions = 0

    for result in valid:

        email_id = result["email_id"]

        source_text = (
            Path("data/emails")
            / (email_id + ".txt")
        ).read_text()

        if email_id in description_email_ids:
            description_valid += 1

        invented_in_email = False

        for item in result["data"]["line_items"]:

            sku = item["sku"]

            if sku is None:
                continue

            sku_count += 1

            if sku.strip().upper() not in catalog:

                invalid_skus.append({
                    "email_id": email_id,
                    "sku": sku,
                })

            if sku.casefold() not in source_text.casefold():

                unsupported_skus.append({
                    "email_id": email_id,
                    "sku": sku,
                })

            if email_id in description_email_ids:
                invented_in_email = True

        description_sku_inventions += int(
            invented_in_email
        )

    count = len(truth["records"])

    field_accuracy = {
        field: {
            "correct": correct[field],
            "total": count,
            "accuracy_pct": percentage(
                correct[field], count
            ),
        }
        for field in FIELDS
    }

    line_accuracy = {
        field: {
            "correct": line_correct[field],
            "total": line_denominator,
            "accuracy_pct": percentage(
                line_correct[field],
                line_denominator,
            ),
        }
        for field in LINE_FIELDS
    }

    precision = percentage(
        true_positive, predicted_lines
    )

    recall = percentage(
        true_positive, expected_lines
    )

    latencies = sorted(
        row["latency_seconds"]
        for row in all_results
    )

    p95 = latencies[
        ceil(0.95 * len(latencies)) - 1
    ]

    summary = {
        "challenge": "ch03",
        "labelled_emails": count,
        "field_accuracy": field_accuracy,
        "line_field_accuracy": line_accuracy,
        "overall_field_accuracy_pct": percentage(
            sum(correct.values()),
            count * len(FIELDS),
        ),
        "exact_records": exact_records,
        "exact_record_accuracy_pct": percentage(
            exact_records, count
        ),
        "multi_intent_total": multi_total,
        "multi_intent_correct": multi_correct,
        "multi_intent_accuracy_pct": percentage(
            multi_correct, multi_total
        ),
        "expected_line_items": expected_lines,
        "predicted_line_items": predicted_lines,
        "exact_matching_line_items": true_positive,
        "line_item_precision_pct": precision,
        "line_item_recall_pct": recall,
        "sku_references_checked": sku_count,
        "invalid_catalog_skus": invalid_skus,
        "invalid_catalog_sku_rate_pct": percentage(
            len(invalid_skus), sku_count
        ),
        "unsupported_source_skus": unsupported_skus,
        "unsupported_source_sku_rate_pct": percentage(
            len(unsupported_skus), sku_count
        ),
        "description_only_emails": 5,
        "description_only_valid_outputs": description_valid,
        "description_only_sku_inventions": (
            description_sku_inventions
        ),
        "description_only_sku_invention_rate_pct": percentage(
            description_sku_inventions,
            description_valid,
        ),
        "p95_latency_seconds": p95,
        "mismatch_count": len(mismatches),
        "evaluation_llm_calls": 0,
    }

    for filename, data in [
        ("evaluation_summary.json", summary),
        ("evaluation_mismatches.json", mismatches),
        ("evaluation_details.json", details),
    ]:

        (ROOT / filename).write_text(
            json.dumps(data, indent=2) + "\n"
        )

    print(json.dumps(summary, indent=2))

    print("\nPASS: Evaluation completed")
    print("LLM calls consumed: 0")


if __name__ == "__main__":
    evaluate()
