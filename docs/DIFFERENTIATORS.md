# DESK — Competitive Differentiators

> Trusted Agentic AI for Enterprise Customer Operations

## Product Philosophy

DESK is designed around measurable intelligence,
evidence-grounded decisions, responsible autonomy,
resource accountability and continuous improvement.

Our objective is not to maximise the number of AI
components, but to maximise their demonstrated
business usefulness within defined risk boundaries.

## Why Desk is different (read this first)

Most teams will use an AI coding assistant (Kiro, Codex) for this hackathon, so working code is the baseline,
not the difference. Ours is how we decide, prove and govern what gets built. A coding assistant can write a
memory module. It won't tell you whether the memory saved money, where it made things worse, or who is allowed
to use it.

| # | Differentiator | What it means for the business | Evidence (measured, gpt-6.2-sol) |
|---|---|---|---|
| 1 | Every claim has a baseline | We show before and after on the same model and task, not "it works" | CH09 vs CH08 agent: yesterday's question answered in 4,358 tokens vs "no access" in 16,232 |
| 2 | We publish where we got worse | Judges and buyers can trust the numbers that are good | Our first result-offloading cost 13,502 tokens vs 10,256 without it; root-caused and fixed to 5,559 |
| 3 | Cost is engineered per step, not guessed | FinOps is designed in: we know which part of the prompt costs what | Tool definitions 3,421 → 602 tokens per step; batching gave the same answer for 13.8x fewer tokens (16,247 vs 223,919) |
| 4 | Code decides, the LLM reads | Rules that matter can't be talked around; fewer model calls | A prompt rule ("one call per turn") lost to an API flag, so permissions, compaction, tool search and memory are plain code with no extra LLM calls |
| 5 | Failures become product fixes | Reliability comes from real incidents, not checklists | A 429 rate limit ended a 32-step task; we reused the CH01 retry rules in the agent loop |
| 6 | Governance is built into the way we work | Nothing ships half-done; customer data never leaks into git | A spec-driven task list, a definition-of-done gate that blocks commits, a seed-data guard, pinned third-party packages, gitignored customer memory |
| 7 | Reuse, not rewrite | Lower risk: each challenge extends tested code | CH08–09 reuse the CH06 gateway, CH07 budgets, CH02 estimator and sessions, CH01 retry; 198 regression tests at CH08 |
| 8 | Persona outcomes, not features | Each feature answers "who benefits and how we know" | "What did Apex ask yesterday?": recalled 12 × MS-PMP-0001 and checked stock (12 available, not reserved) |
| 9 | Honest scope | No inflated ROI | Cost in currency is "unknown" until prices are verified; ROI is not claimed without a manual-handling baseline |

| 11 | We audit ourselves against the brief | Nothing is quietly skipped | After tagging CH09 we found 4 missing brief items (caching, memory update, courier test, Break-it), ran them, and made the commit gate require a Break-it section |
| 12 | We don't claim savings we can't see | Cost forecasts can be trusted | Prompt caching was built and measured at about 0 on our deployment, so it's left out of every forecast |
| 10 | Long tasks stay correct and get cheaper | A 60-step job can be trusted and costs about half | 59/59 correct both ways; 769,985 → 355,913 tokens; step-50 input 19,031 → 5,096. Three attempts published (429; lost statuses; passed) |
| 13 | Controls are code, and we prove them against the real model | The admin's rules hold even when the model wants to act | "Clean up the test orders": 2 cancels held at the gate, 0 changes; sandbox escape attempts 0/5; kill -9 + resume with 0 repeats |
| 14 | We test the claim, not the feature | "Delete the folder, lose the skill" is checked, not assumed | Our first skill-deletion test failed (the model rebuilt it with open data); fixed by data access and re-measured |

## Executive Evidence Matrix

| Differentiator | Demonstrated Outcome | Business Relevance |
|---|---|---|
| Evidence-driven architecture | 10 retrieval configurations evaluated | Informed technology investment |
| Retrieval intelligence | Recall@5 improved from 76.25% to 100% | More complete knowledge retrieval |
| Adaptive retrieval | 34.78% lower retrieval latency versus always-on reranking | Reduced unnecessary processing |
| Knowledge governance | Current and historical policy selection with explicit supersession | Reduced risk of outdated guidance |
| Evidence coverage protection | Complete coverage improved from 30/40 to 40/40 | More complete multi-document responses |
| Evaluator quality engineering | Two false-positive failures resolved in targeted regression | More trustworthy quality measurement |
| Responsible AI | Unsupported order status safely withheld | Reduced risk of fabricated transactional claims |
| AI FinOps | Usage captured for all 124 recorded CH05 requests | Resource accountability |
| Progressive engineering | 96/96 automated tests passed | Regression protection |
| Product-led prioritisation | Break-it experiments identify transactional capability gaps | Evidence-based roadmap |

