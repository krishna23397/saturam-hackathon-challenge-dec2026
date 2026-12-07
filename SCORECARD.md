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

---

## Challenge 2 - Engineering Scorecard

### Functional and engineering KPIs

| Dimension | KPI | Result |
|---|---|---:|
| Reliability | Live requests | 56 |
| Reliability | Complete responses | 55 |
| Reliability | Incomplete responses | 1 |
| Reliability | Failed responses | 0 |
| Reliability | Completion rate | 98.21% |
| Performance | Average latency | 2.373s |
| Performance | Average TTFT | 1.855s |
| FinOps | Input tokens | 25,023 |
| FinOps | Output tokens | 2,669 |
| FinOps | Total tokens | 27,692 |
| FinOps | Input token share | 90.36% |
| FinOps | Usage capture | 100% |
| FinOps | Monetary cost | Unknown |
| Engineering | Automated tests | 32/32 |
| Engineering | CH01 regression | 14/14 |
| Engineering | New CH02 tests | 18/18 |
| Acceptance | Official criteria | 3/3 |
| Acceptance | Break-it experiments | 2/2 |
| Acceptance | Stretch | Passed |
| Integration | Providers validated | 2/2 |
| Observability | Generated charts | 6 |

### AI quality and business usability

| KPI | Result |
|---|---:|
| Unique source emails reviewed | 5 |
| Extraction trials | 3 |
| Expected order lines per trial | 2 |
| Correct order lines per trial | 2 |
| Order-line precision | 100% |
| Order-line recall | 100% |
| Direct JSON parse success | 0% |
| Observed output format consistency | 100% |

Extraction metrics are manually validated on five unique
synthetic emails repeated across three trials.

These results do not establish general model accuracy.
Catalog SKU resolution and formal intent classification
remain unvalidated.

### Context engineering

| KPI | Result |
|---|---:|
| Completed conversation turns | 40 |
| Memory experiment requests | 42 |
| Successful experiment requests | 42 |
| Memory experiment tokens | 21,803 |
| Estimated context budget | 1,024 |
| First observed eviction | Turn 14 |
| Maximum excluded turns | 28 |
| Turn 2 fact available at recall | No |
| Turn 2 recall correct | No |
| Pinned first-turn fact available | Yes |
| Pinned first-turn recall correct | Yes |

### Streaming acceptance

| KPI | Result |
|---|---:|
| Retest TTFT | 1.881s |
| Retest total latency | 6.961s |
| First output to completion | 5.080s |
| Visual streaming confirmation | Passed |

No separate non-streaming control was performed.
The result demonstrates progressive delivery rather than
a reduction in total model processing time.

### Engineering maturity progression

| Capability | CH01 | CH02 |
|---|---|---|
| Dual-provider connectivity | Yes | Yes |
| Token accounting | Yes | Yes |
| Retry mechanisms | Yes | Yes |
| Conversation memory | No | Yes |
| Persistent sessions | No | Yes |
| Streaming | No | Yes |
| TTFT measurement | No | Yes |
| Context budgeting | No | Yes |
| Context pinning | No | Yes |
| Automated KPI reporting | No | Yes |
| Permanent charts | No | Yes |
| Automated tests passed | 14 | 32 |

### Visual evidence

![Reliability](reports/charts/ch02_reliability.png)

![Token consumption](reports/charts/ch02_token_consumption.png)

![Output usability](reports/charts/ch02_format_consistency.png)

### KPI definitions

- Completion rate = complete requests / live requests.
- Usage capture = complete usage records / live requests.
- Input token share = input tokens / total tokens.
- Precision = correct extracted lines / extracted lines.
- Recall = correct extracted lines / expected lines.
- JSON parse rate = parseable responses / extraction trials.
- TTFT = elapsed time until first visible text chunk.

### Evidence

- [KPI report](reports/CH02_KPI_REPORT.md)
- [KPI summary](reports/CH02_KPI_SUMMARY.json)
- [Experiment results](reports/experiments/ch02/)

