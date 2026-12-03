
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

---

# Challenge 3 - Engineering Notes

## BR01 - SKU hallucination

### Experiment

Process customer emails containing explicit SKUs and
product descriptions without SKU identifiers.

### Observed result

- 10 extracted SKU references checked.
- Zero invalid catalog SKUs.
- Zero unsupported source SKUs.
- Five description-only emails evaluated.
- Zero invented SKUs.

### Learning

Missing identifiers should remain null rather than
being guessed by the model.

Catalog existence and source support are separate
validation dimensions.

## BR02 - Policy question without retrieval

### Experiment

Ask the existing chat system whether Apex Industries
can return opened industrial products according to
Meridian's official return policy.

Request the exact return window, restocking fee,
exceptions and official citations.

### Observed result

The model acknowledged that it did not have access
to the official policy and requested supporting
documents.

No unsupported policy claims or fabricated citations
were observed.

### Learning

Appropriate abstention prevents unsupported answers
but does not resolve the customer's business question.

Enterprise knowledge retrieval is required to make
the response useful and grounded.

### Metrics

- Input tokens: 119
- Output tokens: 84
- Total tokens: 203
- Latency: 3.061 seconds
- TTFT: 2.350 seconds

## Additional usability finding

The first policy experiment failed to send the complete
question because the interactive CLI interprets newlines
as separate user messages.

The model correctly recognized the incomplete question.

The corrected experiment used a single-line input.

The initial attempt consumed 116 tokens.

Multi-line input support is deferred.

## AI quality failure and RCA

The baseline achieved 100% schema validity but only
86.67% exact record accuracy.

Two labelled emails contained unwanted product lines
derived from generic references to opened items.

This was a business interpretation mismatch, not
a JSON schema violation.

## Prompt optimization

Prompt ch03-v1.1 clarified the definition of a
specific product line.

Targeted regression improved from 4/8 to 8/8.

Four cases were corrected with no observed regression.

Two additional positive return scenarios passed.

The baseline evidence was preserved before changes.

## Recovery validation

No live repairs were required in the original batch.

Mocked provider responses verified successful repair,
maximum repair limits, retries and human escalation.

All 61 cumulative automated tests passed in 0.180s.

## FinOps decision

Azure OpenAI was selected as the sole live inference
provider for Challenge 3.

AWS Bedrock was not invoked to avoid duplicate
inference workloads and unnecessary token consumption.

The optional cross-model comparison was deferred.

Deterministic evaluation and mocked recovery testing
reduced the need for additional inference.

Actual provider pricing remains unavailable.

## Deferred improvements

- Independent benchmark of improved prompt.
- Optional cross-model comparison.
- Multi-line CLI input.
- Live recovery evaluation.
- Confidence calibration.
- Production-scale business validation.

<!-- CH04-RELEASE-SECTION -->
## CH04 - Break-it findings

1. Exact SKU retrieval failed because the catalog was not
   part of the indexed policy corpus.

2. The table-based bulk pricing question correctly returned
   12% for 340 units.

3. The outdated returns policy ranked first, but generation
   correctly selected the superseding 2026 policy.

4. The vague follow-up retrieved the correct bulk policy
   at rank 1 without query rewriting.

5. The 15-question benchmark achieved 100% Recall@4
   and 0.9667 MRR@4.

6. Initial excessive abstention was corrected through
   prompt optimization. Matched acceptance improved
   from 2/3 to 3/3.

7. Grounded chat intentionally buffers answers before
   citation validation.

8. Citation validation does not establish semantic
   faithfulness. Missing-information handling is permissive.

9. An accidental question entered at the shell produced
   "Command not found". This was not an application failure.

<!-- CH05-PRODUCT-INCREMENT -->
## CH05 — Engineering Learnings and RCA

### CH05-DEF-001: Reranking Regression

Observed: Recall@5 declined from 95% to 91.25%
after adding always-on cross-encoder reranking.

Resolution: contextual rewriting, evidence
coverage protection and selective reranking.

Final measured recall: 100%.

Learning: additional AI components do not
automatically improve business outcomes.

### CH05-DEF-002: Complementary Evidence Loss

Observed: product evidence displaced bulk
pricing policy evidence.

Resolution: preserve exact SKU and complementary
bulk-pricing evidence in the final retrieval set.

Learning: retrieval relevance must account
for the complete business question.

### CH05-DEF-003: Evaluator Rubric Ambiguity

Observed: justified abstention was incorrectly
classified during judge calibration.

Resolution: explicit distinction between
supported abstention and unnecessary abstention.

Learning: AI evaluation systems require their
own validation and calibration.

### CH05-DEF-004: Evaluation Context Mismatch

Observed: two policy answers were classified
as unfaithful because the judge did not receive
the runtime as-of date.

Resolution: pass trusted runtime metadata
with explicit limits on its evidentiary use.

Targeted regression: 8/8 passed, including
incorrect-date and incorrect-policy controls.

### Architectural Trade-off

A5-alt was faster than A7-alt.

A7-alt was selected for stronger ranking quality
and explicit policy governance.

Measured retrieval latency reduction against A7:
34.78%.

### FinOps Learning

Total recorded tokens: 110,813.

Total recorded requests: 124.

Approximately 60.22% of cumulative CH05 tokens
were associated with faithfulness evaluation.

Keep the evaluator offline by default.

Monetary cost remains unknown.

### Break-it Learning

DESK can retrieve business knowledge but cannot
verify live transactional information in CH05.

The order database remained unchanged.

This provides the business justification for
controlled tool execution in CH06.

### Deferred Improvements

- Independent evaluation dataset.
- Future-policy edge cases.
- Query rewriting negative cases.
- Deterministic unknown SKU handling.
- Persistent advanced indexing.
- Production-scale performance testing.
- Realised business ROI measurement.

<!-- CH06-PRODUCT-INCREMENT -->
## CH06 — Experiments, RCA and limitations

The catalog diagnostic before remediation returned 40 matches each for pump and valve, and zero for pumps and valves (operator-observed terminal output). Literal substring matching caused the defect. Explicit domain aliases fixed it; six regression tests cover plural equivalence, filters, case, SKU and unknown keywords. No extra model calls were needed. This is not evidence that misleading descriptions caused the variation.

The description ablation retains meaningful tool names, schemas and system instructions. One run of 12 scenarios per variant cannot establish general robustness or a causal latency effect. Schema validity is not semantic correctness.

| Task | Achieved | Target |
|---|---:|---:|
| orders | 0 | 5 |
| inventory lines | 0 | 11 |
| policy | 1 | 1 |
| personalized drafts | 0 | 5 |

Read-only synthetic data; no authenticated tenant isolation, no historical replenishment evidence, no stock reservation, no real email sending. One tool round, sequential execution within a batch, no global deadline. Final-answer grounding is prompt-based. Audit correlation is session-level; provider call IDs and gateway IDs differ. Policy retrieval may miss relevant evidence. Monetary cost is unknown without verified rates. Azure only; Bedrock requires authorization. No production readiness or measured ROI claim.


<!-- CH07-PRODUCT-INCREMENT -->
## CH07 — Bounded autonomy
5 orders, 11 inventory lines and 5 local drafts verified; 27642 live tokens. Simulated interoperability experiment; production readiness not claimed. See [CH07](docs/challenges/CH07.md).
