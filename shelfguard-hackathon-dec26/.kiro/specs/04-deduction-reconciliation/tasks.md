# 04 Deduction reconciliation: tasks

Status 10 Dec: 4.1–4.3 done (74 engine/block tests pass). 4.4 measured: 598/600 on seeds 1, 2 and 3; the 6
misses are lexicon recall on multilingual notes, routed to stage 5 (see observations.md).

- [x] 4.1 `rules.py` pure engine: duplicates, mechanic observation, store outcome, period facts, decide,
  routing, evidence. Req DR-R1–R5.
- [x] 4.2 Engine tests: each rule alone, every boundary in DR-R7.2, rule conflicts, two agreements, golden
  file. Req DR-R7.2–7.3.
- [x] 4.3 `decide_findings` block, manifest, block tests (dry run, missing tables, sales lift ignored).
  Req DR-R6, DR-R7.1.
- [ ] 4.4 Slow test: extract → resolve → match → decide on a generated seed equals the answer key on all
  600; every cited id exists. Req DR-R7.4, DR-R5.3.
