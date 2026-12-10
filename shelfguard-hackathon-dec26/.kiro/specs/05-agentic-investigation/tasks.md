# 05 Agentic investigation: tasks

- [ ] 5.1 `build_graph` block: nodes and relations from clean tables; manifest; tests (cluster → stores,
  store → agreements, deduction → agreements equal the clean tables). Req AG-R3.
- [ ] 5.2 `investigate_evidence`: triage, tools (agreement, deduction, visits, sales, graph,
  compute_compliance, verify_verdict), hooks, verdict schema, verification, escalation. Req AG-R1, R2,
  R4–R8.
- [ ] 5.3 FakeModel tests: confirm with quotes; escalate; invalid JSON repaired; repairs exhausted; max
  steps; timeout; cost cap; repeated call; denied tool; graph tool used; injected note ignored; Tamil note
  reading changes the result → escalated; offline model → all unclear cases escalated, run completes;
  money never changes. Req AG-R4–R9.
- [ ] 5.4 Tracing table and run summary (calls, tokens, latency, cost or "unknown", tool failures, repairs,
  stop reasons). Req AG-R9.1.
- [ ] 5.5 Model adapters (Azure OpenAI, Bedrock) in `contract/model.py`, tested offline with recorded
  replies. **Needs the user's go-ahead before any live call** (spends the shared allowance). Req AG-R9.2.
- [ ] 5.6 Measured comparison of both models on the triaged cases of seeds 1–3 (accuracy of escalate vs
  confirm against the answer key and hand labels, cost, latency, spread over 2–3 runs). Until run:
  "not measured". Req AG-R9.2.
