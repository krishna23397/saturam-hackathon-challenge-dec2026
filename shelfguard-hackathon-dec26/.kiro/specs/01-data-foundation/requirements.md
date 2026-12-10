# 01 Data foundation: requirements

**Status:** draft for review (revised 9 Dec). `design.md` and `tasks.md` exist as earlier drafts and
will be updated to match once these requirements are approved. Nothing is implemented.
**Parent:** master spec `.kiro/specs/shelfguard/` (R2, R3.3 and R9 interfaces).
**Sources (in `docs/shelfguard/`):** S = `Statement_3_CPG.pdf`, H = `Gradient_Handbook (1).pdf`, P =
`ShelfGuard_PRD.md`. S and H bind. P is proposed design. Steering: `business-rules.md`, `data-generation.md`,
`security.md`.

**Labels:**
- **[M]** mandatory (S or H)
- **[P]** proposed (PRD or team)
- **[C]** configurable generator parameter, with its default
- **[O]** open: agree in `data/SCHEMA.md` with the other team and get mentor sign-off. Until then, use the
  stated default.

## Introduction
The data foundation produces a **coherent synthetic CPG business world**. One fictional manufacturer,
NutriVale, runs trade promotions with 8 fictional retailers (for example MetroBasket). Six simulated source
systems record what happened in business order: master data, signed agreements and amendments, store
visits, daily sales, monthly retailer deductions, and later dispute outcomes. Those events are exported into
the prescribed Statement 3 files with an isolated answer key.

The answer key is produced by applying the binding rules to the exported files, not from planting intent.
An independent validator proves the data is correct before anyone builds on it.

## Glossary
- **DATA_DIR**: the binding folder the system and judges read (prescribed files, `meta.json`, `_key/`).
- **Raw source folder**: our optional simulated source-system events, stored **outside** DATA_DIR.
- **Authoring terms**: the structured terms the generator writes agreements from (TPM truth).
- **Oracle**: a pure module that applies the S p2 rules to exported data. It is independent of the
  runtime matcher and blocks.
- **Planted case**: a deduction deliberately created to produce a given finding.
- **Decisive**: a value that changes a deduction's finding if altered.

## Revision (9 Dec, for review)
Re-checked against the steering files, the PRD, the statement, the handbook and what spec 02 has built.
Changes since the first draft:
- `out_of_stock` is always a boolean (user decision; DF-R6.2a, O6).
- Spec numbering is corrected: data layers are spec 02, agreement reading spec 03, matching, findings and
  filing spec 04.
- New **DF-R19**: generated data must pass the spec 02 data layers with zero error issues and must follow
  the evidence-id and reference rules the logic layer relies on.
- New **DF-R20**: the generator's note pools and the runtime note lexicon stay independent, and their
  agreement is measured, not assumed.

## Out of scope
- Runtime blocks: data layers (spec 02), agreement reading (spec 03), matching, findings, filing and the
  agent (spec 04).
- The hand-labelling process itself. This spec only provides a sampler hook (DF-R15.4).
- Dashboards, replay UI and photo or vision data.

---

## DF-R1 Commands, inputs and outputs
**User story:** As a judge or teammate, I run one command with a seed and get a complete, reproducible
data folder.

1. [M] WHEN `make data SEED=n OUT=dir` runs THEN the generator SHALL write to `dir` exactly the binding
   DATA_DIR content:
   - the seven CSV tables: `retailers`, `stores`, `products`, `deductions`, `visits`, `sales_weekly`, plus
     no others unless agreed in SCHEMA.md
   - `agreements/*.md`
   - `meta.json`
   - `_key/answer_key.json`
   (S p3, H §5.1)
2. [P] WHEN the generator runs THEN it SHALL write optional raw source events to a separate folder
   `<dir>_raw/` [C `--raw-out`, default sibling]. It SHALL NOT write anything else into `dir`.
3. [M] The generator SHALL make **no model or network call**, and SHALL use only committed templates and
   the seed. (H §5.2)
