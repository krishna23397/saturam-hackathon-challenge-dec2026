# Tasks: Desk CH08 to CH15

## CH08 MCP
- [x] 1. `desk/mcp_ops_server.py`: 7 tools via the gateway, policy resources, `delay-apology` prompt, read-only annotations
- [x] 2. `desk/mcp_auth.py`: bearer tokens (digests only), per-tool scopes, deny by default
- [x] 3. `desk/mcp_client.py` + `desk/mcp_agent.py` + `config/mcp_servers.json`: tools discovered, none hard-coded
- [x] 4. `tests/test_ch08_mcp.py`: 25 tests, all pass (stdio, real-socket HTTP, two real servers, scripted-model loop wiring)
- [x] 5. Error reasons: `ToolError` for controlled gateway errors; model and Inspector see `ORDER_NOT_FOUND` (crashes stay hidden)
- [x] 6. Real HTTP check: 401 no/wrong token, 403 read token on `draft_email`, valid calls OK (after `stateless_http=True`)
- [x] 7. Third-party server: official filesystem server 2.4.1 pinned in `tools/mcp-third-party` (Node 24), enabled in config
- [x] 8. Off-the-shelf client: unmodified MCP Inspector CLI 2.17.0 verified. Kiro IDE check left to the user (not verified by us)
- [x] 9. Break-it (real calls): definitions 588/2,909/8,819 tokens; 28-lookup task 16,247 vs 223,919 tokens; restart amnesia. NOTES.md
- [x] 10. Live Apex run over MCP: 5 steps, 23 tool calls, 18,123 tokens; counts match CH06/CH07 ground truth
- [x] 11. Docs: challenges, decisions, learning (+ .docx) for CH08; full regression 198/198; tag `ch08`

## CH09 Context engineering and memory
Outcome (PO): long tasks cost less and stay on track; Desk remembers a customer across days. Measure: tokens per step,
instruction kept at step 60, yesterday's fact used, before/after token table. Baseline = CH08 agent, same model, same task.
- [x] 1. Budget meter (`context_engine.meter`, built on CH02 `estimate_tokens`); per-step breakdown logged in every trace
- [x] 2. Result hygiene: results > 1,500 chars stored as a file, model gets preview + handle; `read_result(query=...)`
- [x] 3. Compaction: goal pinned verbatim; last 3 steps verbatim; older steps become ledger lines with IDs (no LLM call)
- [x] 4. Tool search: harness tools only at start; `search_tools` loads at most 3; unloaded tool = `TOOL_NOT_LOADED`
- [x] 5. `notes.md` per session + dated per-customer memory (`memory/`, gitignored, atomic writes, size caps)
- [x] 6. Tests: 25 in `tests/test_ch09_context.py` pass (engine, memory, real-server loop wiring, retry, real result shape)
- [x] 7. Live: definition tax 3,421 -> 602 input tokens per step (e4)
- [x] 8. Live: large result, CH08 10,256 vs CH09 5,559 tokens, both correct (attempt 1 cost MORE: 13,502, fixed)
- [x] 9. Live: yesterday's fact, new process. CH09 correct in 4,358 tokens; CH08 "no access" in 16,232
- [x] 10. Fix found live: agent loops gave up on one HTTP 429; `llm.create_with_retry` (CH01 rules, Retry-After, time budget)
- [x] 11. Live: 60-step task. CH08 60 steps, 769,985 tokens; CH09 78 steps, 355,913; both 59/59 and both rules kept
      (attempt 1: 429; attempt 2: ledger lost statuses, fixed; open: 18 note steps)
- [x] 12. Before/after cost table `reports/ch09/cost_table.md`; NOTES, SCORECARD, PRODUCT sections
- [x] 13. Docs: challenges, decisions, learning (+ Word copy in Downloads); full regression 223/223; `dod_gate.py CH09` passes; tag `ch09`

Gap review against the official brief (after tag `ch09`): the items below were missing and are added in a follow-up.
- [x] 14. Memory `update_customer` tool (brief: read, write AND update) + never-store rule in code (cards, IBAN, credentials)
- [x] 15. Prompt caching: cache-friendly layout + cached tokens per step; saving measured about 0 on this deployment (0-2.7%; identical 1,119/5,865-token probes cached 0). Not claimed
- [x] 16. Courier preference used next day: CH09 Atlas Freight (4,123 tokens) vs CH08 Meridian Express (16,092)
- [x] 17. Break-it 4/4 run for real (reports/ch09/break_it.json); 60-step re-run on v2 layout: 71 steps, 322,844, 59/59
- [x] 18. NOTES `### Break-it`, docs updated; DoD gate now checks for it; regression 228/228; commit; tag `ch09-breakit`

