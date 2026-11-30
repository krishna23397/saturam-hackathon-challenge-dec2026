# Challenge 3 — AI Engineering Intelligence

## Executive summary

Desk converts unstructured customer emails into validated
business records using native JSON-schema structured outputs,
Pydantic validation and bounded repair.

## Operational scorecard

| KPI | Actual |
|---|---:|
| Emails processed | 30 |
| First-pass validation | 100.0% |
| Baseline field accuracy | 98.33% |
| Baseline exact record accuracy | 86.67% |
| Multi-intent accuracy | 100.0% |
| Line-item precision | 81.82% |
| Line-item recall | 100.0% |
| Average latency | 2.693s |
| P95 latency | 3.459s |
| Baseline batch tokens | 25981 |
| Cumulative passing tests | 61 |
| Targeted regression | 4/8 to 8/8 |
| Positive return tests | 2/2 |
| Unsupported SKUs | 0 |
| Known experiment tokens | 36990 |
| Recorded API attempts | 43 |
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

### Field-level accuracy

![Field-level accuracy](charts/ch03_field_accuracy.png)

### Validation outcomes

![Validation outcomes](charts/ch03_validation_outcomes.png)

### Extraction quality

![Extraction quality](charts/ch03_extraction_quality.png)

### Prompt improvement

![Prompt improvement](charts/ch03_prompt_improvement.png)

### Token consumption

![Token consumption](charts/ch03_token_consumption.png)

### Latency distribution

![Latency distribution](charts/ch03_latency_distribution.png)

### SKU grounding

![SKU grounding](charts/ch03_sku_grounding.png)

### Engineering maturity

![Engineering maturity](charts/ch03_engineering_maturity.png)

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