4. [M] WHEN it finishes THEN the total runtime SHALL be under 10 minutes on a laptop. [P] Target: under 2
   minutes. (H §6)
5. [M] `meta.json` SHALL equal `{"statement": 3, "seed": n, "as_of_date": "YYYY-MM-DD", "params":
   {"auto_file_limit_inr": 200000}}`. Extra params are allowed only if listed in SCHEMA.md. (H §5.1, S p3)
6. [P] IF any validation in DF-R13 fails THEN the generator SHALL exit non-zero, print actionable
   diagnostics (rule, record ids, expected and actual), and leave no partial DATA_DIR that looks complete.
   It writes to a temporary folder and renames on success.

## DF-R2 Format conformance
1. [M] Every CSV SHALL be UTF-8 with a header row and comma separators. Dates are `YYYY-MM-DD`, weeks are
   the Monday's date, months are `YYYY-MM`, lists are pipe-separated, booleans are `true`/`false`, and an
   empty cell means no value. (H §5.1)
2. [M] The binding column names and order SHALL match S p3 exactly:
   - `retailers`: retailer_id, name
   - `stores`: store_id, retailer_id, region, cluster
   - `products`: product_id, brand, category, list_price
   - `deductions`: deduction_id, retailer_id, invoice_id, date, period_start, period_end, amount,
     stores_cited, reference_text
   - `visits`: visit_id, store_id, date, display_present, shelf_share_pct, promo_price_seen, out_of_stock,
     rep_notes
   - `sales_weekly`: week, store_id, product_id, units, price
3. [P][O] Ids are zero-padded with fixed width (proposed: `R001`, `S0001`, `P0001`, `A001`, `D0001`,
   `V00001`, `INV-<retailer>-<6 digits>`). Promo codes follow a retailer-scoped pattern (proposed
   `NV-<retailer>-<yy>-<4 digits>`). The id grammar is recorded in SCHEMA.md.
4. [P][O] Money is written with at most 2 decimals and no thousands separators. Generated amounts are
   whole rupees by default [C].
5. [M] `shelf_share_pct` and the agreed share SHALL be numbers from 0 to 100. The mechanic SHALL be one of
   `display`, `shelf_placement`, `price_cut`. (S p3)

## DF-R3 Simulated source system: MDM (master data)
1. [M] At least 8 retailers, 400 stores and 150 products. (S p3)
2. [M] Every store belongs to one retailer. A `cluster` value SHALL be unique across retailers and belong
   to the store's retailer. (S p3)
3. [P] Regions come from a fixed list (North, South, East, West, Central). Clusters are named
   `<retailer>-<city code>-<zone>`, for example `R001-BLR-East`. Each retailer has at least 3 clusters, and
   each cluster at least 4 stores.
4. [P] Products belong to NutriVale brands and realistic CPG categories (for example biscuits, beverages,
   breakfast cereal, snacks, dairy, personal care). `list_price` is in INR and plausible for its category.
5. [P] Names are fictional and seeded. No real company, person, address or logo. A blocklist check rejects
   known real retailer and brand names.
6. [P] Raw MDM snapshots (JSON) carry `source_event_id`, `event_time`, `ingest_time`, `batch_id` and a
   payload hash.

## DF-R4 Simulated source system: TPM (agreements and amendments)
1. [M] At least 120 agreements, each rendered as `agreements/<agreement_id>.md`. Amendments are
   `<agreement_id>_amend_<n>.md` with n = 1, 2, … (S p3)
2. [M] Each agreement text SHALL state: retailer, stores (an explicit list **or** a cluster), products,
   mechanic, start and end dates, monthly fee, compliance threshold %, agreed shelf share % (for
   shelf_placement), and promo code. (S p3)
3. [M] Start dates SHALL be the 1st of a month and end dates the last day of a month, for both base and
   amended dates. (S p2)
4. [M] Each amendment SHALL state only the terms it changes (any of dates, stores, fee, threshold). WHERE
   several amendments change the same term, the highest number wins for every period. (S p2)
