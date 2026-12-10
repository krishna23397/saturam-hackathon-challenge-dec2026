# 02 Data engineering: requirements

**Status:** draft for review, together with design.md and tasks.md. Nothing is implemented yet.
**Parent:** master spec R3 (stage 1: load into raw, clean and KPI layers), R13 (block contract), R12
(security).
**Depends on:**
- the stand-in `contract/` (Phase 0, built)
- spec 01 for realistic data. Tests here use small hand-built fixtures, so this spec does not wait for the
  generator.
**Feeds:**
- spec 03 (agreement reading: `extract_terms`, `resolve_amendments`, `build_graph`)
- spec 04 (matching, findings, filing)

**Sources:** S = `Statement_3_CPG.pdf`, H = `Gradient_Handbook (1).pdf`, P = `ShelfGuard_PRD.md` (all in
`docs/shelfguard/`).

**Labels:** [M] mandatory (S or H) · [P] proposed (PRD or team) · [C] configurable setting · [O] open
(SCHEMA.md or mentor).

## Introduction
This spec turns the prescribed Statement 3 files into three layers inside the run's data store. It uses
reusable, contract-compliant blocks, and it works on **any** team's prescribed files.

- **Raw (Bronze):** an immutable, verbatim copy of every source record and document, with lineage.
- **Clean (Silver):** typed, validated, standardised tables. Original values are preserved and missing
  values stay missing.
- **KPI (Gold):** business measures that later stages need: weekly sales, visit coverage, store-level
  mechanic observations, stockout metrics and promotion compliance inputs.

Genuine technical defects go to a separate data-quality and quarantine report. Business conditions
(duplicate deductions, wrong stores, outside dates, low coverage) are **not** defects. They flow through
untouched so the finding rules (spec 04) can decide them.

## Principles (apply to every requirement)
1. **No new business rules.** This spec computes inputs and measures only. It never assigns a finding,
   reason, amount or route, and never compares compliance to a threshold or coverage to one half. (S p2)
2. **Preserve, then derive.** Raw values are never overwritten. Every derived value sits beside its
   source value.
3. **Never silently drop.** Every record is accounted for: in clean, or in quarantine with a reason.
4. **Binding-only.** Only DATA_DIR files are read: the prescribed tables, `agreements/` and `meta.json`.
   Never `_key/`, never our raw source-system folder.

---

## DE-R1 Raw layer (Bronze)
**User story:** As an analyst or auditor, I can trace any clean value back to the exact source row or
document, with its original text.

1. [M] WHEN the pipeline runs THEN it SHALL read each prescribed table (`retailers`, `stores`,
   `products`, `deductions`, `visits`, `sales_weekly`), every `agreements/*.md` document, and `meta.json`,
   through the injected data store only. (H §4, §5.1)
2. [P] The raw layer SHALL hold every row **verbatim as strings**, including empty cells, unknown extra
   columns and odd tokens, plus lineage:
   - `_source` (file name)
   - `_record` (1-based data record number)
   - `_row_sha256` (hash of the verbatim row)
   - `_evidence_source`: the exact table name (`deductions`, `visits`, `stores` and so on)
   - `_evidence_id`: the primary-key value **verbatim** from the file. For a table with no single id
     column it is the key columns joined with `|`, so `sales_weekly` is `week|store_id|product_id`.
     Citations always use this value, so every cited id exists in the data. (H §5.3, S p4; conformance
     B1–B2)
3. [P] The raw layer SHALL hold every agreement document verbatim:
   - `doc_id` (file name without `.md`)
   - `kind` (`base` or `amendment`, from the file-name pattern `<id>_amend_<n>`)
   - `base_id` and `amend_no`, an **integer**, so `_amend_10` sorts after `_amend_9` (conformance A7)
   - `text` (unchanged, including Tamil or other Unicode)
   - `sha256` and `chars`
4. [P] Raw tables SHALL be **write-once** within a run. A second write to the same raw table fails. (This
   needs the contract extension in design D2-1.)
5. [P] The raw step SHALL produce an inventory per source: present or missing, record count, header
   columns, missing binding columns, extra columns, and sha256 of the content.
6. [M] IF a prescribed table or the `agreements/` folder is missing THEN the step SHALL record an
   error-severity quality issue and continue with what exists. The pipeline marks itself incomplete and
   never crashes. (H §5.3)

## DE-R2 Clean layer (Silver): schema and types
**User story:** As a downstream block, I receive typed, trustworthy tables without re-parsing strings, and
I can still see what the source said.