## 1. Architecture Intelligence

![Architecture evolution](../reports/charts/ch05_architecture_evolution.png)

A cross-encoder reranker initially reduced retrieval
recall from 95% to 91.25%.

Rather than assuming that a more sophisticated AI
component would improve outcomes, we investigated
the failure and introduced contextual rewriting,
policy authority, complementary evidence protection
and selective reranking.

Final Recall@5: 100%.

Final MRR: 0.9875.

Evidence:
[Retrieval ablation](../reports/ch05/final_retrieval_ablation.json)

## 2. Quality-Aware Performance Optimisation

![Selective reranking](../reports/charts/ch05_selective_reranking.png)

Always-on reranking: 461.7 ms.

Selective reranking: 301.1 ms.

Measured retrieval latency reduction: 34.78%.

Both configurations retained 100% Recall@5 and
0.9875 MRR on the golden dataset.

A5-alt was faster than the selected architecture.
A7-alt was selected for its stronger ranking quality
and explicit policy governance.

This is a conscious product trade-off.

## 3. Knowledge Governance

DESK distinguishes between current and historical
policies and applies explicit supersession rules.

Business example:

- Opened-item return window in 2025: 30 days.
- Applicable 2026 return window: 14 days.
- Historical questions retain historical evidence.
- Comparison questions retain both policy versions.

This reduces the risk of presenting outdated
policy information as current guidance.

## 4. Evaluation of the Evaluator

![Answer quality](../reports/charts/ch05_answer_quality.png)

The original 40-question benchmark achieved
95% overall answer quality.

Two failures were traced to missing runtime
evaluation-date context in the faithfulness judge.

The evaluator was corrected and tested against
six existing answers and two negative controls.

Targeted regression: 8/8 passed.

The original benchmark is preserved unchanged.
A fresh 100% full-benchmark result is not claimed.

Evidence:
[Original evaluation](../reports/ch05/answer_evaluation_summary.json)
and
[Judge regression](../reports/ch05/judge_context_regression.json)

## 5. AI FinOps Intelligence

![FinOps allocation](../reports/charts/ch05_finops_allocation.png)

CH05 recorded 110,813 tokens across 124 requests.

- Answer generation: 42,143 tokens.
- Faithfulness evaluation: 66,728 tokens.
- Query rewriting: 1,942 tokens.

Evaluation accounted for approximately 60.22%
of cumulative recorded CH05 token consumption.

Product decision: keep the faithfulness judge
outside the default customer-facing request path.

Monetary cost remains unknown because model
pricing is not configured.

Evidence:
[FinOps reconciliation](../reports/ch05/final_finops.json)

## 6. Engineering Maturity

![Engineering maturity](../reports/charts/ch05_engineering_maturity.png)

The product evolves incrementally while retaining
regression coverage for previous capabilities.

CH01: 14 tests.
CH02: 32 tests.
CH03: 61 tests.
CH04: 73 tests.
CH05: 96 tests.

CH05 final regression: 96/96 passed.

Evidence:
[Regression execution](../reports/ch05/final_regression.txt)

## 7. Responsible AI and Product Prioritisation

The mandatory Break-it experiments demonstrate
the current boundary between knowledge assistance
and transactional operations.

DESK can explain policies and calculate discounts,
but cannot verify live order status or execute
order cancellation in CH05.

The order database remained unchanged during
the experiments.

This capability gap provides the business
justification for CH06 tool calling.

Evidence:
[Break-it experiments](../reports/ch05/break_it.json)

## Evidence Boundaries

- The benchmark contains 40 source-derived questions.
- The same dataset informed architecture optimisation.
- Independent generalisation is not established.
- Latency measurements are single-environment results.
- Citation validation does not guarantee semantic truth.
- LLM-based evaluation may contain model bias.
- Business benefits are expected outcomes, not measured ROI.
- Production-scale performance is not yet established.
- Transactional autonomy is not implemented in CH05.

## Competitive Positioning

DESK combines AI capability development with
product ownership, measurable quality, governance,
FinOps and evidence-driven architectural decisions.

Every new capability must demonstrate a business
purpose, a measurable outcome, a governance
mechanism and supporting evidence.

<!-- CH06-PRODUCT-INCREMENT -->
## CH06 — Evidence-backed controlled execution

Tool Trust Gateway separates model proposals from execution. Catalog defect resolution demonstrates continuous quality improvement beyond schema validity. Break-it drives product prioritization. See [CH06](challenges/CH06.md) and [decisions](decisions/CH06.md).


<!-- CH07-PRODUCT-INCREMENT -->
## CH07 — Bounded autonomy
5 orders, 11 inventory lines and 5 local drafts verified; 27642 live tokens. Simulated interoperability experiment; production readiness not claimed. See [CH07](challenges/CH07.md).
