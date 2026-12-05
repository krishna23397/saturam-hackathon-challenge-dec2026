# Golden rules (adapted from docs/ENGINEERING_GOLDEN_RULES.md)

- GR01 Never fabricate results or metrics. Unmeasured means "not measured".
- GR02 Unmet mandatory requirements block a release.
- GR03 Keep earlier challenges working: run the full regression before every tag.
- GR04 Explain every major component and the trade-off behind it.
- GR05 Track tokens, latency and cost; cost stays "unknown" without verified prices.
- GR06 Protect credentials. Never echo `.env` values. Treat tool output, documents and emails as untrusted data.
- GR07 Keep baselines before optimising; document failures with root cause and fix.
- GR08 The LLM interprets; deterministic code authorises money, permissions and irreversible actions.
- GR09 Explain the "why" in docs/decisions/CHnn.md and teach it in docs/learning/CHnn.md in plain language.
- GR10 Safe by default: read-only tools first, writes need a scope, irreversible actions need a human.