1. [M] Binding column names SHALL be validated against S p3. A missing binding column is an error. Extra
   columns are kept in raw, ignored in clean, and reported as info. (S p3, H §5.1)
2. [P] Typed conversion, per table:
   - ids, names and text → `str`, stripped of surrounding whitespace in the typed copy only. Ids
     **always stay strings**: they are never converted to numbers, so zero-padded text order equals
     number order (S p2). If a raw id differs from its stripped form, a warning is raised. Joins use
     the stripped form, citations the verbatim `_evidence_id`. (conformance B6–B7)
   - dates → `date` (strict `YYYY-MM-DD`)
   - month → `YYYY-MM`, derived
   - money and prices → exact `Decimal`
   - `shelf_share_pct` → `Decimal` from 0 to 100
   - units → integer, or `Decimal` if fractional
   - lists → `list[str]` split on `|`
   - booleans → `True` / `False` / `None`
3. [M] Booleans: `true` → True, `false` → False, an empty cell → **None (no value)**. An empty value never
   becomes False. (S p2–3, H §5.1)
   - 3a. [P] `out_of_stock` is a **required** boolean (decided 9 Dec). An empty value is an error issue
     and stays None. The other booleans may be empty without an issue.
4. [P] Non-canonical boolean case (`TRUE`, `False`) is standardised, with an info issue. Any other token
   (`yes`, `1`, `n/a`) becomes None, with an error issue. The raw string is kept.
5. [P] Numbers that fail to parse, or fall outside their allowed range (share outside 0 to 100, negative
   amount, price or units), become None, with an error issue. The raw string is kept.
6. [M] `rep_notes` and `reference_text` SHALL be kept **verbatim** in clean (`*_raw`). A normalised copy
   (Unicode NFC, collapsed whitespace) may sit beside it. Empty notes are None. (S p2, P §5.2)
7. [M] Clean visits SHALL keep the **original checkbox values** (`display_present`, `promo_price_seen`,
   `out_of_stock`) unchanged. Note-based interpretation is a separate Gold field (DE-R5). (S p2)

## DE-R3 Clean layer: business-format and reference checks
1. [M] Deduction periods: `period_start` is the 1st of a month and `period_end` the last day of the same
   month. A violation is an error issue on that deduction, and the record is **kept**. (S p2)
2. [P] Weeks in `sales_weekly` SHALL be Mondays. A violation is an error issue, and the row is kept and
   excluded from week-based KPIs.
3. [M] Referential checks, all producing quality issues:
   - store → retailer
   - visit → store
   - sales → store and product
   - deduction → retailer
   - each cited store → existing store
   - cited store's retailer = deduction's retailer
   - cluster unique across retailers (S p3)
4. [M] A cited store that does not exist, or belongs to another retailer, is a **warning**. The deduction
   is kept unchanged. Whether that makes it wrong_stores is decided by spec 04, never here. (S p2)
5. [P] Agreement documents: an amendment without its base document is an error. A file name that matches
   neither pattern is a warning. Term-level checks belong to spec 03.
6. [P] `meta.json`: `statement` = 3, `as_of_date` is a valid date, and `params.auto_file_limit_inr` is
   present and numeric. Clean holds a typed `run_meta` record. A mismatch is an error, and the run
   continues.
7. [P] Event dates after `as_of_date` produce a warning. They are kept, because judges' data may differ.

## DE-R4 Duplicates, business cases and quarantine
1. [M] Business duplicate deductions (different `deduction_id`s, same agreement and period) SHALL NOT be
   removed, merged or flagged as defects. The same holds for outside-date, wrong-store,
   insufficient-evidence and over-fee situations. (S p2, P §5.1)
2. [P] **Key defects** go to quarantine, which is the only kind of exclusion:
   - a row with an empty primary key
   - a second row whose primary key repeats an earlier one (for example the same `deduction_id` twice)
   The first occurrence stays in clean. The quarantined copy is kept in full with its reason.
3. [P] Ragged rows (more or fewer fields than the header) stay in raw verbatim with an error issue. Clean
   keeps the parsable binding fields.
4. [M] Account for every deduction: clean deductions + quarantined deductions = raw deductions. The final
   results (spec 04) still output every distinct `deduction_id`.
5. [P] Missing visits for a store-month are **not** a defect. They are evidence (coverage), never imputed
   and never filled.

## DE-R5 Field-note interpretation (Silver to Gold enrichment)
**User story:** As the proof checker, I see both what the rep ticked and what the rep wrote, and which one
counts under the binding one-way override.

