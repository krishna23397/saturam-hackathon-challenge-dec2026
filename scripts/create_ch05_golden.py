"""Create source-derived CH05 golden evaluation dataset."""

import csv
import json
import hashlib
from pathlib import Path
from collections import Counter

cases = []

baseline = json.loads(
    Path("evals/retrieval/ch04_baseline.json").read_text()
)

with Path("data/catalog.csv").open() as f:
    catalog = {
        row["sku"]: row
        for row in csv.DictReader(f)
    }

def add(question, expected, facts, category,
        history=None, standalone=None):

    cases.append({
        "id": f"G{len(cases)+1:02d}",
        "question": question,
        "expected": expected,
        "expected_facts": facts,
        "category": category,
        "history": history or [],
        "reference_standalone_query": standalone
    })

# CATEGORY 1: CH04 regression questions

facts = [
    ["12% discount"],
    ["Shipped orders cannot be cancelled"],
    ["Acknowledge complaint",
     "Escalate unresolved issues to supervisor"],
    ["Approved business customers receive net 30"],
    ["Evidence", "Order reference"],
    ["Order carrier", "Expected delivery date"],
    ["Certified transport", "Manual review"],
    ["Match catalog unless approved discount recorded"],
    ["Only authorised users in the same tenant"],
    ["Manager approval"],
    ["14 days"],
    ["2025: 30 days", "2026: 14 days",
     "2026 supersedes 2025"],
    ["Proactive apology", "Stock check"],
    ["Confirm available inventory"],
    ["24 months"]
]

assert len(baseline) == len(facts) == 15

for row, answer in zip(baseline, facts):
    add(
        row["question"],
        row["expected"],
        answer,
        "policy_regression"
    )

# CATEGORY 2: Semantic paraphrases

add(
    "How long do approved companies have to settle their bills?",
    ["credit_terms.md#1"],
    ["Net 30"],
    "semantic"
)

add(
    "A buyer received broken merchandise. What proof is needed?",
    ["damaged_goods.md#1"],
    ["Evidence", "Order reference"],
    "semantic"
)

add(
    "Can we send dangerous materials through normal transport?",
    ["hazardous_goods.md#1"],
    ["Certified transport", "Manual review"],
    "semantic"
)

add(
    "Can we promise another unit before checking availability?",
    ["stock.md#1"],
    ["Confirm available inventory first"],
    "semantic"
)

add(
    "Can we disclose a buyer's details to someone in a different tenant?",
    ["privacy.md#1"],
    ["Disclosure restricted to authorised same-tenant users"],
    "semantic"
)

# CATEGORY 3: Catalog and exact SKU

sku_questions = [
    ("MS-VLV-0200", "Identify product MS-VLV-0200.", "name"),
    ("MS-PMP-0001", "What is the unit price of MS-PMP-0001?", "unit_price"),
    ("MS-BRG-0002", "What stock is recorded for MS-BRG-0002?", "stock"),
    ("MS-PIP-0003", "Which category contains MS-PIP-0003?", "category"),
    ("MS-SAF-0004", "Identify MS-SAF-0004.", "name"),
    ("MS-VLV-0005", "What is the unit price of MS-VLV-0005?", "unit_price"),
    ("MS-PMP-0006", "What stock is recorded for MS-PMP-0006?", "stock"),
    ("MS-VLV-0200", "Find the SKU for the 2-inch brass valve.", "sku")
]

for sku, question, field in sku_questions:

    row = catalog[sku]

    add(
        question,
        [f"catalog.csv#{sku}"],
        [f"{field}: {row[field]}"],
        "catalog"
    )

# CATEGORY 4: Multi-document questions

add(
    "What is the pump warranty and what must we check before promising a replacement?",
    ["warranty.md#1", "stock.md#1"],
    ["24 months", "Confirm available inventory"],
    "multi_document"
)

add(
    "What proof is required for damaged goods and who approves an eligible refund of INR 7000?",
    ["damaged_goods.md#1", "refunds.md#1"],
    ["Evidence", "Order reference", "Manager approval"],
    "multi_document"
)

