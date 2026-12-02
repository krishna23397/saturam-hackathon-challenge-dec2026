"""Offline CH06 documentation builder; run at repository root."""
import json
from pathlib import Path
r=Path('reports/ch06'); k=json.loads((r/'kpi_summary.json').read_text()); b=json.loads((r/'break_it.json').read_text()); v=k['variants']; marker='<!-- CH06-PRODUCT-INCREMENT -->'
score=f'''| Measure | Observed |\n|---|---|\n| Full regression | {k['full_tests']} passing tests |\n| CH06 regression | {k['ch06_tests']} passing tests |\n| Live model requests | {k['model_requests']} |\n| Known tokens | {k['known_tokens']:,} |\n| Complete usage records | {k['usage_complete']} |\n| Successful tool calls | {k['successful_tool_calls']}/{k['live_tool_calls']} |\n| Monetary cost | {k['cost_usd'] if k['cost_usd'] is not None else 'Unknown'} |\n'''
for name,a in v.items(): score+=f"| {name}: selection / schema | {a['selection_correct']}/{a['scenarios']} / {a['valid_arguments']}/{a['arguments']} |\n"
coverage='| Task | Achieved | Target |\n|---|---:|---:|\n'+''.join(f"| {n} | {a['achieved']} | {a['target']} |\n" for n,a in k['break_it_manual_coverage'].items())
replay='| Variant | Query | Matches | Returned |\n|---|---|---:|---:|\n'+''.join(f"| {a['variant']} | {a['query']} | {a['matched']} | {a['returned']} |\n" for a in k['catalog_replay'])
notes='''The catalog diagnostic before remediation returned 40 matches each for pump and valve, and zero for pumps and valves (operator-observed terminal output). Literal substring matching caused the defect. Explicit domain aliases fixed it; six regression tests cover plural equivalence, filters, case, SKU and unknown keywords. No extra model calls were needed. This is not evidence that misleading descriptions caused the variation.\n\nThe description ablation retains meaningful tool names, schemas and system instructions. One run of 12 scenarios per variant cannot establish general robustness or a causal latency effect. Schema validity is not semantic correctness.\n'''
limits='''Read-only synthetic data; no authenticated tenant isolation, no historical replenishment evidence, no stock reservation, no real email sending. One tool round, sequential execution within a batch, no global deadline. Final-answer grounding is prompt-based. Audit correlation is session-level; provider call IDs and gateway IDs differ. Policy retrieval may miss relevant evidence. Monetary cost is unknown without verified rates. Azure only; Bedrock requires authorization. No production readiness or measured ROI claim.\n'''
def write(p,s):
 p=Path(p); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(s,encoding='utf-8')
def append(p,s):
 p=Path(p); old=p.read_text(encoding='utf-8'); old=old.split(marker)[0].rstrip(); write(p,old+'\n\n'+marker+'\n'+s+'\n')
