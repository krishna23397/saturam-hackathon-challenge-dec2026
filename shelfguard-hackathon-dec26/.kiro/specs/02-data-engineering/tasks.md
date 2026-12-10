# 02 Data engineering: tasks

Run `make check` after every task. Work locally only, with no git actions. Each task names its
requirements and has a concrete acceptance check.

Status (9 Dec, measured): 2.0 to 2.12 and 2.14 done.
- `make check`: green, 6 blocks, 229 tests (1 slow test deselected).
- `make check-slow`: the chain at statement scale ran in **30.3 s** (target under 60 s).
- Only 2.13 remains, and it needs the spec 01 generator.

- [x] 2.0 Test fixtures (**amended by D2-8**)
  - Two small fixtures, built at test time by deterministic builders in the root `conftest.py`:
    - `s3_small`: Statement 3 style, 3 retailers, 12 stores, 4 agreements and 1 amendment, 12 deduction
      rows (11 ids), about 70 visits, 529 sales rows, with planted defects.
    - `judge_style`: a different id style, extra columns, a BOM, CRLF line endings and another column
      order.
  - Nothing generated is committed.
  - Req DE-R9, DE-R11.2
  - Accept: the builders are deterministic (no random values, no clock), and `make check` is green.

- [x] 2.1 Contract extension (D2-1): a raw layer (write-once), `table_columns`, `tables(layer)`, and
  `utf-8-sig` decoding.
  - Req DE-R1.4, DE-R9.2
  - Accept: new contract tests pass, the existing 52 tests stay green, and the decision is logged in
    `docs/shelfguard/decisions.md`.

- [x] 2.2 Enable mypy strict on `blocks/` (pyproject), and add the shared `make_ctx` fixture in the root
  `conftest.py` that builds a `Context` from a DATA_DIR (**amended by D2-8**: replaces `tests/helpers.py`).
  - Req DE-R10.6
  - Accept: `make check` is green.

- [x] 2.3 `blocks/capture_raw`: block, manifest and tests.
  - Req DE-R1
  - Accept: the verbatim Tamil note survives; a ragged row is kept with an issue; a missing `visits.csv`
    gives an error issue and `complete=False`; the inventory lists the extra column.

- [x] 2.4 `usecase/config/statement3_schema.yaml`, plus a test that it covers every S p3 binding column
  and order.
  - Req DE-R2.1, D2-2
  - Accept: the coverage test passes.

- [x] 2.5 `blocks/standardize_tables` (schema-driven): types, checks, references, quarantine, issues.
  - Req DE-R2, DE-R3, DE-R4
  - Accept: every case in the design testing table passes, including accounting (clean + quarantine =
    raw) and both business duplicates kept.

- [x] 2.6 `usecase/config/notes_lexicon.yaml` (English, Tamil, mixed, broken English) with examples and
  self-validation.
  - Req DE-R5.2
  - Accept: every example matches its own signal, and none of the positive-example list triggers a
    negative signal.

- [x] 2.7 `blocks/interpret_field_notes`
  - Req DE-R5.1–5.5
  - Accept: the override is one-way only; shelf share and stock are untouched; ambiguous notes are flagged;
    raw checkboxes are preserved.
  - Note: the longest lexicon match over a span wins, so quotes are clean ("no end-cap set up", not also
    "no end-cap").

- [x] 2.8 `blocks/store_observations`: store-month observations and the weekly sales panel.
  - Req DE-R6
  - Accept: counts match a hand-computed fixture, and the straddling-week `month_days` are correct.

- [x] 2.9 `blocks/promotion_kpis` using fixture `effective_terms`.
  - Req DE-R7
  - Accept: every boundary in the design testing table passes, no threshold comparison exists anywhere in
    the block, and an overlap is reported.
  - Note: the baseline counts only weeks wholly before the start date, so an 8-week window can hold 7
    full weeks when the start falls mid-week. Missing agreed share or an unknown mechanic leaves
    compliance as None, with an error issue.

- [x] 2.10 `blocks/data_quality_report`
  - Req DE-R8
  - Accept: merged and de-duplicated issues, affected deductions derived structurally, counts by
    severity.

- [x] 2.11 Integration test of the chain on both fixtures, with no `_key`, using the root `conftest.py`
  fixtures (`run_data_layers`). File: `tests/test_data_layers_integration.py`.
  - Req DE-R9, DE-R10.3, DE-R11.2
  - Accept: all layers are built; the store access log shows no `_key` or raw-folder access; the run
    records show store writes only; runtime is under 5 seconds on the fixtures.

- [x] 2.12 Performance check on a synthetic scale fixture (600 deductions, 5,000 visits, 400,000 sales
  rows, generated in the test).
  - Req DE-R10.5
  - Accept: under 60 seconds. If slow, the test is marked `slow` and run in `make check-slow`.
  - Measured 9 Dec: 30.3 s for the whole chain. The test is marked `slow` (it builds a 400,000-row
    fixture), so `make check` stays quick; run it with `make check-slow`.

- [x] 2.14 `tests/test_data_rules_conformance.py`: one test per spec-02 conformance id, plus the guard
  test against invented rules. Covers 34 ids (A1–A10, B1–B7, C3, C4, D1, D4, E1–E9, F1–F6). A meta-test
  fails if an OK or FIXED row in `data-rules-conformance.md` has no test.
  - Req DE-R12
  - Accept: every row marked OK or FIXED in `data-rules-conformance.md` has a passing test.

- [ ] 2.13 After spec 01 lands: end-to-end on generator seeds 1 to 3, plus note-classifier accuracy against
  the raw note categories (scorecard input).
  - Req DE-R5.6, DE-R11.3
  - Accept: zero error-severity issues on official data, and an accuracy table recorded.