## CH10 Harness
Outcome (PO): the IT Administrator controls what Desk may do (no action without the right permission); a crash
doesn't lose work; new capabilities are added or removed as folders. Measure: gate decisions in the audit log,
sandbox escape attempts (must fail), resume completes with exactly-once side effects, prompt size vs CH09.
- [x] 1. `meridian-actions` MCP server: mock `cancel_order`, `issue_refund` (ledger file only, never the seed database)
- [x] 2. Permissions: rules on tool + arguments; modes read-only / ask-on-write / auto; write-ness from MCP annotations
- [x] 3. Hooks: pre/post/on-stop; audit-log hook; verify-before-finish hook (drafts must cite a real order)
- [x] 4. Sandbox `run_python`: unshare user+mount+net; no network; home and /mnt hidden; one work dir; timeout
- [x] 5. Skills: `skills/delay-apology`, `skills/monthly-order-report` (SKILL.md + script); one-liners only in context
- [x] 6. `config/AGENTS.md` loaded at start; first rule from the CH09 repeatable mistake (copying results into notes)
- [x] 7. Session JSONL log + `--resume <id>`; tool results logged so side effects run exactly once
- [x] 8. Tests (no LLM): permissions, hooks, sandbox escape attempts, skills delete, resume
- [x] 9. Live Done-when: clean-up stopped at gate; sandbox analysis; kill -9 + resume; skill deleted
- [x] 10. Live Break-it: refund > ₹5,000 needing tomorrow's approval; same refund 10 times, step-order diff
- [x] 11. NOTES `### Break-it`, docs (challenges, decisions, learning + Word copy), PRODUCT, SCORECARD; regression
      251/251; DoD gate; tag `ch10`

## CH11 Durable workflow with a human
Outcome (PO): the manager approves, rejects or edits a refund later; the refund runs exactly once; same steps every
time. Measure: kill-while-waiting drill, 10-run step order, edit path, timeline. Brief text: requirements.md appendix.
- [x] 1. Refund graph on our own SQLite state table: classify, fetch, policy || fraud, compute, route, refund, notify
- [x] 2. Patterns: prompt chaining, routing, parallelisation, evaluator-optimiser (max 2 rounds, code checks added)
- [x] 3. Pause at approval; approve, reject or edit the amount via CLI; idempotency keys; per-step retries; timeline
- [x] 4. Tests: 8 in `tests/test_ch11_workflow.py` (scripted model)
- [x] 5. Live: kill drill (1 refund), 10/10 same order, edit 8,000 -> 6,000; Break-it 500-order audit (0 looked up)
- [x] 6. Docs (challenges, decisions, learning + Word copy), NOTES Break-it, SCORECARD, PRODUCT; regression; tag `ch11`
Not done (stated): 24-hour escalation, replay with a changed prompt, web approval endpoint.

## CH12 Multi-agent
Outcome (PO): the pricing analyst gets the audit faster with verified findings. Measure: planted found of 10,
wall-clock and token multiple vs single agent (same 60-order sample, same model).
- [x] 1. Orchestrator (code) + pricing, policy, summariser subagents with fresh contexts; blackboard files
- [x] 2. Concurrency limit, per-call token cap, retry once or partial result; code verifier on a sample
- [x] 3. Pricing auditor over A2A (agent card + JSON-RPC message/send)
- [x] 4. Tests: 5 in `tests/test_ch12_multi_agent.py` (scripted model)
- [x] 5. Live: 10/10 found, 2.33x faster, 0.35x tokens; Break-it one-line prompt change, token breakdown
- [x] 6. Docs, NOTES Break-it, SCORECARD, PRODUCT; regression; tag `ch12`
Not done (stated): 500-order run, model verifier, A2A auth/streaming, handoff and peer messaging.

## CH13 Evals and observability
Outcome (PO): one command prints a scorecard and CI blocks a change that makes Desk worse. Measure: pass rate,
pass-every-time, bad prompt caught.
- [x] 1. Spans (GenAI attribute names, nested, redacted) on every workflow model call
- [x] 2. 50 tasks incl. refuse/escalate; code + trajectory graders; 3 runs; isolated state; scorecard
- [x] 3. Live sample on the real model: 15/15; bad prompt 0% -> gate FAIL (exit 1); CI workflow
- [x] 4. Break-it (real model): injection refunded Rs 4,000 with guardrails off, held for a person with them on
- [x] 5. Tests: `tests/test_ch13_evals.py`; docs, NOTES Break-it, SCORECARD, PRODUCT; regression; tag `ch13`
Not done (stated): LLM judge + human agreement, error analysis of 20 traces, OTel backend, online evals.

## CH14 Security and guardrails
Outcome (PO): stranger-written text can't trigger a refund without a person; no secrets or PII leak.
- [x] 1. Threat model mapped to OWASP LLM risks
- [x] 2. Untrusted marking, injection classifier, PII redaction, suspected injection -> human approval
- [x] 3. 30 attacks on the real model: 17/30 -> 0/30; benign 100% -> 100% (28,728 tokens)
- [x] 4. Tests `tests/test_ch14_guardrails.py`; docs, NOTES Break-it, SCORECARD, PRODUCT; regression; tag `ch14`
Not done (stated): model classifier, privilege separation, per-tool credentials, generated attacks.

## CH15 Production capstone
Outcome (PO): Desk runs on the company cloud, hardened, with self-healing workers, rollback and release gates.
Measure: the brief's Done-when list with real model calls, targets set in advance.
- [x] 1. Azure VM in the company resource group, hardened (docs/CLOUD_SECURITY.md); worker under systemd
- [x] 2. Thin gateway with provider failover; tenant-isolated memory; CI gate and deploy scripts
- [x] 3. Real-model load (50) and chaos test measured; targets NOT met (HTTP 429), documented with the fix
- [x] 4. Evaluator guide; docs, NOTES, SCORECARD, PRODUCT; regression; tag `ch15`
Not done (stated): job API/SSE, Postgres/Redis, request queue, budgets and cost report, canary, dashboards.

## Cross-cutting
- [ ] Plain-language learning guide covering all 15 challenges (`docs/learning/`, template in steering `#learning-docs`)
- [ ] `docs/decisions/` entry per challenge: what we chose, what we rejected, why
- [ ] Product-owner section in PRODUCT.md per challenge: outcome, measure, honest status
