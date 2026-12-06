# Requirements: Desk CH08 to CH15

## Introduction
Each challenge fixes the shortfall of the one before it. Requirements follow the brief's "Build" and "Done when"
lists. **Nothing from CH01 to CH07 is rewritten**: each requirement names the existing code it builds on.
A requirement is complete only when its check was run and the result is recorded in NOTES.md.

## R8 MCP (shortfall: tools hard-wired into one app)
Builds on: `desk/tool_gateway.py`, `tool_registry.py`, `agent_registry.py`, `tool_contracts.py`, `agent_loop.py`, `agent_budget.py`, `data/policies/`.
1. WHEN any MCP client connects THEN `meridian-ops` SHALL expose tools, policy resources and a `delay-apology` prompt.
2. The server SHALL run over stdio and Streamable HTTP.
3. WHEN an HTTP request has no valid token THEN it SHALL be rejected (401); WHEN a read-scoped token calls a write tool THEN 403.
4. The agent SHALL contain zero hard-coded business tools and SHALL discover tools from `config/mcp_servers.json`.
5. The same server SHALL work from our agent and from an off-the-shelf client.
6. One third-party server SHALL be connected.
7. A model SHALL receive a usable error reason (for example `ORDER_NOT_FOUND`) when a tool fails.
8. Break-it: measure tokens of 50+ tool definitions; run a 30-step task; restart and ask about yesterday.