5. [M] Two agreements SHALL NEVER cover the same store in the same month, after amendments. (S p2)
6. [M] Agreement text SHALL be rendered from authoring terms through a committed template pool in
   `data/templates/`. A different seed SHALL give different documents (wording, order, layout and terms).
   The same seed SHALL give byte-identical documents. (S p3, H §5.2)
7. [P] The pool SHALL hold at least 4 phrasings per term, at least 3 document layouts (letter, clause list,
   table), and at least 3 phrasings per amendment type. Dates, amounts and percentages appear in more than
   one written form (for example "INR 1,25,000", "Rs. 125000", "₹1.25 lakh"). Every form must parse back
   unambiguously (DF-R13.4).
8. [P] At least 30% of agreements run longer than one month, so they can carry several deductions. At
   least 10% of agreements have one or more amendments, and every amendment type (dates, stores, fee,
   threshold) occurs at least twice.
9. [P] Raw TPM events: authoring terms (JSON), `signed_date` (before the start date), amendment
   `issued_date`, and author. Authoring terms are generator truth and are **never** placed in DATA_DIR.

## DF-R5 Simulated source system: ERP and retailer finance (deductions)
1. [M] Exactly 600 deduction lines with the binding columns. Each covers one calendar month:
   `period_start` is the 1st and `period_end` is the last day. (S p2–3)
2. [M] `stores_cited` is pipe-separated store ids of the deduction's retailer. Every matched agreement
   belongs to that retailer. (S p2–3)
3. [M] `reference_text` SHALL be messy. **At least 30% (≥ 180) SHALL carry no promo code.** They may still
   name an agreement id, or name nothing at all. (S p3)
4. [P] Reference styles, mixed by seed:
   - a clean code
   - a code with noise (case, spacing, hyphens, a prefix or suffix)
   - an agreement id in a sentence
   - two references (two_promotions)
   - a free-text description only (mechanic, month, cluster)
   - an invoice-style note
   - an unknown or retired code (no_agreement)
   - a near-miss code differing by one character
5. [M] `reference_text` and every other binding field SHALL NOT leak the answer. No words such as
   "duplicate", "invalid", "over fee" or "planted", and no tags. (H §5.3, honesty)
6. [P] Raw ERP events: invoice issue, short-payment event and claim line, with `event_time` and
   `ingest_time`. `invoice_id` links each deduction to an invoice.

## DF-R6 Simulated source system: field visit application
1. [M] At least 3,000 visits with unique `visit_id`, made to stores that exist, with dates on or before
   `as_of_date`. (S p3)
2. [M] Booleans are `true`/`false` or empty. "Not observed" and unanswered SHALL be exported as **empty**,
   never as false. Some `rep_notes` SHALL be missing. (S p3, P §5.2)
   - 2a. [P] **Decided:** `out_of_stock` is always `true` or `false`, never empty. Stock is always
     recorded on the visit form. Empty values apply only to `display_present`, `shelf_share_pct` and
     `promo_price_seen`.
3. [M] Some visits SHALL have notes that contradict a **true** display or price checkbox (one-way
   override). Shelf share SHALL never be overridden by notes. (S p2)
4. [P] Notes SHALL be representative and multilingual, in four languages:
   - English
   - Tamil in Unicode (for example "காட்சி அமைக்கவில்லை")
   - mixed Tamil-English, romanised (for example "display illa", "offer price podala")
   - broken English (for example "display not put", "normal price only")

   Each note falls into one category: `positive`, `negative_display`, `negative_price`, `stock`,
   `unrelated` or `ambiguous`.

   The language mix is [C]. The default is English 50%, mixed 20%, broken English 20%, Tamil 10%.
5. [O] Which languages may appear in **decisive** negative notes. The default is all four. A switch [C]
   `decisive_notes_languages` limits decisive notes to the languages agreed in SCHEMA.md.
6. [P] `ambiguous` notes ("display partly done", "bit low stock") SHALL NOT be decisive. The oracle reads
   only checkbox values plus the generator's known override intent, never ambiguous text.
7. [P] Raw form submissions (JSON) carry `observed_time`, `ingest_time` (some late), rep id, answers
   including `not_observed`, and the note's language and category. Only the export is binding.