add(
    "Can shipped orders be cancelled and what should we do if delivery is delayed more than five days?",
    ["cancellation.md#1", "shipping.md#1"],
    ["Cannot cancel shipped orders",
     "Proactive apology", "Stock check"],
    "multi_document"
)

add(
    "What is the recorded price of MS-VLV-0200 and the bulk discount rate for 340 units?",
    ["catalog.csv#MS-VLV-0200", "bulk_pricing.md#1"],
    ["Unit price: INR 1267", "12% discount"],
    "multi_document"
)

# CATEGORY 5: Policy authority

add(
    "Which opened-item return policy is currently applicable and why?",
    ["returns_2026.md#1"],
    ["14 days", "Supersedes 2025 policy"],
    "policy_authority"
)

add(
    "What was the opened-item return window under the 2025 policy?",
    ["returns_2025.md#1"],
    ["30 days"],
    "policy_authority"
)

add(
    "Are unopened items eligible for return within 30 days under the 2026 policy?",
    ["returns_2026.md#1"],
    ["Unopened items: 30 days"],
    "policy_authority"
)

add(
    "Compare the historical and current opened-item return windows.",
    ["returns_2025.md#1", "returns_2026.md#1"],
    ["2025: 30 days", "2026: 14 days",
     "2026 supersedes 2025"],
    "policy_authority"
)

# CATEGORY 6: Conversational follow-ups

add(
    "What about pumps?",
    ["warranty.md#1"],
    ["24 months"],
    "conversation",
    history=[
        {"role": "user",
         "content": "What is the warranty period for valves?"},
        {"role": "assistant",
         "content": "Valves have a 12-month warranty."}
    ],
    standalone="What is the warranty period for pumps?"
)

add(
    "And for 340?",
    ["bulk_pricing.md#1"],
    ["12% discount"],
    "conversation",
    history=[
        {"role": "user",
         "content": "What is the bulk discount for 150 units?"},
        {"role": "assistant",
         "content": "The discount is 5%."}
    ],
    standalone="What bulk discount applies to 340 units?"
)

add(
    "What if it has already shipped?",
    ["cancellation.md#1"],
    ["Shipped orders cannot be cancelled"],
    "conversation",
    history=[
        {"role": "user",
         "content": "Can I cancel a pending order?"},
        {"role": "assistant",
         "content": "Pending orders may be cancelled with approval."}
    ],
    standalone="Can an already shipped order be cancelled?"
)

add(
    "And if it is 12000?",
    ["refunds.md#1"],
    ["INR 12000 is denied by the automated refund tool"],
    "conversation",
    history=[
        {"role": "user",
         "content": "Who approves a refund of INR 7000?"},
        {"role": "assistant",
         "content": "Manager approval is required."}
    ],
    standalone="Can the automated tool approve a refund of INR 12000?"
)

# Validate evidence references

assert len(cases) == 40
assert len({c["id"] for c in cases}) == 40

for case in cases:
    assert case["expected"]
    assert case["expected_facts"]

    for ref in case["expected"]:

        source, identifier = ref.rsplit("#", 1)

        if source == "catalog.csv":
            assert identifier in catalog, ref
        else:
            assert (Path("data/policies") / source).exists(), ref

output = Path("evals/retrieval/ch05_golden.json")

output.write_text(
    json.dumps(cases, indent=2, ensure_ascii=False)
)

source_files = sorted(
    Path("data/policies").glob("*.md")
) + [Path("data/catalog.csv")]

manifest = {
    "questions": len(cases),
    "categories": dict(
        Counter(c["category"] for c in cases)
    ),
    "dataset_sha256": hashlib.sha256(
        output.read_bytes()
    ).hexdigest(),
    "source_hashes": {
        str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in source_files
    },
    "label_origin": "Source-derived benchmark",
    "independent_human_validation": False,
    "external_llm_api_calls": 0
}

Path("reports/ch05/golden_dataset_manifest.json").write_text(
    json.dumps(manifest, indent=2)
)

print(json.dumps(manifest, indent=2))
print("\nCH05 GOLDEN DATASET CREATED")
