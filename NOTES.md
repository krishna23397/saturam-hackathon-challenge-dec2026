
# Challenge 1 — One Call

Date: 2026-11-30

## BR01 — Statelessness

### Experiment
- desk ask "My name is Ravi"
- desk ask "What is my name?"

### Actual Observation
The first request recognized Ravi.
The second request could not recall the name.

### Technical Finding
Each request has an independent context.

### Business Impact
Customers must repeat previously supplied information.

### Next Improvement
Conversation history in Challenge 2.

## BR02 — Waiting Time and Output Budget

### Actual Observation
- Model request latency: 5.843 seconds
- Total terminal execution: 7.103 seconds
- Output tokens: 512
- Stop reason: max_tokens
- Response status: incomplete

### Technical Finding
The application waits for the complete response.
The fixed output budget truncated the answer.

### Business Impact
Long questions may result in waiting time
and incomplete customer assistance.

### Engineering Strength
Truncated output was correctly classified
as incomplete instead of successful.

### Next Improvement
Streaming in Challenge 2.

## BR03 — Missing Business Knowledge

### Experiment
What is Meridian's return window for opened items?

### Actual Observation
The model acknowledged that it did not know
Meridian's specific return window.

No specific return-window hallucination was observed.

### Business Impact
The answer was cautious but could not resolve
the company-specific customer question.

### Next Improvement
Policy retrieval and grounding in Challenge 4.

## Engineering Validation

- Automated tests: 14/14 passed
- Unit test runtime: 0.030 seconds
- Simulated rate limit: passed
- Simulated timeout: passed
- Maximum attempts: 3
- Forced failure exit code: 1
- Forced failure latency: 3.165 seconds
- Simulated API token consumption: 0

## Known Limitations

- Actual deployment pricing is unverified.
- No conversation memory.
- No streaming.
- No internal policy retrieval.
- Model comparison is based on one shared question.
- Temperature comparison not yet executed.


## CH01 — AI FinOps Pricing Limitation

- Actual deployment pricing is unavailable.
- Cost calculation functionality is implemented.
- Cost calculation unit tests have passed.
- Actual input and output tokens are recorded.
- Monetary cost is reported as unknown.
- No fabricated pricing assumptions are used.
- Verified rates can be configured without code changes.

## CH01 — Stretch Experiment

- Model selection flag validated.
- Temperature 1 validated with two successful calls.
- Temperature 0 rejected with ValidationException.
- Permanent errors correctly terminated after one attempt.
- Successful responses showed consistent business themes.
- Full temperature comparison remains incomplete.

See reports/CH01_TEMPERATURE_EXPERIMENT.md.

---

## Challenge 2 - Break-it Observations

### BR01 - Unstructured output usability

Five synthetic customer emails were submitted to Azure
GPT in three independent extraction trials.

Actual results:

- All three requests completed successfully.
- All three returned Markdown tables with commentary.
- None could be parsed directly using Python json.loads.
- JSON parse success: 0/3.
- Total token consumption: 991.
- Average latency: 2.208 seconds.

Manual source verification confirmed two order lines:

1. Apex Industries, MS-PMP-0001, quantity 12.
2. Apex Industries, 2-inch brass valve, quantity 3.

All three trials extracted both expected lines and did
not create additional order lines.

Email 5 also contained an existing-order status request,
which the model recognized separately.

The output format was consistent across these three
trials. We did not observe format-category variation.

However, the responses were not directly machine-readable
JSON, and no formal schema was enforced.

Business implication:

Successful model execution does not guarantee successful
downstream system integration.

Challenge 3 will introduce structured outputs, schema
validation and controlled repair.

### BR02 - Long-conversation memory

A 40-turn conversation was executed using an estimated
context budget of 1,024 tokens.

Synthetic facts:

- Turn 1 customer reference: ORCHID-7319.
- Turn 2 delivery reference: COBALT-4826.

Actual observations:

- All 40 conversation turns completed.
- Context eviction began at turn 14.
- Total tokens per request stabilized around 600.
- Turn 40 excluded 27 historical turns.
- Turn 41 excluded 28 historical turns.
- The turn 2 delivery reference was absent from context.
- The model responded "unknown" when asked to recall it.

The model did not invent a replacement reference.

This demonstrates the expected memory limitation of a
sliding-window conversation architecture.

### Stretch - First-turn context pinning

The first conversation turn was pinned during request 42.

Actual result:

- First-turn customer reference available in context.
- Model correctly returned ORCHID-7319.
- Stretch validation passed.

The recall tests targeted different facts, so this is
not a controlled same-question accuracy comparison.

### Memory experiment economics

- Total requests: 42.
- Successful requests: 42.
- Total recorded tokens: 21,803.
- Unknown usage records: 0.

No unbounded-history control run was performed.
No monetary savings are claimed.

Preserve this experiment as baseline evidence for
Challenge 9 context and memory improvements.

### Additional engineering observations

- One Bedrock response reached the output token limit.
- Incomplete response detection worked.
- Chat continued without adding the incomplete answer
  to conversation history.
- Session save and reload worked across providers.
- Reset removed active conversation context.
- Configured request limits prevented extra requests.
- Visual streaming was confirmed in a live Azure retest.
- All 32 automated tests passed.

### Known limitations

- Approximate token estimation.
- Local unencrypted JSON sessions.
- No production session ownership verification.
- No automatic provider failover.
- Unknown monetary pricing.
- Unequal provider workloads.
- Small synthetic extraction evaluation sample.
