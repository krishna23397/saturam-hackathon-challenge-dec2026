# Design: Desk CH08 to CH15

## Principle: extend, never rewrite
New code wraps or composes CH01 to CH07 modules. A new module may import an old one; an old module changes only
to add an optional hook (for example an environment override) and must keep all 173 existing tests passing.

## Reuse map (verified by reading the code)

| Existing module | Role today | Reused by |
|---|---|---|
| `llm.py` (`build_client`, `invoke`, `is_retryable`, `ask`) | Azure/Bedrock client, retries | R8 agent, R13 judge, R15 gateway (`production/gateway.py` already imports it) |
| `metrics.py` (`calculate_cost`, `record_metrics`) | usage and cost, unknown without rates | R8, R9 meter, R13 spans, R15 cost report |
| `agent_budget.py` (`AgentBudget`) | step, token, time, cost, repeat limits | R8 agent, R9, R12 per-subagent budget, R14 limits |
| `agent_loop.py` | the loop | R8 `mcp_agent.py` (same loop, tools from MCP), R12 workers |
| `tool_gateway.execute_tool` | validate, limit, audit, controlled errors | R8 server wrapper, R10 permission/hook layer wraps it, R14 argument checks |
| `tool_registry.py`, `agent_registry.py`, `*_contracts.py` | the 7 tools and strict schemas | R8 server (descriptions and scopes) |
| `business_tools.py`, `agent_tools.py`, `safe_calculator.py` | orders, stock, catalog, calculator, drafts | R8 to R12 tools |
| `advanced_rag.py`, `governed_retrieval.py`, `policy_authority.py`, `query_rewriter.py`, `knowledge.py`, `vector_store.py` | governed policy retrieval | `search_policies` tool; R15 tenant-scoped retrieval |
| `memory.py` (`estimate_tokens`, `select_context`, pin-first), `sessions.py` (atomic JSON) | window and persistence | R9 budget meter and compaction; R10 JSONL sessions reuse the atomic-write pattern |
| `extraction.py`, `schemas.py` | validated structured output with repair | R11 classify step |
| `faithfulness.py` (judge), `evaluation.py` (field metrics) | quality graders | R13 LLM-judge and code graders |
| `evals/ground_truth/pricing_mismatches.json` | the 10 planted errors | R12 scoring |
| `production/*` (api, worker, gateway, store, compose) | untracked, unrun CH15 draft | R15 starting point |
| Bursar (separate project) | idempotent payment, human approval, hostile-text scan | pattern only for R11 and R14; not imported |

## Build order and why
R8 is the base: MCP makes tools reusable, so R9 (tool search), R10 (permission gate in front of tools), R12 (subagent
tool subsets) and R14 (privilege separation) all attach to it. R11 comes after R10 because approvals are a permission.
R13 before R14 so attacks can be scored. R15 last, assembling the rest into a service.

## CH08 architecture (built)
```mermaid
flowchart LR
    A[mcp_agent.py<br/>CH07 loop] --> H[McpHub<br/>mcp_client.py]
    H -- stdio --> S[meridian-ops<br/>mcp_ops_server.py]
    H -- stdio --> T[third-party server]
    S --> G[tool_gateway.execute_tool<br/>CH06]
    G --> B[business_tools / agent_tools / RAG<br/>CH05-CH07]
    X[Other MCP client, e.g. Kiro] -- Streamable HTTP + bearer --> M[ScopeMiddleware<br/>mcp_auth.py] --> S
```

## Cross-cutting decisions
- Tests use `unittest` and fake models; live model calls are limited, counted and recorded.
- Environment overrides (`DESK_AUDIT_FILE`, `DESK_OUTBOX`) keep tests from writing to tracked evidence.
- Every challenge adds: tests, `docs/challenges/CHnn.md`, `docs/decisions/CHnn.md`, `docs/learning/CHnn.md`, NOTES and SCORECARD entries.
