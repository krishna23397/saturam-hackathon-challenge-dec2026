# 03 Agreement intelligence: tasks

Run `make check` after each task. Local only, no git actions.

- [ ] 3.1 `blocks/extract_terms`: rules path, field-level evidence, issues; manifest; tests (our templates,
  unseen templates, judge ids, malformed terms).
  - Req AI-R1.1–1.6, 1.8
  - Accept: all documents of seed 1 extracted with no missing term; unseen templates pass.
- [ ] 3.2 `structured.py` (validate, quote check, bounded repair, cap, record) and the model path of
  `extract_terms` with `FakeModel` tests.
  - Req AI-R1.7, 1.9, AI-R6.2
  - Accept: invalid then valid JSON is repaired once; exhausted repairs and timeouts fall back to rules.
- [ ] 3.3 `blocks/resolve_amendments`: effective terms, provenance, cluster expansion, issues.
  - Req AI-R2
  - Accept: equals the oracle's effective terms on seed 1; amendments 1 to 10 in numeric order; spec 02
    `promotion_kpis` reads the output unchanged.
- [ ] 3.4 `blocks/match_deductions`: resolver and the exact reader; golden matching cases.
  - Req AI-R3, AI-R4.2, AI-R6.4
  - Accept: equals the answer key's `agreement_ids` on all 600 deductions of seed 1.
- [ ] 3.5 Fuzzy reader.
  - Req AI-R4.3, 4.5
  - Accept: fixes malformed typos; never turns a well-formed unknown code into a match; ties flagged.
- [ ] 3.6 Model reader with `FakeModel` tests.
  - Req AI-R4.4–4.6
  - Accept: closed-list validation, quote check, repair, cap and timeout fallbacks counted.
- [ ] 3.7 `research/matching.py` measurement helper and a per-strategy table on seeds 1 to 3 (exact and
  fuzzy measured; model measured only when a provider is configured, otherwise "not measured").
  - Req AI-R4.7, AI-R6.5
- [ ] 3.8 Mentor questions M11–M15 recorded; decisions log; ticks.
  - Req AI-R7