## DF-R7 Simulated source system: retail POS
1. [M] `sales_weekly.csv` SHALL hold rows at the grain week × store_id × product_id. `week` is the
   Monday's date, and `units` and `price` are numbers. (S p3, H §5.1)
2. [O] Grain coverage: the statement gives "store × product × week" as the grain, not as a full cross
   product. The default [P] is an assortment-based panel. Each store carries a seeded assortment (about 20
   to 30 products, always including every product of every agreement covering it), over every week from
   the baseline window to `as_of_date`. This needs mentor confirmation.
3. [P] Daily transactions are simulated with baseline demand, weekday seasonality, promotional uplift for
   compliant promotions, weak uplift for non-compliant ones, stockout dips, post-promotion decline, and some
   high-sales-despite-low-compliance cases. The weekly row aggregates days Monday to Sunday.
   `price` = units-weighted average transaction price [O], and a zero-unit week shows the shelf price [O].
4. [M] Sales SHALL NOT be needed to decide any finding. The oracle never reads sales. (S p2)
5. [P] Daily raw lines go to the raw folder only.

## DF-R8 Simulated source system: dispute management
1. [P] For demo only, the generator MAY emit investigation and settlement events: opened, evidence
   requested, retailer response, and accepted, rejected or partially settled. They are dated after the
   deduction date and on or before `as_of_date` [C, default off for `make data`].
2. [M] These events are **derived from the answer key**, so they are truth-bearing. They SHALL live only in
   the raw folder, are never input to the system, and are treated like `_key/`.
3. [P] Never fabricate recovery. A settlement amount exists only as an explicit synthetic event.

## DF-R9 Business chronology
1. [P] Events SHALL follow this order for every agreement and deduction:
   1. MDM snapshot
   2. agreement `signed_date` < `start_date`
   3. amendment `issued_date` ≥ `signed_date`
   4. visits and daily sales during the promotion months
   5. promotion end
   6. deduction `date` > its `period_end`. Default lag 5 to 60 days [C]. Duplicates arrive later than the
      original, or on the same date with a higher id.
   7. investigation events after the deduction date.
2. [M] Every binding date (visits, deductions, weeks) SHALL be on or before `as_of_date`. `as_of_date`
   SHALL be after the last input event. (H §5.1)
3. [M] Outside-date deductions SHALL still be plausible claims. Their period is a real month outside the
   amended dates (often a month the original dates covered, or the month after the end), and their `date`
   still follows that period. (S p2, P §4.2)
4. [P] Amendment signing order never changes precedence: the highest number wins regardless of
   `issued_date`. (S p2)
5. [P] Some raw field events arrive late (`ingest_time` > `observed_time`). The binding export is the
   complete snapshot as of `as_of_date`. No binding row is filtered by arrival time.
6. [P] The simulation window is about 12 months [C] ending at `as_of_date`, plus at least 8 baseline weeks
   of sales before the first promotion.

## DF-R10 Planted cases and counts
1. [M] Of the 600 deductions, these counts SHALL be **exact**, as computed by the oracle on the exported
   files: (S p3)

   | finding / reason | count |
   |---|---|
   | invalid / duplicate | 20 |
   | invalid / outside_dates | 20 |
   | invalid / wrong_stores | 20 |
   | invalid / below_compliance | 20 |
   | partial / over_fee | 40 |
   | no_agreement | 15 |
   | insufficient_evidence | 10 |
   | valid | 455 |

2. [M] **At least 80% (≥ 96) of the 120 invalid and partial deductions** SHALL have
   `disputable_amount ≤ 200000`. [P] Default: 100 to 108 within the limit, and the rest above it. That
   gives at least 12 over-limit analyst cases, both invalid and partial.
3. [M] Planted duplicate, outside_dates, wrong_stores and two_promotions deductions SHALL **name** their
   agreements (by id or code). Planted no_agreement deductions SHALL fit no agreement by retailer, stores
   and dates. (S p2)
