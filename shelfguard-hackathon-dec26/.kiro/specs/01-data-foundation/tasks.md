# 01 Data foundation: tasks

**Status:** approved 9 Dec. Implementation started.

Run `make check` after each task. Work locally only, with no git actions.

- [x] 1.1 `data/SCHEMA.md` draft (binding layout, grammars, conventions, open items).
  - Req DF-R17, DF-R19.4
  - Accept: covers every S p3 column and every [O] item, including the reference grammar and code
    patterns (D1-3, D1-11).
- [x] 1.2 `data/oracle.py` (pure core, D1-10) and `tests/golden_rules.json`, covering every rule, boundary
  and precedence clash.
  - Req DF-R12, DF-R18.2
  - Accept: every golden case passes, and convention errors (O7) are raised, not guessed.
  - Done 9 Dec: 42 rule cases and 3 convention-error cases; `make check` green, 279 passed.
- [x] 1.3 `data/docparse.py`, templates and phrase pools.
  - Req DF-R4.6–4.7
  - Accept: 500 random term sets render and parse back to equal terms, and different seeds give different
    text.
  - Done 10 Dec: `data/render.py`, `data/docparse.py` (D1-14), 3 agreement and 3 amendment layouts,
    `phrases.yaml`; 500 agreements and 500 amendments round-trip; `make check` green, 322 passed.
- [ ] 1.4 Config, the RNG, and `world/mdm.py`.
  - Req DF-R3, DF-R15
  - Accept: sizes and cluster rules hold, and the real-name blocklist passes.
- [ ] 1.5 `world/tpm.py`: agreements, occupancy grid, amendments.
  - Req DF-R4, DF-R19.5
  - Accept: no store-month overlap after amendments, and amendment type minimums are met.
- [ ] 1.6 `world/plan.py`: slot plan, groups, tags, boundary catalogue.
  - Req DF-R10, DF-R11
  - Accept: the plan's counts are exact, and every boundary recipe is placed.
- [ ] 1.7 `world/field.py`: visits and note pools (English, Tamil, mixed, broken English).
  - Req DF-R6, DF-R20
  - Accept: ≥ 3,000 visits, targets hit per agreement-month, `out_of_stock` never empty, ambiguous notes
    never on True checkboxes, and ≥ 20% of decisive negatives absent from the runtime lexicon.
- [ ] 1.8 `world/pos.py`
  - Req DF-R7
  - Accept: Monday weeks, and the realism check that promo medians exceed baseline medians for compliant
    promotions.
- [ ] 1.9 `world/erp.py`: dates, amounts, references.
  - Req DF-R5, DF-R9
  - Accept: ≥ 180 with no promo code, no answer leakage, and chronology holds.
- [ ] 1.10 `export.py` and `generate.py`, the oracle file-loading layer, the oracle cross-check, and
  `make data`.
  - Req DF-R1, DF-R2, DF-R12
  - Accept: `make data SEED=1` succeeds, and the oracle equals the plan.
- [ ] 1.11 `validate.py`: binding and full modes, plus corruption tests.
  - Req DF-R13, DF-R14
  - Accept: seeds 1 to 3 pass in full mode; binding mode passes with raw and `_key` removed; every
    corruption is caught.
- [ ] 1.12 Reproducibility and performance.
  - Req DF-R1.4, DF-R13.9
  - Accept: the same seed gives identical checksums; seeds 1 to 3 differ; the run takes under 10 minutes
    (target 2).
- [ ] 1.13 `fixtures.py` and `make fixtures` (robustness fixtures with expected outcomes, including
  amendments 1 to 10).
  - Req DF-R16, DF-R19.3
  - Accept: fixtures are created, and none appear in `make data` output.
- [ ] 1.14 Optional `disputes.py` and the blind-labelling sample hook.
  - Req DF-R8, DF-R15.4
  - Accept: events are only in the raw folder, and the sample is stratified, holding ids only.
- [ ] 1.15 The spec 02 chain on seeds 1 to 3 (= spec 02 task 2.13), plus the note-lexicon agreement
  measurement.
  - Req DF-R19.1, DF-R20.2
  - Accept: zero error-severity issues, and a recall and precision table recorded for the scorecard.
