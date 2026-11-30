"""CH03: Targeted prompt improvement experiment."""

import json
from pathlib import Path

from desk.extraction import extract_email
from desk.evaluation import normalize_field, FIELDS


ROOT = Path("reports/ch03")

baseline = {}

for filename in [
    "results.jsonl",
    "needs_review.jsonl",
]:
    path = ROOT / "baseline_v1" / filename

    for line in path.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            baseline[row["email_id"]] = row


truth = json.loads(
    Path(
        "evals/ground_truth/ch03_order_requests.json"
    ).read_text()
)

expected = {
    row["email_id"]: row["expected"]
    for row in truth["records"]
}

selected = [4, 16, 10, 22, 28, 1, 5, 6]

output = Path(
    "reports/experiments/ch03/"
    "prompt_v1_1_regression.jsonl"
)

if output.exists():
    raise FileExistsError(
        "Regression evidence already exists"
    )

results = []

with output.open("x") as file:

    for number in selected:

        email_id = f"email_{number:02d}"

        source = Path("data/emails") / (
            email_id + ".txt"
        )

        result = extract_email(
            source.read_text(),
            email_id=email_id,
        )

        old = baseline[email_id]["data"]
        new = result["data"]

        reference = expected.get(email_id)

        # Explicit business expectation for the
        # three additional general return enquiries.
        if reference is None:

            reference = {
                "intent": "return",
                "line_items": [],
            }

        def matches(data):

            return (
                data is not None
                and all(
                    normalize_field(field, value)
                    == normalize_field(field, data[field])
                    for field, value in reference.items()
                )
            )

        record = {
            "email_id": email_id,
            "baseline_pass": matches(old),
            "improved_pass": matches(new),
            "fields_evaluated": list(reference),
            "baseline_line_items": old["line_items"],
            "improved_line_items": (
                new["line_items"]
                if new is not None
                else None
            ),
            "extraction": result,
        }

        results.append(record)

        file.write(json.dumps(record) + "\n")
        file.flush()

        print(
            email_id,
            "| Baseline:", record["baseline_pass"],
            "| Improved:", record["improved_pass"],
            "| Tokens:", result["total_tokens"],
            flush=True,
        )


summary = {
    "emails_tested": len(results),
    "baseline_passed": sum(
        row["baseline_pass"] for row in results
    ),
    "improved_passed": sum(
        row["improved_pass"] for row in results
    ),
    "regressions": [
        row["email_id"]
        for row in results
        if row["baseline_pass"]
        and not row["improved_pass"]
    ],
    "corrected_cases": [
        row["email_id"]
        for row in results
        if not row["baseline_pass"]
        and row["improved_pass"]
    ],
    "known_total_tokens": sum(
        row["extraction"]["total_tokens"]
        for row in results
    ),
    "api_attempts": sum(
        row["extraction"]["api_attempts"]
        for row in results
    ),
}

path = output.with_suffix(".summary.json")

path.write_text(
    json.dumps(summary, indent=2) + "\n"
)

print("\n===== PROMPT REGRESSION SUMMARY =====")
print(json.dumps(summary, indent=2))