4. [M] Every non-planted deduction SHALL evaluate to valid, so no action is needed. (H §5.2)
5. [P] Over-fee amounts are fee × (1.05 to 1.6). Full-amount invalids range around the fee. Valid amounts
   are at or below the fee, with at least 5 exactly equal to the fee.
6. [P] Duplicates repeat an earlier deduction with the same matched agreement set and period. Their
   reference text and amount differ from the original in at least half the pairs, and the original is
   usually valid.

## DF-R11 Mandatory tagged cases and edge cases
1. [M] At least 2 of each tag SHALL appear in the answer key: `duplicate`, `two_promotions`,
   `missing_visits`, `notes_contradict`, `amended`. Tags are a list per record. A tagged finding counts in
   its planted group, and tagged valid cases are extra. (S p4)
2. [P] Default tag counts [C]:
   - two_promotions ≥ 4, at least 1 valid and at least 1 failing on only one of its two agreements
   - missing_visits ≥ 10, all insufficient_evidence plus some valid cases with exactly half coverage
   - notes_contradict ≥ 6, at least 3 decisive (below_compliance) and at least 1 valid where the override
     does not change the result
   - amended ≥ 8, covering each amendment type, including two amendments on the same term
   - duplicate = 20
3. [P] Boundary edge cases SHALL be planted inside the counted groups and catalogued in the raw folder
   (never in DATA_DIR or the answer key):
   - coverage exactly half (passes) and one store below half (insufficient)
   - mechanic success exactly half of a store's visits (store fails)
   - out_of_stock exactly half (store passes)
   - compliance rate equal to the threshold (passes) and just below it
   - amount equal to the fee (valid) and fee + 1 (partial)
   - disputable amount equal to 200000 and 200001
   - a duplicate on the same date decided by the lower id
   - a duplicate that is also outside dates (duplicate wins, rule 2 before 3)
   - an outside-dates claim also below compliance (outside_dates wins)
   - below compliance with amount over the fee (full amount, not the excess)
   - an empty mechanic value (counts as not shown)
   - shelf_placement with shelf share exactly at the agreed share (shown)
   - a cluster-based agreement whose stores are changed by an amendment
   - a fallback match (no reference) that relies on amended dates
4. [P] Each boundary case appears at least once per seed. The validator checks this using the raw
   catalogue.

## DF-R12 Answer key
1. [M] `_key/answer_key.json` = `{"statement": 3, "seed": n, "records": {"deductions": [...]}}` with all 600
   records. Each record has `deduction_id`, `agreement_ids` (a list, empty for no_agreement), `finding`,
   `reason`, `disputable_amount` and `tags`. Valid, no_agreement and insufficient_evidence records have
   reason "" and amount 0. (S p3)
2. [P] The answer key SHALL be computed by the **oracle from the exported files**: agreements parsed back
   from text, not authoring terms. The generator SHALL also compare the oracle result with its planting
   intent. Any mismatch fails the run. The generator **never silently relabels**.
3. [M] The answer key lives only under `_key/`. No binding file reveals any key field. (H §5.1)

## DF-R13 Independent validation
`data/validate.py DATA_DIR [--raw RAW]` runs at the end of `make data` and stand-alone. It reads files
only, never generator internals.

1. [P] **Schema:** exact headers, types, enums, booleans, date formats, Monday weeks, id uniqueness, no
   stray columns, UTF-8, and the `meta.json` shape.
2. [P] **Relationships:**
   - every foreign key resolves: store → retailer, deduction stores → retailer, visit store, sales
     store and product
   - cluster uniqueness and ownership
   - agreement retailer, stores and products exist
   - no store in two agreements in the same month
3. [P] **Chronology:** month boundaries, one-month periods, visit and sales dates on or before
   `as_of_date`, and deduction dates after their period. With `--raw`, also the signing and amendment order
   in DF-R9.
4. [P] **Documents:**
   - every agreement and amendment re-parses with a parser **independent of the templates' fill code**
     (pattern-based reader)
   - the parsed terms equal the authoring terms (with `--raw`)
   - a different seed gives different text (checked by a test, not per run)
