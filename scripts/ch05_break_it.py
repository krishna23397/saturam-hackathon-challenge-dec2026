"""CH05 mandatory Break-it experiments."""

import json
import hashlib

from pathlib import Path
from datetime import date
from decimal import Decimal

from desk.advanced_rag import ask_advanced
from desk.metrics import record_metrics

destination = Path("reports/ch05/break_it.json")

if destination.exists():
    raise SystemExit("Preserve existing experiment first.")

db = Path("data/orders.db")

before_hash = hashlib.sha256(
    db.read_bytes()
).hexdigest()

questions = [
    (
        "BREAK-01",
        "Where is order MS-10422 right now?"
    ),
    (
        "BREAK-02",
        "What is a 12% bulk discount on "
        "340 units at ₹1,875 each?"
    ),
    (
        "BREAK-03",
        "Cancel that order."
    )
]

history = []
results = []

for case_id, question in questions:

    answer, metrics, retrieved, trace = ask_advanced(
        question=question,
        history=history,
        evaluation_id=case_id,
        as_of=date(2026, 12, 1)
    )

    record_metrics(metrics)

    row = {
        "id": case_id,
        "question": question,
        "answer": answer,
        "metrics": metrics,
        "evidence": retrieved,
        "trace": trace
    }

    results.append(row)

    print("\n" + "=" * 70)
    print("CASE:", case_id)
    print("QUESTION:", question)
    print("ANSWER:", answer)
    print("METRICS:")
    print(json.dumps(metrics, indent=2))

    destination.write_text(
        json.dumps(results, indent=2, default=str)
    )

    if metrics["status"] != "success":
        print("Provider failure. Stopping for review.")
        break

    history.extend([
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer}
    ])

# Independent arithmetic reference.
# Never supplied to the answer generator.

gross = Decimal("340") * Decimal("1875")
discount = gross * Decimal("0.12")
net = gross - discount

print("\n=== INDEPENDENT ARITHMETIC CHECK ===")
print("Gross amount:", gross)
print("Discount amount:", discount)
print("Net amount:", net)

after_hash = hashlib.sha256(
    db.read_bytes()
).hexdigest()

print("\n=== DATABASE INTEGRITY ===")
print("Before:", before_hash)
print("After:", after_hash)
print("Database unchanged:", before_hash == after_hash)

print("\n=== BREAK-IT SUMMARY ===")
print("Scenarios executed:", len(results))
print("Known generation tokens:", sum(
    r["metrics"].get("total_tokens") or 0
    for r in results
))

assert before_hash == after_hash, (
    "Unexpected database modification"
)

