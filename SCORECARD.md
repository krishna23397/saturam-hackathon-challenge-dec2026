# Desk — Product and Engineering Scorecard

## Purpose

Track product capabilities, engineering quality,
AI consumption, reliability and business outcomes
using actual execution evidence.

## Foundation — Synthetic Enterprise Data

| Metric | Target | Actual | Status |
|---|---:|---:|---|
| Products | 200 | 200 | PASS |
| Orders | 500 | 500 | PASS |
| Policies | 10-15 | 15 | PASS |
| Customer emails | 30 | 30 | PASS |
| Pricing anomalies | 10 | 10 | PASS |
| Data quality checks | 12 | 12 | PASS |

## Challenge 1 — One Call

### Release Status

Functionally validated with a documented pricing limitation
and partial optional stretch completion.

### Automated Engineering Tests

| Metric | Actual |
|---|---:|
| Tests executed | 14 |
| Tests passed | 14 |
| Tests failed | 0 |
| Test pass rate | 100% |
| Test runtime | 0.030s |
| Live API calls during unit tests | 0 |

Test pass rate is not equivalent to source code coverage.

### Baseline LLM Execution

| Metric | Actual |
|---|---:|
| Live requests | 6 |
| Complete responses | 5 |
| Incomplete responses | 1 |
| Input tokens | 600 |
| Output tokens | 1604 |
| Total tokens | 2204 |
| Average latency | 4.071s |
| Maximum latency | 5.843s |
| Providers validated | 2 |

### Model Comparison

Both models received the same purchase order question.

| Metric | Claude Sonnet 5.5 | GPT-6.2-Sol |
|---|---:|---:|
| Input tokens | 106 | 70 |
| Output tokens | 344 | 74 |
| Total tokens | 450 | 144 |
| Latency | 4.469s | 3.695s |
| Status | Success | Success |

GPT reported 68% fewer total tokens and
17.3% lower latency for this particular question.

Claude provided more operational detail.
GPT followed the concise response instruction more closely.

This is a single-question comparison, not a universal
model performance ranking.

### Reliability

| Test | Attempts | Result |
|---|---:|---|
| Simulated rate limit | 3 | PASS |
| Simulated timeout | 3 | PASS |
| Permanent validation error | 1 | PASS |
| Normal successful invocation | 1 | PASS |

Forced rate-limit failure returned exit code 1.
Simulated failures consumed zero provider tokens.

### Official Break-it Experiments

| Experiment | Actual Finding |
|---|---|
| Conversation memory | Name not recalled |
| Long response | Truncated at 512 output tokens |
| Company policy question | Missing knowledge acknowledged |

All three experiments were executed.

### Stretch Experiment

| Temperature | Requests | Successful | Failed |
|---|---:|---:|---:|
| 0 | 2 | 0 | 2 |
| 1 | 2 | 2 | 0 |

Temperature 0 produced ValidationException.
Temperature 1 produced consistent business recommendations
with variations in wording and order.

The full five-runs-per-temperature experiment
was not completed.

### Cumulative Challenge 1 API Consumption

| Metric | Actual |
|---|---:|
| Live provider requests | 10 |
| Complete responses | 7 |
| Incomplete responses | 1 |
| Failed responses | 2 |
| Reported input tokens | 812 |
| Reported output tokens | 1829 |
| Reported total tokens | 2641 |
| Actual monetary cost | Unknown |

Failed request usage is unknown.
Connectivity smoke tests are excluded from these totals.

### Official Requirement Compliance

| Requirement | Status |
|---|---|
| BUILD - Core functionality | Validated |
| BUILD - Monetary cost estimation | Partial |
| DONE WHEN - Acceptance criteria | Passed |
| BREAK IT - Experiments | Completed |
| STRETCH - Model flag | Exercised |
| STRETCH - Temperature flag | Partially validated |
| STRETCH - Full comparison | Incomplete |

### Business Value Assessment

| Dimension | Evidence | Status |
|---|---|---|
| Customer experience | General questions answered | Demonstrated |
| Operational efficiency | Automated assistance available | Potential |
| Revenue protection | Pricing anomalies prepared | Future |
| Responsible AI | Unknown policy acknowledged | Observed |
| AI economics | Token and latency tracking | Validated |
| Monetary savings | No verified pricing | Unmeasured |

## Product Maturity Index

Internal assessment framework, not official hackathon scoring.

| Dimension | Weight | Score |
|---|---:|---|
| Accuracy and data quality | 25% | Not assessed |
| Reliability and resilience | 20% | Not assessed |
| Security and responsible AI | 20% | Not assessed |
| Cost and performance | 20% | Not assessed |
| Business value | 15% | Not assessed |

Scores will be assigned only when sufficient
evaluation evidence is available.

## Challenge Progress

| Milestone | Status |
|---|---|
| Synthetic data foundation | Completed |
| Challenge 1 | Functionally validated |
| Challenge 2 onward | Planned |

## Evidence

- reports/seed_validation.json
- reports/llm_metrics.jsonl
- reports/CH01_MODEL_COMPARISON.md
- reports/CH01_TEMPERATURE_EXPERIMENT.md
- tests/test_ch01.py
- NOTES.md