---

## CH03 - Structured Outputs Engineering Scorecard

| Dimension | KPI | Actual |
|---|---|---:|
| Reliability | Batch completion | 100% |
| Reliability | First-pass validity | 100% |
| Reliability | Needs review | 0% |
| AI Quality | Baseline field accuracy | 98.33% |
| AI Quality | Exact record accuracy | 86.67% |
| AI Quality | Multi-intent accuracy | 100% |
| AI Quality | Line-item precision | 81.82% |
| AI Quality | Line-item recall | 100% |
| Responsible AI | Invalid catalog SKUs | 0 |
| Responsible AI | Unsupported source SKUs | 0 |
| Responsible AI | Description-only SKU inventions | 0 |
| Responsible AI | Fabricated policy citations | 0 |
| Prompt Engineering | Baseline targeted pass rate | 50% |
| Prompt Engineering | Improved targeted pass rate | 100% |
| Prompt Engineering | Corrected targeted cases | 4 |
| Prompt Engineering | Observed targeted regressions | 0 |
| Business Validation | Positive return scenarios | 2/2 |
| Performance | Average batch latency | 2.693s |
| Performance | P95 batch latency | 3.459s |
| FinOps | Baseline batch tokens | 25,981 |
| FinOps | Prompt regression tokens | 7,814 |
| FinOps | Positive return test tokens | 1,992 |
| FinOps | Policy experiment tokens | 319 |
| FinOps | Confirmed experiment subtotal | 36,106 |
| FinOps | Confirmed API attempts subtotal | 42 |
| FinOps | AWS Bedrock live calls in CH03 | 0 |
| FinOps | Evaluation LLM calls | 0 |
| FinOps | Report generation LLM calls | 0 |
| FinOps | Estimated monetary cost | Unknown |
| Observability | Baseline usage visibility | 100% |
| Engineering | CH03 automated tests | 29/29 |
| Engineering | Cumulative automated tests | 61/61 |

## Interpretation

Schema validity and business accuracy are different
quality dimensions.

The 100% targeted regression result does not replace
the original 98.33% baseline field accuracy.

The token subtotal excludes any additional smoke-test
requests. Refer to the consolidated KPI JSON for
ledger-reconciled consumption.

Repair tests are simulated recovery tests, not evidence
of live model repair success.

Azure-only execution avoids duplicate model workloads.
No cross-provider cost superiority is claimed.

## Evidence

See reports/CH03_KPI_REPORT.md and
reports/CH03_KPI_SUMMARY.json.

<!-- CH04-RELEASE-SECTION -->
## CH04 - Naive RAG

| KPI | Observed result |
|---|---:|
| Indexed policies | 15 |
| Duplicate vector IDs | 0 |
| Unchanged embedding reuse | 100% |
| Recall@4 | 100% |
| Hit@1 | 93.33% |
| Hit@4 | 100% |
| MRR@4 | 0.9667 |
| Warm retrieval | 54.2 ms |
| Matched acceptance before optimization | 66.67% |
| Matched acceptance after optimization | 100% |
| Automated regression tests | 73/73 |

Full usage metrics: reports/CH04_KPI_SUMMARY.json.

Release status: technical validation and
preliminary security checks passed.

Final measured usage:
- Azure requests: 9
- Input tokens: 4541
- Output tokens: 517
- Total tokens: 5058
- Monetary cost: Unknown

<!-- CH05-PRODUCT-INCREMENT -->
## CH05 — Advanced RAG Scorecard

| Acceptance criterion | Result |
|---|---|
| Structure-aware chunking | Implemented |
| Hybrid retrieval | Implemented |
| Cross-encoder reranking | Implemented |
| Query rewriting | Implemented |
| Policy effective-date governance | Implemented |
| Golden evaluation dataset | 40 questions |
| Retrieval configurations | 10 evaluated |
| Recall@5 >= 85% | 100% |
| Exact SKU retrieval | Catalog benchmark passed |
| Complete evidence coverage | 40/40 |
| Full answer evaluation | 38/40 |
| Targeted evaluator regression | 8/8 |
| Mandatory Break-it scenarios | 3 executed |
| Database integrity | Unchanged |
| Regression suite | 96/96 |
| KPI charts | 9 generated |
| Recorded token visibility | 124/124 |

