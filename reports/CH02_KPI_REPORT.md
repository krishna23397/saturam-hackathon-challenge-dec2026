# CH02 - AI Engineering KPI Report

Generated from recorded live metrics.

## Overall KPIs

| Metric | Value |
|---|---:|
| Requests | 56 |
| Api Attempts | 56 |
| Complete | 55 |
| Incomplete | 1 |
| Failed | 0 |
| Completion Rate Pct | 98.21 |
| Input Tokens | 25023 |
| Output Tokens | 2669 |
| Known Total Tokens | 27692 |
| Usage Complete Pct | 100.0 |
| Average Latency Seconds | 2.373 |
| Average Ttft Seconds | 1.855 |
| Estimated Cost Usd | Unknown |

## Provider Comparison

| Provider | Requests | Tokens | Avg TTFT | Avg latency |
|---|---:|---:|---:|---:|
| azure | 49 | 24037 | 1.84 | 2.342 |
| bedrock | 7 | 3655 | 1.963 | 2.589 |

## Break-it Evidence

- JSON parse success: 0/3.
- Memory experiment:
  40 completed conversation turns.
- Turn 2 recall correct: False.
- Pinned first-turn recall correct: True.
- Detailed evidence: [experiments](experiments/ch02/).

## Visual Evidence

![ch02_context_eviction](charts/ch02_context_eviction.png)

![ch02_context_growth](charts/ch02_context_growth.png)

![ch02_format_consistency](charts/ch02_format_consistency.png)

![ch02_model_performance](charts/ch02_model_performance.png)

![ch02_reliability](charts/ch02_reliability.png)

![ch02_token_consumption](charts/ch02_token_consumption.png)

## Interpretation and Limitations

- Simulated requests excluded.
- Duplicate request IDs counted once.
- Token totals represent recorded usage.
- Provider workloads and sample sizes differ.
- TTFT measures first visible text chunk.
- Missing monetary cost is reported as unknown.
- Context budget uses approximate token estimation.
- No unbounded-history control run was performed.
- KPI generation uses zero LLM API calls.
