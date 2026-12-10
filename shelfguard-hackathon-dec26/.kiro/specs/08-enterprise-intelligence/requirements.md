# 08 Enterprise intelligence: requirements

**Status:** draft (10 Dec), implemented in the same session.
**Parent:** product brief "lightweight enterprise demonstration interface" (user, 10 Dec); structure.md
`demo/` (optional UI, not judge-facing); security.md (untrusted text, local only); business-rules.md (the
binding finding rules and routing).
**Depends on:** the full chain in `usecase/pipeline.py` (specs 02 to 06), `research/*.json` (spec 07).

## Who benefits and what is measured
| Persona | Question answered | Measured from |
|---|---|---|
| CFO / finance leadership | How much was deducted, how much is disputable, how much is automated | `kpi.dispute_ledger`, `kpi.outcome_summary` |
| Deductions analyst | Which cases were auto-filed, which need me, why, with what evidence | `clean.findings_reviewed`, `clean.evidence_packs`, `kpi.filing_audit` |
| Key account manager | Which retailers, promotions, stores, regions and clusters perform | ledger + `clean.stores` + `kpi.promo_compliance` |
| Trade marketing / field ops | Where promotions are not executed or not monitored | `kpi.promo_coverage`, `kpi.promo_store_compliance` |
| Data steward | What is broken in the source data and where it came from | `kpi.data_quality_issues`, `clean.quarantine`, `_source`/`_record` lineage |
| Field executive | Record a store visit for the right agreement | `clean.effective_terms`, `notes_lexicon.yaml` |
| Sales / revenue management | Did compliant promotions sell more | `kpi.weekly_sales_panel`, `kpi.promo_sales_summary` |
| AI / platform owner | What the AI parts cost, how long they took, why they stopped | `kpi.agent_trace`, run record, `research/comparison_*.json`, `research/experiments*.json` |

No ROI or time-saved figure is shown: there is no manual-handling baseline (product rule 3). Cost is shown
only when model prices are verified, otherwise "unknown" (GR05).

