"""Generate CH03 evidence-based Markdown report."""

import json
from pathlib import Path

s = json.loads(
    Path("reports/CH03_KPI_SUMMARY.json").read_text()
)

b = s["baseline_batch"]
q = s["baseline_quality"]
r = s["prompt_regression"]

report = f"""# Challenge 3 — AI Engineering Intelligence

## Executive summary

Desk converts unstructured customer emails into validated
business records using native JSON-schema structured outputs,
Pydantic validation and bounded repair.

## Operational scorecard

| KPI | Actual |
|---|---:|
| Emails processed | {b['emails_processed']} |
| First-pass validation | {b['first_pass_rate_pct']}% |
| Baseline field accuracy | {q['overall_field_accuracy_pct']}% |
| Baseline exact record accuracy | {q['exact_record_accuracy_pct']}% |
| Multi-intent accuracy | {q['multi_intent_accuracy_pct']}% |
| Line-item precision | {q['line_item_precision_pct']}% |
| Line-item recall | {q['line_item_recall_pct']}% |
| Average latency | {b['average_latency_seconds']}s |
| P95 latency | {q['p95_latency_seconds']}s |
| Baseline batch tokens | {b['known_total_tokens']} |
| Cumulative passing tests | {s['automated_tests_passed']} |
| Targeted regression | {r['baseline_passed']}/8 to {r['improved_passed']}/8 |
| Positive return tests | {s['positive_return_tests_passed']}/2 |
| Unsupported SKUs | {len(q['unsupported_source_skus'])} |
| Known experiment tokens | {s['ledger_known_total_tokens']} |
| Recorded API attempts | {s['ledger_api_attempts']} |
| Estimated cost | Unknown |

## Root cause and improvement

The baseline model interpreted generic references to opened
items as specific product lines.

Prompt version ch03-v1.1 clarified the business definition
of a product line.

Four targeted cases were corrected with no observed
regressions across the eight selected cases.

Two additional specific-product return tests passed.

## Responsible AI

- No invalid or unsupported SKUs were detected in the
  tested dataset.
- The model appropriately abstained from answering an
  unsupported company-specific policy question.
- No fabricated policy citations were observed.
- Missing business information remains nullable.

## Reliability

The original batch required zero repairs.
Mocked provider responses verified successful repair,
bounded recovery, transport retry and human escalation.

## KPI charts
"""

charts = [
    ("Field-level accuracy", "field_accuracy"),
    ("Validation outcomes", "validation_outcomes"),
    ("Extraction quality", "extraction_quality"),
    ("Prompt improvement", "prompt_improvement"),
    ("Token consumption", "token_consumption"),
    ("Latency distribution", "latency_distribution"),
    ("SKU grounding", "sku_grounding"),
    ("Engineering maturity", "engineering_maturity"),
]

for title, name in charts:

    report += (
        f"\n### {title}\n\n"
        f"![{title}](charts/ch03_{name}.png)\n"
    )

report += """
## Limitations

- Synthetic dataset with repetitive request patterns.
- Accuracy measured against 15 approved reference emails.
- Improved prompt evaluated on targeted cases, not a
  complete independent benchmark.
- Repair recovery tested using mocked provider responses.
- Confidence is self-reported and excluded from accuracy.
- Actual provider pricing is unavailable.
- Azure-only live execution; optional model comparison
  deferred.
- Policy abstention evaluated on one complete question.
- Cross-challenge experiment consumption is attributed
  using request IDs; portfolio reporting must deduplicate.
- No production readiness or generalization claim.

## Business value

The prototype demonstrates the foundation for customer
email automation, reliable system integration, controlled
AI recovery and measurable extraction quality.

Actual business savings require production validation.

## Next challenge

Retrieval-Augmented Generation will connect Desk to
Meridian's policy knowledge base.
"""

Path("reports/CH03_KPI_REPORT.md").write_text(report)

print("PASS: reports/CH03_KPI_REPORT.md generated")
