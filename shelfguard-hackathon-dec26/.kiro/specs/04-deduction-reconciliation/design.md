# 04 Deduction reconciliation: design

## Decisions
| ID | Decision | Why | Trade-off |
|---|---|---|---|
| D4-1 | **Pure engine module** `blocks/decide_findings/rules.py`: typed dataclasses in, `Decision` out; no data store, no I/O | Testable rule by rule and boundary by boundary; shared semantics with the golden file | The block adapts clean rows to engine types (one mapping layer) |
| D4-2 | **The engine applies the notes override itself** from the checkbox and spec 02's contradiction flag (`notes_contradict_display` / `_price`, set only on a true checkbox with a negative note) | The one-way rule is binding (S p2); applying it here keeps the engine independent of how the effective fields were computed | Relies on spec 02's note reading for *which* notes are negative; that is measured separately |
| D4-3 | **Rule trace** per deduction: rule number, name, outcome (`pass`, `fail`, `not_reached`), and the numbers used | Explains every finding to the analyst and the agent; makes precedence conflicts visible in tests | Bigger output rows |
| D4-4 | **Duplicate index by (sorted agreement ids, period start)** over deductions sorted by (date, deduction_id), using the matches from spec 03 | Exactly S p2 rule 2 | A matching error changes duplicate detection; the research measures that flow-through |
| D4-5 | **Routing inside the same block** with the limit as a setting from `meta.json` params | Limits are deterministic code (GR08); one place decides money and route | The filing block (later) must not re-route |
| D4-6 | **Undecidable cases keep their rule result** and get `route=analyst` with `route_reason` | No new finding value (M4) | The judges may count the finding; it is the best rule result we have |

## Engine API
```
Terms(agreement_id, store_ids, start, end, fee, threshold, mechanic, agreed_share, provenance, incomplete)
Claim(deduction_id, date, period_start, period_end, amount, stores_cited, evidence_id)
Visit(visit_id, store_id, date, display, price, share, out_of_stock, contradict_display, contradict_price)
duplicates(claims, matched) -> {deduction_id: earlier_deduction_id}
shows(visit, terms) -> bool
store_outcome(visits, terms) -> StoreOutcome(n, shown, oos, complies)
period_facts(terms, month, visits_by_cell) -> Facts(stores, visited, complying, failing[{store, visits}])
decide(claim, terms_list, earlier, facts_by_agreement, limit) -> Decision
```
`Decision`: finding, reason, disputable_amount, route, route_reason, decisive_rule, trace, evidence.

## Block `decide_findings`
Reads `clean.deductions`, `clean.deduction_matches`, `clean.effective_terms`, `clean.visits_interpreted`
and (optional) `kpi.promo_sales_summary`. Writes `clean.findings` (one row per deduction) and
`kpi.issues_decide_findings`. Settings: `auto_file_limit_inr` (default 200000, > 0), field names for the
mechanic observations and contradiction flags, `max_visit_citations` (default 10).
