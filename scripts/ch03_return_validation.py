"""CH03: Positive return scenario validation."""

import json
from pathlib import Path

from desk.extraction import extract_email


cases = [
    {
        "id": "return_specific_sku",
        "email": (
            "From: Apex Industries\n\n"
            "Can I return 3 units of MS-PMP-0001 "
            "from order MS-10003?"
        ),
        "expected": {
            "sku": "MS-PMP-0001",
            "description": None,
            "quantity": 3,
            "unit": "units",
            "request_type": "return",
        },
    },
    {
        "id": "return_specific_description",
        "email": (
            "From: Apex Industries\n\n"
            "Can I return the 2-inch brass valve "
            "from order MS-10003?"
        ),
        "expected": {
            "sku": None,
            "description": "2-inch brass valve",
            "quantity": None,
            "unit": None,
            "request_type": "return",
        },
    },
]

output = Path(
    "reports/experiments/ch03/"
    "return_positive_validation.json"
)

if output.exists():
    raise FileExistsError(
        "Previous experiment evidence exists"
    )

results = []

for case in cases:

    result = extract_email(
        case["email"],
        email_id=case["id"],
    )

    data = result["data"] or {}

    passed = (
        result["status"] == "valid"
        and data.get("intent") == "return"
        and data.get("customer") == "Apex Industries"
        and data.get("line_items") == [case["expected"]]
        and data.get("order_references") == ["MS-10003"]
    )

    results.append({
        "case": case["id"],
        "passed": passed,
        "expected": case["expected"],
        "extraction": result,
    })

    print(
        case["id"],
        "| PASS:", passed,
        "| Tokens:", result["total_tokens"],
    )

    # Preserve evidence after each case.
    output.write_text(
        json.dumps(results, indent=2) + "\n"
    )

print("\nCases passed:", sum(
    r["passed"] for r in results
))

print("Total cases:", len(results))

print("Total tokens:", sum(
    r["extraction"]["total_tokens"]
    for r in results
))