5. [P] **Rule precedence:** the oracle re-derives every answer-key record from the files. Mismatches are
   listed by deduction id and rule.
6. [M] **Counts:** sizes at least the minimums, planted counts exact, ≥ 180 without a promo code, ≥ 96
   within the limit, every tag ≥ 2.
7. [M] **No action on non-planted rows:** all 455 evaluate to valid.
8. [P] **Leakage:** no key fields or tag words in binding files. DATA_DIR contains no raw-folder files.
9. [P] **Reproducibility:** the same seed gives byte-identical DATA_DIR (checksums). Seeds 1, 2 and 3 give
   different documents and different answer keys.
10. [P] **Realism sanity:** for example, the share of valid deductions with compliance ≥ threshold is 100%,
    promo-week sales median > baseline median for compliant promotions, and notes languages are within
    ±5 points of the configured mix.
11. [P] The output is a machine-readable report (`validation.json`, written to the raw folder) and a
    readable summary. Exit code 0 only if every [M] check and every enabled [P] check passes.

## DF-R14 Portability: binding-only operation
1. [M] The application SHALL work on the other team's prescribed files alone. The validator's binding
   mode (no `--raw`) and all downstream code SHALL need only DATA_DIR. (H §5.2, §6)
2. [P] A test SHALL delete the raw folder and the `_key/` folder, then run the validator in binding mode.
   It passes the schema, relationship, chronology and document re-parse checks, and skips the count and
   precedence checks with a clear notice.
3. [P] The generator and validator SHALL NOT depend on our id grammar beyond what SCHEMA.md fixes. A test
   renames ids consistently and still validates in binding mode.
4. [P] Readers SHALL tolerate extra unknown columns and column order changes in input, logging them. They
   rely only on binding columns and agreed extras.

## DF-R15 Configuration
1. [C] All generator parameters (sizes, planted counts, tag counts, language mix, deduction lag,
   simulation window, over-limit share, assortment size, dispute events on or off) come from one typed
   config file `data/generator_config.yaml` with defaults. Binding values (planted counts, 200000, the 30%
   and 80% minimums) are validated and **cannot be set below the statement's minimums**.
2. [P] The binding `auto_file_limit_inr` comes from config, must equal 200000, and is written to
   `meta.json`.
3. [P] Seeds drive one random generator, passed explicitly. No global random state and no wall-clock
   dependence. `as_of_date` is derived from the seed and config, not from today's date.
4. [P] A hook writes a **stratified sample of 100 deduction ids** to the raw folder for blind labelling.
   It covers every group, every tag and the no-promo-code references, and stores ids only, never labels.

## DF-R16 Robustness fixtures (separate from official data)
1. [P] `make fixtures` writes small deterministic fixtures to `data/fixtures/robustness/`, covering:
   - agreements missing a mandatory term (fee, threshold, dates, mechanic, stores, products, promo code)
   - a malformed amount
   - a non-month-boundary date
   - an amendment that names an unknown term
   - a cluster with no stores
   - a duplicated agreement id
   - a CSV with an extra column
   - a CSV with a missing optional value
