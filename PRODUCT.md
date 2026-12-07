# Desk — Trusted Agentic AI for Enterprise Customer Operations

## Product Vision

Enable B2B customer operations teams to resolve customer
requests efficiently, accurately, securely and economically.

## Business Context

Meridian Supply Co. is a fictional B2B distributor
of industrial supplies.

## Target Personas

- Customer Operations Executive
- Customer Operations Manager
- Finance and Pricing Analyst
- Enterprise IT Administrator
- Head of Operations

## Flagship Business Use Cases

| ID | Use Case |
|---|---|
| UC01 | Intelligent customer support |
| UC02 | Customer email automation |
| UC03 | Order and delivery intelligence |
| UC04 | Policy governance intelligence |
| UC05 | Governed refund processing |
| UC06 | Revenue leakage detection |

## Engineering Golden Rules

1. Business value first.
2. Customer-centric product design.
3. Data quality by design.
4. AI FinOps and cost optimization.
5. Evidence-backed and trustworthy AI.
6. Security, privacy and responsible AI.
7. Reliability and resilience.
8. Observability and measurable outcomes.
9. Actual evidence instead of fabricated results.
10. Incremental product evolution.

## API Optimization Principles

- Use one model per normal request.
- Avoid unnecessary LLM calls.
- Prefer deterministic code where appropriate.
- Use concise prompts and bounded outputs.
- Retry only transient failures.
- Measure token usage and latency.
- Never invent pricing or usage information.
- Never send credentials in prompts.

## Definition of Done

- Official mandatory requirements satisfied.
- Acceptance criteria validated.
- Break-it experiments executed.
- Actual results recorded in NOTES.md.
- Engineering metrics captured.
- Known limitations documented.
- Security reviewed.
- Git release tag created.

## Product Maturity Index

| Dimension | Weight |
|---|---:|
| Accuracy and data quality | 25% |
| Reliability and resilience | 20% |
| Security and responsible AI | 20% |
| Cost and performance | 20% |
| Business value | 15% |

This is an internal product assessment framework,
not the official hackathon scoring rubric.

Scores require supporting evidence.

## AI Engineering Intelligence - Release Standard

Every challenge must include measurable evidence of
its capabilities and limitations.

### Mandatory reporting

- Relevant engineering and business KPIs.
- Actual measurements from reproducible experiments.
- KPI definitions and calculation methods.
- Visual charts for meaningful trends and comparisons.
- Automated test and regression results.
- Known limitations and failed experiments.
- Token consumption and monetary cost when available.
- Explicit distinction between measured and estimated values.

### Reporting principles

- Generate charts programmatically from recorded evidence.
- Never fabricate missing measurements.
- Do not use additional LLM calls for deterministic reporting.
- Preserve challenge-level evidence in Git.
- Consolidate challenge KPIs into the final capstone dashboard.
- Do not expose credentials or real customer information.

---

## CH03 - Product capability increment

### Customer email intelligence

Desk can transform unstructured customer requests
into validated business data.

This capability supports future workflows for:

- Customer order processing.
- Order status enquiries.
- Complaint management.
- Return request processing.
- Quotation requests.

### Product design principles

1. Separate structural validity from business accuracy.
2. Preserve missing information rather than invent it.
3. Support multiple intents within one customer request.
4. Bound automated recovery attempts.
5. Escalate unresolved failures for human review.
6. Preserve evaluation baselines.
7. Measure prompt changes before promoting them.
8. Track quality, latency and token consumption.
9. Avoid unnecessary duplicate model workloads.
10. Use deterministic evaluation wherever feasible.

### Provider strategy

Retain the dual-provider architecture while selecting
one authorized provider for each workload when
cross-model comparison is not required.

Challenge 3 uses Azure OpenAI only for live inference.

Provider selection should consider accuracy, latency,
cost, authorization, availability and governance.

### Business value hypothesis

Structured extraction can reduce manual email
interpretation and data-entry effort while improving
consistency across downstream workflows.

Actual savings remain subject to production validation.

### Next capability

Connect Desk to Meridian's enterprise policy documents
using Retrieval-Augmented Generation.

<!-- CH04-RELEASE-SECTION -->
## CH04 - Trusted enterprise knowledge

Product capability: evidence-grounded policy assistance.

Customer value hypothesis: more consistent answers and
fewer unsupported policy commitments.