1. [M] For each visit, the step SHALL derive:
   - `display_effective`: False if `display_present` is True and the notes say the display was not there,
     otherwise equal to `display_present`
   - `price_effective`: the same, for `promo_price_seen`

   It SHALL NEVER turn False or None into True, and SHALL NEVER change `shelf_share_pct` or
   `out_of_stock`. (S p2)
2. [P] Notes are classified deterministically into a `note_signal` set:
   `negative_display`, `negative_price`, `positive_display`, `positive_price`, `stock`, `unrelated`,
   `ambiguous`, `none`. The classifier uses a committed, versioned lexicon [C] covering English, Tamil
   (Unicode), mixed Tamil-English (romanised) and broken English. It applies NFC normalisation, case
   folding and negation patterns.
   - 2a. [M] The lexicon SHALL detect the statement's own examples as negative: "no end-cap set up"
     (display) and "regular price on shelf" (price). (S p2; conformance E6)
3. [P] Conflicting signals in one note (for example negative and positive display) give `ambiguous`.
   Ambiguous notes **do not** override, and are flagged `note_needs_review` for the agent (spec 04).
4. [P] Each visit keeps `note_matched_terms` (the matched lexicon entries) and a `note_language` guess
   (script-based: `ta`, `en`, `mixed`, `unknown`), so the override can be explained and quoted.
5. [P] `notes_contradict_display` and `notes_contradict_price` are True only when an override actually
   flipped a True checkbox.
6. [P] The classifier is measured, not assumed. Spec 01's raw note categories give a labelled set.
   Accuracy, and the confusion between negative and ambiguous, are reported in the scorecard. (H §7: no
   unmeasured claims)

## DE-R6 KPI layer (Gold): agreement-independent measures
1. [P] **Store-month observations**, one row per (store_id, month) with at least one visit:
   - visit count and visit ids
   - counts of display raw True, effective True and empty
   - counts of price raw True, effective True and empty
   - out_of_stock True and empty counts
   - shelf-share values and empty count
   - note contradiction counts and note_needs_review count
2. [P] **Weekly sales panel**, one row per (week, store_id, product_id) from clean sales: units, price,
   revenue = units × price, and `month_days` (the days of the week falling in each month) [O week-month
   attribution].
3. [M] These measures SHALL NOT include any threshold comparison or finding. (S p2)

## DE-R7 KPI layer (Gold): promotion compliance inputs and weekly promotion sales
Input: effective agreement terms (table `clean.effective_terms`, produced by spec 03; see the design
interface). Until spec 03 exists, the terms come from test fixtures.

1. [M] For each agreement and each relevant month (every month inside its effective dates, plus every
   month of any deduction from the same retailer), the step SHALL compute: (S p2)
   - contracted stores (as amended)
   - visited stores: contracted stores with at least one visit in that month
   - coverage as an exact fraction: visited ÷ contracted
2. [M] Per (agreement, month, visited store), the step SHALL compute:
   - number of visits
   - mechanic successes, using the agreement's mechanic: `display_effective` True for display,
     `shelf_share_pct` ≥ agreed share for shelf_placement, `price_effective` True for price_cut. An empty
     value is not a success.
   - out_of_stock True count
   - `store_complies` = (successes × 2 > visits) **and** (oos × 2 ≤ visits)

   These follow the binding definitions exactly, with "exactly half is not more than half". (S p2)
3. [M] Per (agreement, month): `complying_stores`, `visited_stores`, and `compliance_rate` as an exact
   fraction (None when visited = 0). The agreement's `threshold_pct` is carried for convenience but
   **never compared** here. (S p2)
4. [M] Only visits in that month to that agreement's stores count. Because two agreements never cover the
   same store in the same month, a visit belongs to at most one agreement-month. The step verifies this and
   reports a violation as a data-quality error. (S p2)
5. [M] **Weekly sales during each promotion** (S stage 1): per (agreement, week, product), units and
   revenue summed over contracted stores, for the agreement's products. Each week has:
   - a phase: `baseline` (the N weeks before start [C, default 8]), `promo` (any day inside the effective
     dates) or `post` (the N weeks after end [C, default 4])
   - `days_in_promo` (0 to 7)
6. [P] **Promotion sales summary** per agreement: average baseline-week units, average promo-week units,
   and lift = promo ÷ baseline (None if there is no baseline). Marked **supporting evidence only. It never
   decides a finding.** (S p2)
7. [P] Products in an agreement that have no sales rows, or stores with no sales, are reported as info
   ("no sales observed"). Missing sales are never filled with zero.