## EI-R1 Data source and independence [M]
1. Every number on every view is computed by code from the outputs of one pipeline run on a DATA_DIR
   (the run's `clean` and `kpi` tables and `results.json` records) or from measured `research/*.json` files.
   No metric value is typed into the UI, its code or its templates.
2. The UI never reads `DATA_DIR/_key/`. It reads only what the runner produces (the data store refuses
   `_key/`).
3. The mandatory evaluation (`make check`, `make data`, `make eval`, `make demo`) never imports, calls or
   requires the UI, the snapshot, the replay or field-form data. Removing `demo/` leaves them working.
4. Optional inputs (research JSON files, field-form captures) may be absent; their panels then say
   "not measured" or "no captures yet" and the rest of the UI works.
5. Runs are dry and offline by default (no model calls, nothing in the outbox).

## EI-R2 Views [M]
1. **Executive overview**: claimed exposure, disputable revenue, auto-file eligible amount, filed and
   recovered (0 unless outcome events exist), counts and amounts by route, automation rate (auto-filed ÷
   invalid or partial), analyst workload (queue size by reason).
2. **Deductions analyst**: tabs for auto-filed cases, exceptions (analyst queue with route reason),
   valid deductions; per case the evidence pack (rule trace, facts, citations with verbatim quotes) and the
   outcome ledger row.
3. **Key account manager**: retailer, promotion (agreement), store, region and cluster tables with claimed,
   disputable, case counts and compliance where defined.
4. **Promotion monitoring**: visit coverage alerts, missing observations, execution gaps and stockout
   indicators per agreement-month and store, with the gap category of EI-R4.
5. **Data quality**: issues by severity and check, quarantined technical defects, agreements with missing
   or invalid terms, contradictory notes (notes override a true checkbox) and source lineage (source file,
   record number, row hash).
6. **Field executive form**: see EI-R6.
7. **Sales intelligence**: weekly sales with the month split of straddling weeks (daily-to-weekly
   allocation), promotion lift versus compliance, and the four-quadrant promotion performance.
8. **AI observability**: model calls, tokens, cost (or "unknown"), latency, tool calls and failures, agent
   stop reasons, per-stage timings, and the research comparisons (matching strategies per seed,
   experiments, live hooks run).

## EI-R3 Money is counted once [M]
1. A deduction amount is counted once in any total. Totals by retailer use the deduction's single
   retailer.
2. A deduction can cite several stores, which can sit in different regions and clusters. Store, region
   and cluster amounts use an **equal allocation across the cited stores** (Decimal, remainder to the last
   store in id order), so the parts add up exactly to the deduction amount. Each such table states the
   allocation rule and shows a reconciliation line (sum of parts = total, yes/no).
3. A store-level or region-level count of cases ("deductions touching this region") is shown separately
   from allocated amounts and is never summed into a total.

## EI-R4 Three kinds of gap, kept apart [M]
For each agreement, month inside its effective dates, and contracted store:
1. **CPG field monitoring gap**: the store had no visit in the month (missing observation). It is the CPG
   field team's gap, not the retailer's.
2. **Unresolved stockout responsibility**: the store was visited, does not comply, and more than half of
   its visits recorded `out_of_stock`. Whether retailer replenishment or CPG supply caused it is not in the
   data, so it is shown as unresolved, not attributed.
3. **Retailer execution gap**: the store was visited, does not comply, and the stockout condition above
   does not hold (the mechanic was not shown in more than half of the visits).
4. Stores whose compliance cannot be computed (missing term or empty values) are shown as "not
   computable", never as a gap of any kind.

## EI-R5 Recommendations are not findings [M]
1. Binding results (finding, reason, disputable amount, route, evidence) are shown exactly as the pipeline
   produced them. The UI never changes, re-ranks into, or recomputes them.
2. Analytical recommendations (for example "raise visit frequency in stores with monitoring gaps") are
   produced in a separate section labelled "Analytical recommendation (not a finding, not binding)",
   carry `binding: false`, and are never written to results, ledger or outbox.
3. Sales lift and quadrants are labelled supporting analysis only (business rule: sales lift never decides
   a finding).

## EI-R6 Field executive form [M]
1. The executive picks a store and a visit date; the form shows the agreements active for that store and
   month (effective terms after amendments) and the mechanic each needs (display, shelf placement with the
   agreed share, price cut).
2. Inputs: display present, promo price seen, out of stock (checkboxes), shelf share (number 0 to 100,
   optional) and notes (free text, any language, UTF-8, kept verbatim).
3. Server-side validation: known store id, ISO date, shelf share range, notes length cap (1,000 chars).
   Invalid input is refused with a message and nothing is written.
4. A preview shows how the runtime notes lexicon reads the note (signals, matched terms, language,
   needs-review). The preview is advice for the executive, not a finding.
5. Accepted captures are appended to a local file outside DATA_DIR (`runs/field_capture/visits.csv`, git
   ignored). The seed data is never modified, and captures never feed the evaluation.

## EI-R7 Accelerated business-event replay [M]
1. The visits and deductions of the run are replayed in date order on a simulated clock. Speed is chosen
   in the UI (days per tick); the user can play, pause, step and reset.
2. At each clock date the monitoring panel shows, for agreement-months in effect up to that date: visits
   received so far, stores still without a visit (open monitoring gaps), stores failing so far by gap kind,
   and deductions received so far with their final route.
3. The replay state is computed server-side from the same run outputs; it is deterministic for a given
   clock date.

## EI-R8 Security and accessibility [M]
1. Local only: the server binds to 127.0.0.1, strict Content-Security-Policy (no inline script, no
   third-party assets), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`.
2. All data text (notes, references, agreement text) is untrusted: it is rendered as text (`textContent`),
   never as HTML.
3. No secrets are read or shown; no model call is made from the UI.
4. Semantic HTML: tab list with keyboard support, table headers, labels for every form field, live region
   for status, visible focus, sufficient contrast. (Full WCAG validation needs manual assistive-technology
   testing: not done.)

## EI-R9 Tests [M]
1. View models are tested on the deterministic fixtures: totals equal the ledger; allocation reconciles;
   gap classification per kind; recommendations separate and findings unchanged; metrics change when the
   data changes (no hard-coded values); field-form validation; replay monotonic in the clock.
2. An independence test proves `usecase/` and `research/` never import `demo`.
3. A server smoke test: every API route answers JSON with the security headers.