write('docs/challenges/CH06.md',f'''# CH06 — Controlled tool execution

## Product problem and acceptance
Customer operations staff need current order, stock, catalog, arithmetic and policy facts rather than model guesses. As a service representative, I want validated read-only actions so I can answer customers with operational evidence.

| Requirement | Implementation and evidence |
|---|---|
| Five functions | `desk/business_tools.py`, `desk/safe_calculator.py`, `desk/tool_registry.py` |
| Native SDK round trip | `desk/tool_calling.py`: selection, gateway, function output, final answer |
| Structured errors and logging | `desk/tool_gateway.py`, `reports/tool_metrics.jsonl` |
| Multiple tools | S11 benchmark and live order/stock demonstration; sequential execution |
| Order status, discount, unknown order | Live demonstrations and CH06 regression; unknown order controlled error |
| Stretch | Both description variants evaluated; no observed selection degradation |
| Break-it | Saved Apex response; partial business completion |

## Architecture
```mermaid
flowchart TD
 U[Customer question] --> L[Native SDK selection]
 L --> G[Allowlist and strict local validation]
 G --> T[Read-only tools and safe arithmetic]
 T --> A[Audit and bounded results]
 A --> F[Native SDK final answer]
```

## Measured scorecard
{score}

## Continuous improvement
{notes}
{replay}

## Mandatory Break-it
Saved request `{b['request_id']}`. Policy retrieved, but customer-wide order discovery and dependent stock checks unavailable. Coverage is manual assessment, targets from read-only SQL as of 2026-12-02.
{coverage}

## Risks and boundaries
{limits}

## Business value hypothesis
Reduce manual lookups and arithmetic errors while maintaining traceability. No time savings or ROI measured. Next investment: CH07 dependent rounds, customer order discovery, bounded budgets and draft-only outbox.

## Reproduction
`python -m scripts.generate_ch06_kpis` (offline, uses saved evidence). `python -m unittest discover -s tests -v` (regression). Live demo: `python -m scripts.ch06_tool_demo "What is the status of order MS-10422?" --pretty` (authorized model call).

[Evidence](../../reports/ch06/kpi_summary.json) · [Break-it](../../reports/ch06/break_it.json) · [Learning guide](../learning/CH06.md) · [Decisions](../decisions/CH06.md)
''')
write('docs/decisions/CH06.md','''# CH06 — Architecture decision records

| Decision | Alternatives | Rationale | Accepted trade-off |
|---|---|---|---|
| Native SDK | Agent framework | Learn protocol and comply with raw SDK requirement | More orchestration code |
| Local strict validation | Provider-only validation | Reject malformed or unsafe arguments before execution | Maintain contracts; provider strict mode disabled for optional schemas |
| Decimal AST calculator | LLM arithmetic or eval | Predictable arithmetic, restricted operators | Bounded numeric range and precision |
| Read-only SQL | Direct model SQL or write access | Parameterization and restricted operations | No operational modifications |
| Domain aliases | LLM rewriting or stemming | Fix observed plural defect without extra tokens | Limited vocabulary |
| One execution round | Unbounded agent loop | Clear scope and traceability | Dependent tasks incomplete until CH07 |
| Metadata-only audit | Full raw payload logs | Reduce unnecessary data exposure | Less forensic detail |

Revisit these decisions when workload, permissions or vocabulary expands. No production certification implied.
''')
write('docs/learning/CH06.md','''# CH06 — Learning guide: from knowledge to action

## 1. Function calling
A model receives tool names, descriptions and JSON schemas. It returns a proposed function call, not a database result. The application validates and executes it, then sends a function output with the matching provider call ID. A second model request produces the answer. Compare this with CH05: RAG retrieves text; a tool can retrieve structured operational facts or calculate a value.

## 2. Registry, contracts and gateway
Registry maps names to callable functions and schemas. Pydantic checks types, required fields, ranges and extra fields. The gateway adds an allowlist, JSON size and duplicate-key checks, bounded results and audit. Provider schema guidance is not authorization. Read-only SQLite and parameterized SQL reduce write and injection risks; neither establishes tenant isolation.

## 3. Deterministic versus probabilistic
The model chooses `calculate`; the AST evaluator permits arithmetic only and uses Decimal. For 340 units at 1875 with 12% discount, gross = 637500, discount = 76500, net = 561000. These are illustrative expected values, not application lookup constants. The model selects a tool; the tool computes the result.

## 4. Multiple calls versus agent loops
Independent order and stock calls can be requested together, but CH06 executes them sequentially. A dependent task needs new decisions after results arrive. CH07 adds a loop and stopping budgets. Do not confuse batch selection with concurrent execution.

## 5. Quality engineering
Selection accuracy measures correct tool names; schema validity measures contract compliance; business effectiveness measures whether results satisfy intent. The plural search defect demonstrates why all three matter. Replay saved arguments to isolate a deterministic fix from model variability.

## 6. FinOps and observability
A business request can involve two model requests. Tokens are not currency; rates are needed for cost. Separate evaluation from operational usage. Audit tool outcomes and correlate sessions. Expected ORDER_NOT_FOUND is a valid controlled error, not a successful data lookup.

## 7. Product Owner practice
Write acceptance criteria for correct order status, discount, unknown ID and bounded results. Separate demonstrated capability from hypotheses. Prioritize CH07 using the observed Apex gap rather than technology popularity. Explain why current stock does not prove replenishment or guarantee shipment.

## 8. Self-assessment
1. Who executes the function? The application, not the model.
2. Why validate locally? Model-generated arguments are untrusted.
3. Why use Decimal? Avoid common binary floating-point currency artifacts within defined precision.
4. Why did 100% selection hide a defect? Correct tool names and schemas do not guarantee useful results.
5. Does the ablation prove descriptions are unnecessary? No; names and schemas remained informative and sample size is small.
6. Why did Apex fail? Missing customer discovery and dependent rounds.
7. What remains before production? Authorization, tenant isolation, stronger grounding, operational budgets and security evaluation.

Exercise: trace one saved request through the ledger and gateway; explain each boundary without reading the code. Then change a catalog query to an unknown term and verify a bounded empty result locally.
''')
append('README.md','## CH06 — Controlled Tool Execution\n\nFive validated business functions, native SDK orchestration and evidence-driven improvement.\n\n'+score+'\n![Selection](reports/charts/ch06_selection.png)\n\n![FinOps](reports/charts/ch06_finops.png)\n\n[Design and acceptance](docs/challenges/CH06.md) · [Decisions](docs/decisions/CH06.md) · [Learning](docs/learning/CH06.md)\n\nCH07–CH10 are the next target; CH11–CH15 remain future roadmap. Release tag pending until Git verification.')
append('PRODUCT.md','## CH06 — Controlled operational intelligence\n\nPersona: customer service representative. Outcome hypothesis: fewer manual lookups and arithmetic errors; not measured. Acceptance: validated order, stock, catalog, arithmetic and policy tools; controlled errors; traceable results.\n\n'+coverage+'\nPrioritize customer discovery and dependent execution in CH07. '+limits)
append('SCORECARD.md','## CH06 — Measured scorecard\n\n'+score+'\n'+replay+'\n'+coverage+'\n[Source metrics](reports/ch06/kpi_summary.json). Break-it achievements are manual observations; expected error is not a successful lookup.\n\n'+'\n\n'.join(f'![{p.stem}](reports/charts/{p.name})' for p in sorted(Path('reports/charts').glob('ch06_*.png'))))
append('NOTES.md','## CH06 — Experiments, RCA and limitations\n\n'+notes+'\n'+coverage+'\n'+limits)
append('docs/DIFFERENTIATORS.md','## CH06 — Evidence-backed controlled execution\n\nTool Trust Gateway separates model proposals from execution. Catalog defect resolution demonstrates continuous quality improvement beyond schema validity. Break-it drives product prioritization. See [CH06](challenges/CH06.md) and [decisions](decisions/CH06.md).')
print('CH06 documentation generated; review before staging. No model calls.')