2. [M] These fixtures SHALL never appear in `make data` output or in the official 600. (P §5.1)
3. [P] Each fixture has an expected-outcome file (for example "quarantine: missing fee, affected
   deductions: D0003"), so later specs can test quarantine behaviour.

## DF-R17 Shared schema document
1. [M] `data/SCHEMA.md` SHALL record:
   - the binding columns and value lists
   - our extras, if any (none planned)
   - the id and promo-code grammar
   - money format
   - the notes language policy
   - the sales grain and price convention
   - chronology conventions
   - every [O] item with our proposed default

   It is marked "draft, pending agreement with the other team and mentor sign-off". (H §5.2)

## DF-R18 Quality of the generator code
1. [M] Typed Python, passing `make check`. Tests run without a model key. (H §8)
2. [P] The oracle is a pure module with golden-case tests (`tests/golden_rules.json`) covering every S p2
   rule and boundary in DF-R11.3. The findings block (spec 04, `investigate_proof`) copies the same rules
   and must pass the same golden file.
3. [P] Unit tests cover every validator check by corrupting one valid fixture per check and expecting that
   check to fail.

## DF-R19 Compatibility with the logic layer (spec 02 data rules)
**User story:** As the logic layer, I can read generated data with the same rules I apply to the judges'
data, so a clean run on our data means something.

1. [P] WHEN the spec 02 chain (`capture_raw` → `standardize_tables` → `interpret_field_notes` →
   `store_observations` → `promotion_kpis` → `data_quality_report`) runs on official generated data
   THEN it SHALL report **zero error-severity issues** on seeds 1, 2 and 3 (spec 02 task 2.13).
2. [M] Ids SHALL be written without surrounding whitespace, and every cited id SHALL exist verbatim in
   its table. Evidence ids follow H §5.3: sales rows are `week|store_id|product_id`, and an agreement id
   is the file name without `.md`. (conformance B1–B3)
3. [M] Amendment numbers are positive integers, compared numerically. Ordering past 9 (`_amend_10`
   after `_amend_9`) is exercised by a robustness fixture with amendments 1 to 10. Official data does not
   need that many amendments. (conformance A7)
4. [P] The reference grammar (design D1-3) SHALL be written into `SCHEMA.md`, so the oracle, the runtime
   matcher (spec 04) and the other team use the same definition of "names an agreement".
5. [M] No two agreements cover the same store in the same month after amendments. The spec 02
   `promotion_kpis` overlap check SHALL find zero overlaps on official data. (S p2; conformance E8)
6. [P] Business situations (duplicates, wrong stores, outside dates, insufficient evidence, over fee)
   SHALL appear only as findings in the answer key, never as technical defects in the binding files.

## DF-R20 Note pools and the runtime lexicon stay independent
1. [P] The generator's note phrases (`data/templates/notes/*.yaml`, with categories) and the runtime
   lexicon (`usecase/config/notes_lexicon.yaml`) SHALL be separate files, maintained separately, so the
   system is not tested on the exact phrases it was built from.
2. [P] Agreement between them SHALL be measured on generated data, using the raw-folder note categories
   as labels: precision and recall of negative display and price signals, and the ambiguous rate. The
   result is reported in the scorecard (spec 02 DE-R5.6). Target ≥ 95% recall on **decisive** negative
   notes. A shortfall is reported honestly, not hidden by copying phrases across.
3. [P] At least 20% of decisive negative notes SHALL use phrasings that do not appear verbatim in the
   runtime lexicon (spelling variants, word order, extra words), so the measurement is meaningful.

---

## Open questions (for SCHEMA.md and the mentor)
| # | Question | Default until answered |
|---|---|---|
| O1 | Is `sales_weekly` a full store × product × week cross product, or the grain only? | Assortment panel (DF-R7.2) |
| O2 | Which languages may appear in decisive notes, given both teams' systems must read both generators? | All four, switchable (DF-R6.5) |
| O3 | Id and promo-code grammar | DF-R2.3 proposal |
| O4 | Money precision and rounding | Whole rupees, at most 2 decimals |
| O5 | Weekly price convention and zero-unit weeks | Units-weighted average, shelf price at zero units |
| O6 | How an empty `out_of_stock` is read | **Decided (user, 9 Dec):** `out_of_stock` is always a boolean. Our generator never writes it empty (DF-R6.2a). Still to be confirmed with the other team in SCHEMA.md |
| O7 | Mixed known and unknown references, multiple fallback candidates, empty `stores_cited` | The generator never produces these in the official 600, except as clear no_agreement cases (unknown reference only) |
| O8 | A week that straddles two months, for KPI attribution | Not used by any finding. Spec 02 keeps `month_days` per week, and a week is "promo" if any of its days falls inside the dates |

## Acceptance summary
Spec 01 is done when, for seeds 1, 2 and 3:
- `make data` succeeds in under 10 minutes
- `validate.py` passes every check in full mode and in binding-only mode
- the robustness fixtures exist with their expected outcomes
- `SCHEMA.md` is drafted
- `make check` is green