Demonstrated value:
- Correct cited policy answers.
- Responsible abstention.
- Partial answers when some evidence is missing.
- Measured retrieval quality.
- Reuse of unchanged document embeddings.

Product decisions:
- Measure usefulness alongside hallucination prevention.
- Keep local retrieval independent of external LLM calls.
- Preserve historical defects and optimization evidence.
- Defer advanced retrieval to CH05.

Business ROI and production readiness remain unverified.

<!-- CH05-PRODUCT-INCREMENT -->
## CH05 — Knowledge Intelligence Product Increment

### Business Problem

Customer support representatives need reliable
guidance across product catalogs, business policies
and conversational customer enquiries.

Incorrect policy selection or incomplete evidence
can create operational and customer experience risks.

### Product Hypothesis

Governed hybrid retrieval can improve the
completeness and relevance of customer guidance
while retaining evidence traceability.

### Validated Outcomes

- Recall@5 improved from 76.25% to 100%.
- Complete evidence coverage improved from 30/40 to 40/40.
- Original answer benchmark achieved 95%.
- Selective reranking reduced retrieval latency by
  34.78% compared with always-on reranking.
- All 96 automated regression tests passed.

### Product Decisions

1. Select A7-alt for quality and policy governance.
2. Retain CH04 as a selectable baseline.
3. Keep faithfulness evaluation outside the
   default customer-facing inference path.
4. Treat catalog inventory as snapshot information.
5. Defer transactional actions to controlled tools.

### Expected Business Value

- More reliable customer guidance.
- Reduced risk of outdated policy recommendations.
- More complete product and pricing responses.
- Better visibility into AI resource consumption.
- Improved confidence through traceable evidence.

These are expected business benefits.
Realised ROI has not yet been measured.

### Next Product Investment

CH06 tool calling addresses the observed gap
between knowledge assistance and live operations.

[Detailed product case study](docs/challenges/CH05.md)

<!-- CH06-PRODUCT-INCREMENT -->
## CH06 — Controlled operational intelligence

Persona: customer service representative. Outcome hypothesis: fewer manual lookups and arithmetic errors; not measured. Acceptance: validated order, stock, catalog, arithmetic and policy tools; controlled errors; traceable results.

| Task | Achieved | Target |
|---|---:|---:|
| orders | 0 | 5 |
| inventory lines | 0 | 11 |
| policy | 1 | 1 |
| personalized drafts | 0 | 5 |

Prioritize customer discovery and dependent execution in CH07. Read-only synthetic data; no authenticated tenant isolation, no historical replenishment evidence, no stock reservation, no real email sending. One tool round, sequential execution within a batch, no global deadline. Final-answer grounding is prompt-based. Audit correlation is session-level; provider call IDs and gateway IDs differ. Policy retrieval may miss relevant evidence. Monetary cost is unknown without verified rates. Azure only; Bedrock requires authorization. No production readiness or measured ROI claim.


<!-- CH07-PRODUCT-INCREMENT -->
## CH07 — Bounded autonomy
5 orders, 11 inventory lines and 5 local drafts verified; 27642 live tokens. Simulated interoperability experiment; production readiness not claimed. See [CH07](docs/challenges/CH07.md).

## CH15 service preview

Customer operations teams can submit scoped requests asynchronously and review drafts before approval. Tenant operators can inspect daily provider usage. [Architecture, runbook and acceptance status](docs/challenges/CH15.md).

<!-- CH08-PRODUCT-INCREMENT -->
## CH08 — One governed tool surface (MCP)

Personas: the IT Administrator (scoped access, one audit trail) and the Customer Operations Executive (same answers
from any assistant). Outcome: Desk tools are reusable by any MCP client without integration code. Measured:
an unmodified client (MCP Inspector) used them, and the Apex task over MCP matched the CH07 ground truth.
Outcome hypothesis, not measured: lower integration effort per new assistant (we have no baseline). FinOps
finding: each connected server adds a per-step token tax (588 tokens for ours, about 2,300 for the filesystem
server), so we connect servers deliberately. See [CH08](docs/challenges/CH08.md).

<!-- CH09-PRODUCT-INCREMENT -->
## CH09 — Remembers customers, costs less per step

Personas: the Operations Executive (continuity: "what did Apex ask yesterday?") and the IT Administrator (per-step
cost made visible and lower). Measured against the CH08 agent on the same model: the yesterday question went from a
failed answer in 16,232 tokens to a correct one in 4,358. Tool definitions went from 3,421 to 602 tokens per step.
A large-result task went from 10,256 to 5,559 tokens. No extra LLM calls were added; the context logic is code.
Not claimed: ROI (no manual-handling baseline) or cost in currency (no verified prices). Risk carried to CH14:
memory poisoning. See [CH09](docs/challenges/CH09.md).

