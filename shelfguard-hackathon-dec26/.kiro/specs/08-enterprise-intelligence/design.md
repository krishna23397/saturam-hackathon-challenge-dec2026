# 08 Enterprise intelligence: design

## Shape
```
DATA_DIR ──► usecase.pipeline.run_pipeline (dry, offline) ──► PipelineRun (store tables + records)
                                                             │
demo/snapshot.py  build_snapshot(run, research_dir) ─────────┘──► runs/dashboard/<dir>/snapshot.json
demo/views.py     pure functions: tables -> view models (one per view, EI-R2..R5)
demo/replay.py    pure: events + clock date -> monitoring state (EI-R7)
demo/field_form.py validate + preview + append capture (EI-R6)
demo/server.py    stdlib ThreadingHTTPServer on 127.0.0.1, JSON API + static files (EI-R8)
demo/static/      index.html, app.js, app.css (no framework, no CDN)
```

| ID | Decision | Why |
|---|---|---|
| D8-1 | Standard-library HTTP server and plain JS, the same stack as the parent repo's `desk_ui.py` | "Existing UI stack where feasible": no new dependency, no build step, strict CSP is easy |
| D8-2 | The server runs the pipeline once at start (or loads a snapshot written by `make snapshot`) and serves view models computed from it | The data store is in memory; one run gives one consistent picture; views stay pure and testable |
| D8-3 | Views read binding fields from `clean.findings_reviewed` / ledger as produced; recommendations live in a separate `recommendations` list with `binding: false` | EI-R5: analysis never changes findings |
| D8-4 | Equal allocation across cited stores for store/region/cluster amounts, with a reconciliation line | EI-R3: no double counting; a simple, explainable rule (no sales-weighted guess) |
| D8-5 | Gap taxonomy from `kpi.promo_coverage` and `kpi.promo_store_compliance` (in-dates rows only) | EI-R4: uses the same compliance inputs as the finding rules, without deciding anything |
| D8-6 | Replay recomputes state from the run's visits and deductions filtered by `date <= clock` | Deterministic, no background thread, no data mutation |
| D8-7 | Field captures go to `runs/field_capture/visits.csv` (git ignored), never to DATA_DIR | EI-R6.5: seed data is immutable and captures never reach the evaluation |
| D8-8 | Notes preview calls the `interpret_field_notes` block on a one-row in-memory context | Reuses the real runtime lexicon instead of a copy; the UI is not a block, so importing a block is allowed |
| D8-9 | `demo` is excluded from every evaluation path; an import test enforces it | EI-R1.3 |
| D8-10 | promotion_kpis reads only its declared interface columns from `effective_terms` | Bug found while building the UI: the extra lineage columns from resolve_amendments made every row fail `extra="forbid"`, so all `kpi.promo_*` tables were empty in full runs (spec 03 task 3.3 was not really met). Findings never used these tables (supporting only), so pass tests are unchanged |

## Definitions used by the views
- automation rate = auto-filed ÷ (invalid + partial findings); both from `findings_reviewed`.
- analyst workload = analyst-routed deductions grouped by route reason.
- disputable revenue = sum of `disputable_amount` over invalid/partial findings (ledger).
- compliance (KAM, sales) = `rate_num ÷ rate_den` from `kpi.promo_compliance`, compared with the
  agreement's `threshold_pct` for **analysis only** (quadrants), never to set a finding.
- lift = `kpi.promo_sales_summary.lift` (promo weekly average ÷ baseline weekly average units).
- quadrant = (compliance ≥ threshold ? "compliant" : "non-compliant") × (lift > 1 ? "lift" : "no lift");
  agreements without a compliance rate or lift are "not computable".
- daily-to-weekly = `weekly_sales_panel.month_days` gives the days of a Monday week in each month; weekly
  revenue is split to months by days (shown for the selected store).

## Testing
| Test | Checks |
|---|---|
| totals equal ledger | executive claimed/disputable equal the ledger sums |
| allocation reconciles | region and cluster parts sum exactly to the total; a two-region deduction is split, not doubled |
| gap kinds | monitoring, stockout, execution and not-computable from hand-made rows |
| recommendations | `binding is False`; findings in the view equal `findings_reviewed` |
| data-driven | two fixtures give different executive numbers |
| field form | bad store, bad date, share 101, overlong note refused; Tamil note kept verbatim; file outside DATA_DIR |
| replay | counts never decrease as the clock moves forward; state at the last date equals the full run |
| independence | no `demo` import in `usecase/`, `research/`, `blocks/`, `contract/` |
| server | every `/api/*` route returns JSON and the CSP header; unknown path 404 |
