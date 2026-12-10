# 08 Enterprise intelligence: tasks

Run `make check` after each task. Local only.

- [x] 8.0 Fix found while scoping: promotion_kpis reads only its interface columns from effective_terms
  (D8-10); test with the resolve_amendments lineage columns; pass tests unchanged on seed 1.
  - Done 10 Dec: seed 1 pass tests and routes identical before/after; promo tables 2,100 / 4,902 / 175 rows.
- [x] 8.1 `demo/views.py`: executive, analyst, KAM (with allocation), monitoring (gap kinds), data quality,
  sales (lift × compliance quadrants, month split), observability; recommendations separate. Req EI-R1–R5.
- [x] 8.2 `demo/replay.py`: clock-filtered monitoring state. Req EI-R7.
- [x] 8.3 `demo/field_form.py`: active agreements for a store-month, validation, lexicon preview, capture
  file outside DATA_DIR. Req EI-R6.
- [x] 8.4 `demo/snapshot.py` and `demo/server.py` (+ static files): eight views, replay controls, form.
  `make dashboard DATA_DIR=...`. Req EI-R2, EI-R8.
- [x] 8.5 Tests (`tests/test_enterprise_intelligence.py`, 13 tests; hooks: `tests/test_kiro_hooks.py`) per the design testing table. Req EI-R9.
- [x] 8.6 Run on seed 1 (measured 10 Dec, offline): ready in 71 s (pipeline 66 s, views 0.06 s); every view
  answers in under 10 ms. Executive: 600 deductions, claimed ₹8,65,61,730, disputable ₹1,31,04,725,
  automation 100/119; region, cluster and store allocations reconcile. Monitoring: 2,623 contracted
  store-months; 379 CPG monitoring gaps, 88 retailer execution gaps, 38 unresolved stockouts; 70 coverage
  alerts. Sales quadrants: 165 compliant/lift, 9 non-compliant/lift, 1 not computable.

## Limitations
- The browser UI was checked through its JSON API and unit tests, not by clicking through in a browser;
  accessibility is built in (tabs, labels, live regions, focus) but not validated with assistive
  technology.
- Offline runs send the 60 unclear cases to the analyst ("agent could not decide (model_error)"), so the
  automation rate shown offline (100/119) is lower than with the agent off entirely (105 in the
  comparison runs).
- Start-up re-runs the pipeline (about a minute on statement-scale data); there is no cache.
- Field captures are local only and never re-enter a run; the replay simulates time over existing events.
