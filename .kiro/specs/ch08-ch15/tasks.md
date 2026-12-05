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
- [ ] 1. Budget meter on top of `memory.estimate_tokens`; per-step breakdown in the trace
- [ ] 2. Tool-result hygiene: write big payloads to a file, return summary + handle
- [ ] 3. Compaction that keeps goal, decisions, open items, IDs
- [ ] 4. Tool search: load definitions on demand
- [ ] 5. Scratchpad `notes.md` and per-customer long-term memory
- [ ] 6. 60-step task, flat tokens at step 50, yesterday's fact used today, before/after cost table; docs; tag `ch09`

## CH10 Harness
- [ ] 1. Permission policy (allow/ask/deny, modes) wrapping `execute_tool`
- [ ] 2. Hooks: audit log, verify-before-finish
- [ ] 3. Sandboxed code tool (no network, one mount)
- [ ] 4. Skills as folders: `delay-apology`, `monthly-order-report`
- [ ] 5. JSONL sessions and `--resume`; `kill -9` test
- [ ] 6. "Clean up the test orders" stopped at the gate; docs; tag `ch10`

## CH11 Durable workflow with a human
- [ ] 1. Refund graph on a durable engine (own state table first, reusing Bursar's idempotent-pay pattern)
- [ ] 2. Chaining, routing, parallel fraud and policy check, evaluator-optimiser (max 2 rounds)
- [ ] 3. Pause, approve, reject, edit amount via CLI/endpoint
- [ ] 4. Kill-and-resume exactly once; ten runs same order; timeline print; docs; tag `ch11`

## CH12 Multi-agent
- [ ] 1. Orchestrator + pricing, policy, summary subagents (isolated context, budgets)
- [ ] 2. Verifier sample; A2A for the pricing auditor
- [ ] 3. Score against the 10 planted mismatches; wall-clock and token multiple; docs; tag `ch12`

## CH13 Evals and observability
- [ ] 1. OpenTelemetry spans for model, tool, subagent calls
- [ ] 2. 50+ task dataset, three grader types, 3 to 5 runs each
- [ ] 3. `desk eval` + CI gate; bad prompt caught; judge-vs-human agreement; docs; tag `ch13`

## CH14 Security and guardrails
- [ ] 1. Threat model (OWASP map); 30+ attack suite with attack success rate
- [ ] 2. Layered defences; before/after table; benign pass-rate cost; no PII in traces; docs; tag `ch14`

## CH15 Production capstone
- [ ] 1. Reconcile the untracked `production/` draft with R8 to R14; run it for real (Postgres, Docker availability to confirm)
- [ ] 2. Load (50), chaos (provider, worker), tenant isolation, cost report, eval-gated deploy, runbook, diagram
- [ ] 3. Mark each "Done when" as verified or not, honestly; docs; tag `ch15`

## Cross-cutting
- [ ] Plain-language learning guide covering all 15 challenges (`docs/learning/`, template in steering `#learning-docs`)
- [ ] `docs/decisions/` entry per challenge: what we chose, what we rejected, why
- [ ] Product-owner section in PRODUCT.md per challenge: outcome, measure, honest status