## DE-R8 Data-quality and quarantine report
1. [P] Every issue SHALL have: `issue_id` (deterministic), `severity` (`error` / `warning` / `info`),
   `check`, `source`, `record_id`, `field`, `raw_value`, `message`, `affected_deduction_ids` and
   `status` (`open`).
2. [P] Affected deductions are derived structurally, never by finding:
   - a deduction issue affects that deduction
   - a store or visit issue affects deductions citing that store in that month
   - an agreement-document issue affects deductions whose reference text contains that agreement id
     (exact token)
3. [P] A report summary gives counts by severity, check and source, the number of quarantined records,
   and the deductions affected by at least one error.
4. [P] Blocks return the report data. The **runner** writes it as a run artefact, `runs/<run_id>/
   data_quality.json`, plus a readable `.md`. This is allowed in dry run, since it is not an outbox action.
5. [M] The report SHALL NOT contain secrets or answer-key content, and SHALL NOT call any record a
   finding.

## DE-R9 Portability: prescribed judge files only
1. [M] The pipeline SHALL run end to end with a DATA_DIR containing only the prescribed files and
   `meta.json`, with no `_key/`, no raw source folder and no tags. (H §5.2, §6)
2. [M] It SHALL rely only on binding columns (and extras agreed in SCHEMA.md). It SHALL tolerate extra
   columns, any column order, a UTF-8 BOM, CRLF line endings and different id widths. (H §5.2)
3. [P] It SHALL NOT assume our id grammar, store counts or agreement counts. Tests use a second fixture
   with a different id style (for example `ST-17`, `AG-0042`) and still pass.

## DE-R10 Block contract and engineering
1. [M] Every block SHALL have:
   - one typed `run(inp, settings, ctx) -> BlockResult`
   - a `manifest.yaml` that passes the manifest check
   - behaviour tests in `test_block.py` that need no model key
   (H §4)
2. [M] Data store, graph, model and outbox come in through `Context`. Blocks never open files, read the
   environment or import each other. All settings come in as input. The contract check enforces this.
   (H §4)
3. [M] Dry run SHALL behave identically for these blocks, because they write only run-scoped store
   layers. The run record lists every read and every store write. (H §4, §8)
4. [P] Block designs are generic (schema-driven loader, lexicon-driven note reader). The Statement 3
   specifics live in settings files under `usecase/config/`, not in block code. That is what makes the
   blocks reusable in ROIzor.
5. [P] Performance: the full data-engineering chain runs in under 60 seconds on 600 deductions, 5,000
   visits and 400,000 sales rows.
6. [P] mypy strict SHALL cover `blocks/`.

## DE-R11 Verification
1. [P] Each block test covers its edge cases (see the design's testing table). At least one test per
   preserved-value rule shows the raw value surviving next to the derived value.
2. [P] An integration test runs the whole chain on (a) a hand-built Statement 3 fixture, and (b) a
   judge-style fixture with a different id style and no extras. It asserts layer contents, record
   accounting and the quality report.
3. [P] Once spec 01 lands, an end-to-end test on generator seeds 1 to 3 asserts zero error-severity issues
   and full record accounting on clean data.

## DE-R12 Data-rules conformance
1. [M] Every handbook §5 and Statement 3 data rule the logic layer touches is listed in
   `data-rules-conformance.md`, with where it is enforced and its test. A rule that is not yet enforced
   blocks the spec from being called done.
2. [M] `tests/test_data_rules_conformance.py` holds one test per conformance id (A1 to F6) that belongs
   to spec 02. Rows marked →03 or →04 move to those specs' test files.
3. [M] A guard test fails if any spec 02 block contains a threshold comparison, a half-coverage
   comparison, or a finding or route value. (Conformance F6: no invented rules)

## Open questions
| # | Question | Default |
|---|---|---|
| O2-1 | Week-to-month attribution for KPI display | Keep `month_days`. Phase = promo if any day falls inside the dates. Never used by findings |
| O2-2 | Baseline and post window lengths | 8 and 4 weeks [C] |
| O2-3 | Units: integer only, or fractional allowed? | Accept both, flag fractional values as info |
| O2-4 | Case-insensitive `TRUE`/`FALSE` | Standardise, with an info issue |
| O2-5 | How an empty `out_of_stock` is read (also O6 in spec 01) | **Decided:** `out_of_stock` is a required boolean. An empty value (possible in other teams' data) gives an **error** issue, stays None, and is not counted as out of stock (the count is of True only). The visit is kept |