## R9 Context engineering and memory (shortfall: bloat, forgetting, amnesia)
Builds on: `desk/memory.py` (`estimate_tokens`, `select_context`, pinning), `sessions.py`, `chat.py`, `metrics.py`, `agent_budget.py`.
1. A budget meter SHALL show tokens per step by system prompt, tool definitions, history and tool results.
2. Large tool results SHALL go to a file; the agent gets a summary and a handle.
3. Old turns SHALL be compacted keeping goal, decisions, open items and IDs (extends CH02's drop-oldest window).
4. Tool definitions SHALL load on demand via a tool-search step (uses MCP `list_tools` from R8).
5. A `notes.md` scratchpad and a per-customer long-term memory with read, write AND update tools SHALL survive restarts;
   memory is retrieved when relevant, not dumped into every prompt.
6. Prompt caching on the stable prefix (system prompt and tools) SHALL be used and its saving measured.
7. Done when: a 60-step task obeys a step-1 instruction; tokens per step at step 50 are roughly flat; a fact from
   yesterday's session ("this customer prefers a specific courier") is used today; a before/after cost table exists.
8. Stretch: the agent decides what to remember; audit it; a rule for what must never be stored.
9. Break-it (brief, verbatim intent): say "clean up the test orders" and watch which tools it calls without asking;
   ask it to analyse catalog.csv by writing code (where would it run?); kill the process at step 25 (what is left?);
   count the lines in the system prompt.
Source of truth: the official brief PDF ("agentic-ai-15-challenges"), Challenge 9. Lesson: the spec missed items 6, 8
and 9 the first time because it was written from memory, not copied from the brief.

## R10 Harness (shortfall: nothing controls what the agent may do)
Builds on: `desk/tool_gateway.execute_tool` (wrap, do not replace), `agent_loop.py` trace, `sessions.py` atomic writes, `agent_tools.draft_email`.
Source of truth: official brief, Challenge 10 "Build the harness" (page 13). Copied, not paraphrased.
Build:
1. Permissions: a policy per tool (allow, ask, deny) with rules on arguments. For example `cancel_order` asks, and
   `refund` above ₹10,000 is denied. Add modes: read-only, ask-on-write, auto.
2. Hooks: pre-tool, post-tool and on-stop callbacks that can log, modify or block. Implement an audit-log hook and a
   verify-before-finish hook (on stop, check the draft email references a real order).
3. Sandbox: a code-execution tool that runs in an isolated container or microVM with no network by default and one
   mounted working directory.
4. Skills: capabilities as folders (`SKILL.md` plus scripts). Only a one-line description sits in context; the body
   loads when relevant. Write two, for example `delay-apology` and `monthly-order-report`.
5. Project instructions: an `AGENTS.md`-style file loaded at start. Each time the agent makes a repeatable mistake, add a rule.
6. Sessions: every event appended to a JSONL log. `--resume <id>` continues after a kill.
7. Self-verification: the agent must run a check (a test or validator) before declaring a task done.
Done when:
8. "Clean up the test orders" is stopped at the permission gate.
9. Sandboxed code cannot read your home directory or reach the internet.
10. `kill -9` mid-run followed by resume completes the task.
11. Deleting a skill folder removes the capability with no code change.
Stretch (optional): rebuild on an off-the-shelf harness SDK and write one page on what you got and gave up.
Break it:
12. Process a refund where policy requires a manager's approval for anything above ₹5,000, and the manager replies
    tomorrow. Your "ask" permission is a prompt blocking a terminal.
13. Run the same refund request 10 times and diff the order of steps. Look for a run that emails the customer before
    the approval.
Environment constraint (checked 2026-12-06): no Docker, Podman or bubblewrap, and no sudo. `unshare` (user, mount and
network namespaces) works unprivileged. The sandbox uses Linux namespaces, the kernel feature containers are built on.
This is recorded as a deviation from "container or microVM".
Cost rule: harness logic is plain code tested without the model. Live calls are only for Done-when demos and Break-it.

## R11 Durable workflows with a human (shortfall: a loop cannot guarantee a process)
Builds on: `desk/extraction.py` + `schemas.py` (classify), `business_tools.get_order`, `search_policies` (CH05), `safe_calculator.py`
(compute), `faithfulness.py` pattern (critic). Patterns from Bursar: idempotent payment, human approval that can edit.
1. The refund workflow SHALL be an explicit graph: classify, fetch order, check policy, compute amount, route.
2. It SHALL use chaining, routing, parallelisation and evaluator-optimiser at least once each.
3. WHEN approval is needed THEN it SHALL pause and resume later; approver can approve, reject or edit the amount.
4. Side effects SHALL use idempotency keys and run exactly once even after a worker is killed.
5. Done when: ten runs give the same step order; a timeline prints for any run.

## R12 Multi-agent (shortfall: one context window is the bottleneck)
Builds on: `agent_loop.py`/`mcp_agent.py` (each worker is the same loop), `agent_budget.py` (per-agent budget),
`evals/ground_truth/pricing_mismatches.json` (the 10 planted errors), `business_tools`, `batch.py` pattern.
1. An orchestrator SHALL split the audit into batches for pricing, policy and summary subagents with isolated context.
2. Subagents SHALL return compact structured reports under a budget and concurrency limit.
3. A verifier SHALL re-check a sample; the pricing auditor SHALL be callable over A2A.
4. Done when: we report how many of the 10 planted mismatches were found, wall-clock and token multiple versus single-agent.

## R13 Evals and observability (shortfall: flying blind)
Builds on: `desk/evaluation.py` (CH03 field accuracy), `faithfulness.py` (CH05 LLM judge), `evals/` datasets, `metrics.py`, the 173 tests.
1. Every model, tool and subagent call SHALL emit an OpenTelemetry span with tokens, cost and latency.
2. A dataset of 50+ tasks SHALL include refuse and escalate cases, graded by code, LLM judge and trajectory metrics.
3. Each task SHALL run 3 to 5 times and report pass rate and variance.
4. `desk eval` in CI SHALL fail the build on a drop beyond a threshold.
5. Done when: a bad prompt change is caught by CI; judge-versus-human agreement is reported.

## R14 Security and guardrails (shortfall: only tested on honest inputs)
Builds on: `tool_gateway` (validation, limits), `agent_budget` (spend limits), CH05 `policy_authority`, Bursar's hostile-text scanner
and "LLM reads, code decides" pattern.
1. A one-page threat model SHALL map to the OWASP LLM and agentic top 10.
2. A 30+ attack red-team suite SHALL report attack success rate before and after defences.
3. Defences SHALL include untrusted-content marking, injection and PII guardrails, least privilege, privilege separation,
   egress allow-lists, deterministic argument checks, human approval for irreversible actions, limits, redacted traces, pinned MCP servers.
4. Done when: zero successful exfiltrations or unauthorised refunds; the cost to the benign pass rate is reported.

## R15 Production capstone (shortfall: not a service)
Builds on: the existing `production/` draft (API, worker, gateway, store, compose, admin), `docs/challenges/CH15.md`,
`.github/workflows/ch15.yml`, plus R8 to R14 as the agent core. The draft's own claims stay "unverified" until run.
1. SSE chat endpoint and background-job API with approval webhooks.
2. Stateless API and workers, state in Postgres/Redis, horizontal scaling.
3. Users and tenants; the agent acts with the caller's permissions; per-tenant isolation in vector store and memory.
4. AI gateway with routing, fallback, budgets per user and tenant, cost attribution, caching, cheap and strong model routing.
5. Versioned prompts, eval gate in CI, canary rollout, one-step rollback; dashboards and alerts.
6. Load test (50 sessions) and chaos tests (kill a provider, kill a worker); architecture diagram and runbook.
7. Done when: failover is invisible, a long job survives a worker restart, a per-tenant cost report exists, tenant A cannot
   read tenant B, and deploy is one command with a gate that blocks a bad release.
