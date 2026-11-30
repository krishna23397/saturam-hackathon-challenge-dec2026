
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