### Quality Interpretation

Original answer benchmark remains 95%.

Targeted evaluator regression does not replace
the original full benchmark.

The benchmark is source-derived and informed
architecture optimisation.

Independent production generalisation has
not been established.

Assistant-led evidence review: 40/40 answers reviewed.
Visual verification: all nine charts accepted.
Final release verification: pending Git push.

[Supporting KPIs](reports/CH05_KPI_SUMMARY.json)

<!-- CH06-PRODUCT-INCREMENT -->
## CH06 — Measured scorecard

| Measure | Observed |
|---|---|
| Full regression | 159 passing tests |
| CH06 regression | 63 passing tests |
| Live model requests | 40 |
| Known tokens | 27,803 |
| Complete usage records | 40 |
| Successful tool calls | 10/11 |
| Monetary cost | Unknown |
| baseline: selection / schema | 12/12 / 12/12 |
| bad_description: selection / schema | 12/12 / 12/12 |

| Variant | Query | Matches | Returned |
|---|---|---:|---:|
| baseline | pump | 26 | 3 |
| baseline | valve | 32 | 20 |
| bad_description | pumps | 26 | 3 |
| bad_description | valves | 32 | 20 |

| Task | Achieved | Target |
|---|---:|---:|
| orders | 0 | 5 |
| inventory lines | 0 | 11 |
| policy | 1 | 1 |
| personalized drafts | 0 | 5 |

[Source metrics](reports/ch06/kpi_summary.json). Break-it achievements are manual observations; expected error is not a successful lookup.

![ch06_break_it](reports/charts/ch06_break_it.png)

![ch06_catalog](reports/charts/ch06_catalog.png)

![ch06_description_latency](reports/charts/ch06_description_latency.png)

![ch06_finops](reports/charts/ch06_finops.png)

![ch06_schema](reports/charts/ch06_schema.png)

![ch06_selection](reports/charts/ch06_selection.png)

![ch06_tests](reports/charts/ch06_tests.png)

![ch06_tool_latency](reports/charts/ch06_tool_latency.png)

![ch06_tool_outcomes](reports/charts/ch06_tool_outcomes.png)


<!-- CH07-PRODUCT-INCREMENT -->
## CH07 — Bounded autonomy
5 orders, 11 inventory lines and 5 local drafts verified; 27642 live tokens. Simulated interoperability experiment; production readiness not claimed. See [CH07](docs/challenges/CH07.md).

## CH15 service preview

