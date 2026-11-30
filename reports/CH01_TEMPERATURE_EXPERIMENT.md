# Challenge 1 — Stretch Experiment

## Objective

Validate model selection and temperature configuration
while minimizing unnecessary API consumption.

## Model

global.anthropic.claude-sonnet-5-5

## Question

Give three ways to improve B2B customer service.
Maximum 40 words.

## Actual Results

| Temperature | Run | Status | Tokens | Latency |
|---|---:|---|---:|---:|
| 0 | 1 | ValidationException | Unknown | 1.168s |
| 0 | 2 | ValidationException | Unknown | 0.988s |
| 1 | 1 | Success | 216 | 2.382s |
| 1 | 2 | Success | 221 | 2.200s |

## Findings

- Model selection flag successfully exercised.
- Temperature 1 successfully validated.
- Temperature 0 requests were rejected.
- Exact provider rejection reason remains unconfirmed.
- Permanent validation errors were not retried.
- Both successful responses contained the same
  three core business recommendations.
- Wording and recommendation order varied.

## Business Implications

Model parameters should be validated against
provider and deployment capabilities.

Unsupported parameters should not trigger retries.

Response consistency should be evaluated
before adopting models for business workflows.

## AI FinOps

- Four additional provider requests.
- Two successful responses.
- 437 reported tokens across successful responses.
- Failed request token usage is unknown.
- Actual monetary cost is unavailable.

## Stretch Completion

PARTIAL

The official five-runs-per-temperature experiment
was not completed.

A reduced experiment was selected to conserve
API consumption and development time.

No valid cross-temperature comparison was possible.