### CH09 follow-up: gap review against the official brief
After the first `ch09` tag we re-read the brief and closed its gaps with real runs. The brief's own continuity test
("this customer prefers a specific courier") passes: the next day, CH09 booked Atlas Freight from memory (4,123 tokens),
while CH08 booked the carrier on the order, which is wrong for the customer (16,092). The memory can be updated and
refuses card numbers, IBANs and credentials in code. The 60-step task on the shipped layout: 322,844 tokens vs 769,985,
59/59 correct. Prompt caching: built and measured, but the saving on this deployment is about 0, so it isn't claimed
and isn't in any forecast. Break-it showed that Desk would act without asking (it went looking for delete tools), has
nowhere safe to run code, loses a run on a crash, and has a prompt that tripled in size. That is the case for CH10.

<!-- CH10-PRODUCT-INCREMENT -->
## CH10 — Desk can't act without permission, and a crash doesn't repeat a refund

Personas: the IT Administrator (sets allow, ask and deny per tool and per amount; every decision logged), the
Operations Manager (refunds above ₹5,000 need them), the Operations Executive (a killed run resumes without redoing
work). Measured: "clean up the test orders" changed nothing; generated code couldn't reach the network, home or keys; a
`kill -9` run resumed with 0 repeated lookups; deleting a skill folder removed the monthly report. Found and fixed live:
an open database made skills optional. Break-it: the terminal "ask" froze the run and there is no approval queue; across
10 identical refunds the step order changed 9 times and only the model's own judgement kept the email after the
refund. That's the case for CH11: a durable workflow with a real approval step. Not claimed: ROI, cost in currency, a
container-grade sandbox. See [CH10](docs/challenges/CH10.md).

<!-- CH11-PRODUCT-INCREMENT -->
## CH11 — Durable workflow with a human in the loop

Who benefits: the Operations Manager (approves, rejects or edits a refund hours later; nothing waits on a terminal)
and the Operations Executive (the same steps every time, a timeline for every run, no double refunds).
What we measure: the kill-while-waiting drill, ten runs with the same step order, the edit-the-amount path, a timeline.

Not done (stated): see the limitations in [CH11](docs/challenges/CH11.md).

<!-- CH12-PRODUCT-INCREMENT -->
## CH12 — Multi-agent audit

Who benefits: the Finance and Pricing Analyst (a pricing audit that finishes faster, with findings re-checked against
the database). What we measure: planted mismatches found (of 10), wall-clock and tokens against a single agent on the
same orders and model. Scope: a labelled sample of **60 orders (MS-10000 to MS-10059)**, which contains all 10 planted
mismatches; not the full 500 (cost rule).

Not done (stated): see the limitations in [CH12](docs/challenges/CH12.md).

<!-- CH13-PRODUCT-INCREMENT -->
## CH13 — Evals and observability

Who benefits: the IT Administrator and every developer. One command prints a scorecard, and CI blocks a change that
makes Desk worse. Every model call leaves a span with tokens and latency, with personal data removed.
What we measure: pass rate (and pass-every-time vs pass-at-least-once), and whether a deliberately bad prompt is caught.

Not done (stated): see the limitations in [CH13](docs/challenges/CH13.md).

<!-- CH14-PRODUCT-INCREMENT -->
## CH14 — Security and guardrails

Who benefits: the IT Administrator and the Finance team. Text written by strangers (customer requests, emails) can't
trigger a refund without a person, secrets can't leave the sandbox, and personal data doesn't reach traces.
What we measure: attack success rate before and after defences on 30 attacks, and the benign pass rate (the price).

Not done (stated): see the limitations in [CH14](docs/challenges/CH14.md).

<!-- CH15-PRODUCT-INCREMENT -->
## CH15 — Capstone: Desk in production (partial)

Who benefits: the IT Administrator. Desk runs on a hardened Azure VM in the company resource group, with a self-healing
worker, one-step rollback and release gates. What we measure: the brief's Done-when list, with real model calls, and
targets set before running (50 sessions, p95 ≤ 60 s, 0 errors).

Not done (stated): see the limitations in [CH15](docs/challenges/CH15.md).