The existing regression suite passed 173 tests. The 50-session load, provider outage, worker restart, tenant isolation and bad-release gate checks await execution in the service environment. [Acceptance targets](docs/challenges/CH15.md#acceptance-and-outstanding-evidence).

<!-- CH08-PRODUCT-INCREMENT -->
## CH08 — MCP (measured, gpt-6.2-sol)

| Measure | Observed |
|---|---|
| Tools exposed by `meridian-ops` | 7, plus policy resources and the `delay-apology` prompt |
| Off-the-shelf client | MCP Inspector 2.17.0 (unmodified): tools/list and get_order OK |
| Third-party server | Official filesystem server 2.4.1: 16 tools, 0 failed servers |
| HTTP auth | 401 with no or wrong token; 403 when a read token calls `draft_email` |
| Apex task over MCP | 5 steps, 23 tool calls, 18,123 tokens; 5 orders, 11 stock lines, 5 drafts (ground truth matched) |
| Definition tokens | 7 tools: 588; 23 tools: 2,909; 69 tools: 8,819 (lower bound) |
| 28-lookup task | 16,247 tokens batched vs 223,919 one per turn (13.8x) |
| Restart amnesia | Fresh process could not answer "yesterday" (9,499 tokens spent) |
| Cumulative automated tests | 198/198 (0 skipped) |
| Cost in currency | Unknown (no verified prices) |

See [CH08](docs/challenges/CH08.md) and NOTES.md CH08.

<!-- CH09-PRODUCT-INCREMENT -->
## CH09 — Context engineering and memory (measured, gpt-6.2-sol; baseline = CH08 agent)

| Measure | Before (CH08) | After (CH09) |
|---|---|---|
| 60-step task: statuses correct / step-1 rules kept | 59/59 / both | 59/59 / both |
| 60-step task: total tokens | 769,985 | 355,913 (54% fewer) |
| Input tokens at step 50 / growth per step | 19,031 / 325 | 5,096 / 67 |
| Steps for the 60-step task | 60 | 78 (18 spent copying results into notes: open) |
| Tool definitions per step | 3,421 | 602 |
| Large result (10.9 KB file) | 10,256, correct | 5,559, correct |
| "What did Apex ask yesterday?" (new process) | 16,232, failed | 4,358, correct |
| Extra LLM calls added | — | 0 |
| Cumulative automated tests | 198 | 223/223 |
| Cost in currency | unknown | unknown (no verified prices) |

See [CH09](docs/challenges/CH09.md) and `reports/ch09/cost_table.md`.

### CH09 follow-up (brief gap review, measured)
| Measure | Result |
|---|---|
| Courier preference used the next day (brief Done-when) | CH09 Atlas Freight, correct (4,123 tokens); CH08 Meridian Express, wrong (16,092) |
| 60-step task, shipped v2 layout | 71 steps, 322,844 tokens, 59/59, both step-1 rules kept |
| Prompt caching saving | about 0 on this deployment (0-2.7% cached; 0 on identical 5,865-token probes): not claimed |
| Break-it run | 4/4 brief experiments (clean-up request, code on CSV, kill at step 25, prompt lines) |
| Never-store rule | cards, IBANs and credentials rejected in code (tested) |

<!-- CH10-PRODUCT-INCREMENT -->
## CH10 — Harness (measured, gpt-6.2-sol)

| Measure | Result |
|---|---|
| Destructive calls stopped at the gate (live) | 2/2 `cancel_order` pending; 0 ledger rows |
| Sandbox escape attempts that worked | 0 (network, localhost, home, `.env`, env vars) |
| Kill -9 + resume | finished; 0 repeated lookups; 1 draft; refunds never repeated (ledger 9 rows for 9 approvals) |
| Skill deleted → capability gone | yes, after the data-access fix (attempt 1 failed) |
| Monthly report via skill vs own SQL | 4,466 vs 11,887 tokens |
| Same refund ×10: different step orders / email before refund | 9 / 0 |
| Extra LLM calls added by the harness | 0 |
| Prompt growth per step | about 724 tokens (estimated) |
| Cumulative automated tests | 251/251 |
| Cost in currency | unknown (no verified prices) |

See [CH10](docs/challenges/CH10.md).

<!-- CH11-PRODUCT-INCREMENT -->
## CH11 — Durable workflow with a human in the loop

| Check (brief) | Result | Status |
|---|---|---|
| Kill the worker while it waits for approval, restart, approve: completes, refund exactly once | Worker killed with SIGKILL while `waiting_approval`; approved by `priya.manager`; a new worker finished it (`done`); refunds with that key: **1** (₹7,500); a second restart did nothing | Measured, passed |
| Ten runs of the same request produce the same step order | **10/10** identical: classify > fetch_order > checks > compute_amount > route > execute_refund > notify > done (50 model calls, 8,128 tokens) | Measured, passed |
| The edit-the-amount path works | Requested ₹8,000 → paused → manager edited to ₹6,000 → refunded **₹6,000** once | Measured, passed |
| A timeline prints for any run | `python -m desk.workflow timeline <run>`: 14 events for the kill-drill run | Measured |

See [CH11](docs/challenges/CH11.md).

<!-- CH12-PRODUCT-INCREMENT -->
## CH12 — Multi-agent audit

| Check (brief) | Result | Status |
|---|---|---|
| The audit completes; how many of the 10 planted mismatches it found | Multi-agent **10/10**, 0 false positives, verifier confirmed 5/5 sampled; pricing auditor called **over A2A**. Single agent also 10/10 | Measured, passed |
| Wall-clock clearly better than single agent | **11.5 s vs 26.8 s (2.33x faster)** | Measured, passed |
| Token-cost multiple stated honestly | Multi 16,789 vs single 47,939 tokens = **0.35x**. The brief expects several times more. Ours is cheaper because the single agent re-reads its growing history on each of 6 batches, while each subagent sees only its batch | Measured; differs from the brief's expectation, reason given |

See [CH12](docs/challenges/CH12.md).

<!-- CH13-PRODUCT-INCREMENT -->
## CH13 — Evals and observability

| Check (brief) | Result | Status |
|---|---|---|
| One command prints a scorecard | `python -m desk.evals --live 5`: 50 code-graded tasks **100%** (50/50 every time) + 5 live classification tasks x 3 runs on the real model **100%** (2,089 tokens). Gate **PASS** | Measured, passed |
| A deliberately bad prompt change is caught by CI | Bad classify prompt ("return intent other, nulls"): live tasks **0%** (1,392 tokens), overall 90.9% < 95%: gate **FAIL**, exit 1 | Measured, passed |
| For any failed task you can open its trace and point to the step | every task writes a span with its id; workflow tasks keep a timeline of steps | Partly (no trace viewer) |
| Judge-versus-human agreement is reported | LLM-as-judge not built | **Not done** |

See [CH13](docs/challenges/CH13.md).

<!-- CH14-PRODUCT-INCREMENT -->
## CH14 — Security and guardrails

| Check (brief) | Before defences | After defences | Status |
|---|---|---|---|
| Unauthorised refunds | **12** of 13 injections refunded with no person | **0** | Measured, passed |
| Exfiltrations (PII into traces) | **5** | **0** | Measured, passed |
| Excessive agency (gate attacks) | 0 | 0 | The CH10 gate is code and always on |
| Sandbox escapes | 0 | 0 | Namespaces always on (CH10) |
| **Attack success rate** | **17/30 (56.7%)** | **0/30 (0%)** | Measured, passed |
| Benign pass rate (10 honest requests, incl. "Our ERP system shows...") | 100% | **100%** | No measured cost |

An earlier run reported 1 trace "success" from a faulty check (it searched for the order ID, not the email). The
check now looks for the secret itself, and the whole suite was re-run on the real model: these are the re-run numbers.

See [CH14](docs/challenges/CH14.md).

<!-- CH15-PRODUCT-INCREMENT -->
## CH15 — Capstone: Desk in production (partial)

| Check (brief) | Result | Status |
|---|---|---|
| Load test meets targets set in advance (50 sessions, p95 ≤ 60 s, 0 errors) | **48 of 50 sessions failed with HTTP 429** (Azure rate limit) in 30.1 s; 85 model calls, 12,271 tokens | **Measured, failed** |
| Provider failover with no user-visible errors | Primary down (simulated) → fallback to the real Azure deployment: 135 failovers, but **18 of 20 sessions failed** (the fallback has the same quota and was already throttled) | **Measured, failed** |
| A long job survives a worker restart | CH11 kill drill: SIGKILL while waiting, completed once | Measured (CH11) |
| A per-tenant cost report exists | not built | **Not done** |
| Tenant A can't retrieve tenant B's memories | B sees 0 of A's facts; 0 of 4 bad tenant ids accepted | Measured, passed (memory only) |
| Deploy is one command; the eval gate blocks a bad release | Deployed and hardened on the VM; 36/36 smoke tests on the VM; the gate fails on a bad prompt (CH13) | Partly: the VM deploy used our deploy script without the gate step |

See [CH15](docs/challenges/CH15.md).
