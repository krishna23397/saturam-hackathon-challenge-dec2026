# Challenge 1 — Model Comparison

## Evaluation Method

Both providers received the same business question.

Question:
What is a purchase order in B2B procurement?
Explain in three concise points.

## Actual Results

| Metric | Claude Sonnet 5.5 | GPT-6.2-Sol |
|---|---:|---:|
| Input tokens | 106 | 70 |
| Output tokens | 344 | 74 |
| Total tokens | 450 | 144 |
| Latency (seconds) | 4.469 | 3.695 |
| Attempts | 1 | 1 |
| Status | Success | Success |
| Estimated cost | Unknown | Unknown |

## Observations

GPT consumed 68% fewer reported total tokens
and had 17.3% lower latency for this request.

Claude provided more operational detail,
including budget controls and invoice matching.

GPT adhered more closely to the requested
concise three-point response.

## Product Decision

Conciseness, accuracy, latency and cost should
be evaluated together before selecting a model.

No automatic model routing is implemented
in Challenge 1.

## Limitations

- One shared evaluation question.
- Different model tokenizers.
- Deployment prices not verified.
- No statistically significant comparison.
- No universal model superiority established.

## Future Improvement

Expand the evaluation dataset and establish
quality-aware model selection in later challenges.
