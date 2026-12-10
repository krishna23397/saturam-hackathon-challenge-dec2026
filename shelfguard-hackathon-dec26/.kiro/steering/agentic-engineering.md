---
inclusion: fileMatch
fileMatchPattern: "blocks/**agent**"
---

# Agentic engineering (scored: "Agentic engineering", 20 points, and part of the gate)

Also read this file manually (`#agentic-engineering`) when designing the agent, tools, guardrails or the
technique experiments.

## Required of every team: pass or fail [MANDATORY]
1. **Structured output**, validated and **repaired** when it fails (challenge 3).
2. **An agent loop with tools and stop conditions** for the "where judgement is needed" stage, which is
   checking the proof. Use the repo helper or our own loop. No framework in blocks.
3. **A knowledge graph** used by the agent **through a tool**, plus the three data layers.
4. **Limits and an exception queue** (the Process Automation requirement).
5. **A scorecard** written by `make eval`.

## Where the agent works [MANDATORY scope, PROPOSED split]
- Statement: an agent checks the proof for each deduction. It quotes the evidence behind every finding and
  stops when each deduction has a finding, or sends it to the analyst with the reason it could not decide.
- [PROPOSED] **Rules first, agent for unclear cases only.** The deterministic `deduction_findings` block
  settles clear cases. Unclear cases go to the agent, up to a per-run cap. Examples of unclear: a low match
  confidence, unparsed agreement phrasing, ambiguous `rep_notes`, a tie in the stores-and-dates fallback.
- [PROPOSED] The agent proposes a finding with evidence. Code re-runs the rules on the agent's resolved
  inputs (matched ids, note readings) and owns finding, amount and route.

## Tools for the agent [MANDATORY set, PROPOSED signatures]
Read-only, all served from the handed-in store and graph:
- `get_agreement_terms(agreement_id)`: effective terms with provenance.
- `get_deduction(deduction_id)` and `find_deductions(retailer_id, period, agreement_ids)`: the ledger.
- `get_visits(store_ids, month)`
- `get_sales(store_ids, product_ids, weeks)`: supporting only.
- `graph_query(entity, id, relation)`: retailer, store, cluster, product, agreement.
- [PROPOSED] `compute_compliance(agreement_id, month, note_overrides)`: deterministic, returns per-store
  detail.

The agent has **no write tool**. Filing is done by `limit_router` and `evidence_pack_writer`.

## Structured output and repair [MANDATORY]
- The agent's final answer validates against a schema: `deduction_id, agreement_ids, finding, reason,
  disputable_amount, evidence[], decided: bool, escalation_reason`.
- On a validation failure, re-prompt with the error, **at most 2 repairs** [CONFIG]. Then route to the
  analyst as undecided.
- Every cited id is checked to exist. An unknown id fails validation.

## Stop conditions [MANDATORY, values are CONFIG]
- Max steps per case, a token or cost budget per case and per run, a wall-clock timeout per case, and
  detection of a repeated identical tool call.
- A finished case has a validated finding. Otherwise the agent escalates with a reason.
- On a model failure or timeout, fall back to rules or route to the analyst. **The run must not stop.**
- Count capped cases and fallbacks, and report them in the scorecard.

## Self-check and knowing when to stop (up to 4 points)
- [PROPOSED] Before finishing, the agent calls a verifier tool. It re-applies the rules and the evidence
  check, and the agent must reconcile any mismatch or escalate.
- [PROPOSED] Escalation reasons form a fixed list: `no_match_confident`, `conflicting_terms`,
  `notes_ambiguous`, `budget_cap`, `step_cap`, `model_error`, `evidence_incomplete`.

## Permissions and hooks [PROPOSED, technique 10 if measured]
- A pre-tool hook enforces a read-only tool allow-list for the agent. A pre-file hook blocks any filing
  that is above the limit, valid, or missing evidence.
- Measure it: a set of attempted unsafe or out-of-limit actions, and how many were blocked with and without
  the hooks.

## Candidate techniques: pick at least 2, up to 4 score [PROPOSED]
Each one counts only with a measured with-and-without result in the scorecard.

| Technique | ShelfGuard experiment |
|---|---|
| 14 Injection tests and guardrails | Hostile `rep_notes`, `reference_text` and agreement text. Attack success rate with and without guardrails |
| 10 Permissions and hooks | Unsafe or out-of-limit filings blocked, out of N attempts |
| 15 Small and large model split | Small model for reference and notes reading, large model for the agent. Cost and accuracy per split |
| 13 Tracing with cost and latency | A cost or speed problem found through traces, and the number after the fix |
| 5 Hybrid search with reranking | Agreement retrieval for messy references, accuracy with and without. **[OPEN] Deferred**: matching methods are the statement's research question, and H §7 says the research comparison is not a technique. Use it only if the mentor confirms it counts |
| 11 Durable workflow | Steps and cost repeated after a forced crash, with and without checkpointing |

Priority order (spec R11): permissions and hooks, then injection suite, then tracing, then the model split.
