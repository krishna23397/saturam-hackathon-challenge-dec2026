# 01 Data foundation: design

**Status:** approved with the requirements (9 Dec). O1 (assortment panel) and O2 (all four note
languages, switchable) are accepted at their defaults.

## Decisions
| ID | Decision | Why | Trade-off |
|---|---|---|---|
| D1-1 | **Plan first, render last.** Build the whole world as typed Python objects (master data, a store-month occupancy grid, agreements, a slot plan, a visit plan, sales), then export and render | Exact counts and boundary cases need global control. Random CSVs cannot guarantee them | More code than a row-by-row generator |
| D1-2 | **Oracle from files.** `data/oracle.py` is pure. It reads the exported CSVs plus agreements parsed by `data/docparse.py`, a pattern parser that does not share code with the renderer | The answer key cannot drift from the binding rules or from the text the judges see | The parser must cope with every template variant. The round-trip test forces this |
| D1-3 | **Reference grammar** (goes into SCHEMA.md): a reference *names* an agreement id or promo code when the code's compact form (uppercase letters and digits only) equals the compact form of some run of consecutive tokens in the reference (tokens split on non-alphanumerics) | Covers clean, spaced, hyphenated and joined forms ("NV-MB-24-0137", "nv mb 24 0137", "NVMB240137") with no fuzzy guessing. Near-miss codes (one character off) never match | The other team must agree on this, or the oracles diverge [O] |
| D1-4 | **Note categories by pool lookup.** Every rendered note comes from a committed pool entry that has a category. The oracle and validator find a note's category by exact lookup of its normalised text in the pool, not by a classifier | Ground truth for overrides is exact and independent of the runtime lexicon (spec 02) | Notes are pool phrases with small seeded variations (spacing, case, emoji or punctuation). Each variation is also in the lookup |
| D1-5 | **Ambiguous notes are never decisive.** They go only on visits whose checkbox is not True. Negative notes go on True checkboxes (contradiction) or False ones (agreement) | Keeps the answer key unarguable (DF-R6.6) | Fewer hard cases for the agent. Ambiguity is tested separately |
| D1-6 | **One store-month belongs to at most one agreement** (occupancy grid), enforced at planning time, after amendments | A binding rule (S p2). It also makes fallback matches unique automatically | Amendments that add stores must find free store-months |
| D1-7 | **`string.Template` templates** in `data/templates/agreements/*.md.tmpl`, plus YAML phrase pools. No new dependency | Simple, committed and deterministic | Less expressive than Jinja. Variants are handled by choosing among templates and phrases |
| D1-8 | **Sales are simulated weekly from 7 daily draws.** Raw daily lines are exported only for promoted store-products [C `pos_daily_raw: promoted_only`] | Daily realism where it matters. Keeps raw size reasonable (the full daily panel is about 4 million lines) | Non-promoted daily detail is not kept |
| D1-9 | **`out_of_stock` is always a boolean** (decided 9 Dec) | User decision | Other teams' data may differ. Spec 02 reports that as an error |
| D1-10 | **The oracle core is pure and typed** (`data/oracle.py`): `evaluate(agreements, deductions, visits)` over effective terms, typed deductions and visits with note flags. File loading (CSV plus `docparse`) is a thin layer added in task 1.10 | The rules are tested first and alone, with the golden file shared with spec 04's `investigate_proof` | The loading layer must map files into these types faithfully. The round-trip and validator tests cover it |
| D1-11 | **Reference grammar is configurable.** `code_patterns` (compact regexes, defaults `^A\d{3,}$` for agreement ids and `^NV[A-Z]\d{3}\d{2}\d{4}$` for promo codes) decides when a token run *looks like* an id or code. A look-alike that is unknown for the retailer means no agreement | The statement's "names an id or promo code found in no agreement of its retailer" needs a definition of "names" (D1-3) | The patterns go into SCHEMA.md for the other team. Mixed known and unknown, and ambiguous fallback, raise a convention error (O7): the generator must never produce them |
| D1-12 | **Data must pass spec 02** (DF-R19). Task 1.15 runs the spec 02 chain on seeds 1 to 3 and requires zero errors | One shared definition of clean data | Generator fixes may be needed when a spec 02 check finds a defect |
| D1-14 | **Line-based cue parser** (`data/docparse.py`). Each term sits on its own line. Ids and money are found by pattern, percentages by the cue words on their line, dates split into signed/issued versus period by cue words, and the mechanic by its own word family (exactly one). Missing, repeated-with-different-values or contradictory terms raise `ParseError` | Simple and exact for every template variant, and reusable for the robustness fixtures (malformed mandatory fields) | The phrase pools must follow the cue rules written at the top of `phrases.yaml`. The 500-case round trip enforces it |
| D1-13 | **Note pools independent of the runtime lexicon** (DF-R20). Pools live in `data/templates/notes/`. At least 20% of decisive negatives are phrasings absent from `notes_lexicon.yaml` | The lexicon is measured on text it was not built from | The measured recall may fall below target. It is then reported, not hidden |

## Module layout
```
data/
  generate.py        # CLI: --seed --out [--raw-out] [--config]; orchestrates, temp dir + atomic rename
  config.py          # GeneratorConfig (pydantic) + minimum guards; loads data/generator_config.yaml
  generator_config.yaml
  world/
    rng.py           # seeded random.Random wrapper; child streams by name (stable when code order changes)
    mdm.py           # retailers, regions, clusters, stores, brands, products, assortments
    tpm.py           # agreements, occupancy grid, amendments, effective terms, promo codes
    plan.py          # slot plan: assigns 600 deductions to groups, tags, boundary cases (the core)
    field.py         # visit plan per agreement-month + background visits; notes from pools
    pos.py           # daily-to-weekly sales with uplift, stockout dips, decline
    erp.py           # invoices, deduction dates, amounts, reference texts
    disputes.py      # optional downstream events from the answer key (default off)
  render.py          # agreement and amendment markdown from templates
  export.py          # CSV, meta.json and _key writers (deterministic formatting and sorting)
  docparse.py        # independent agreement parser (shared by oracle and validator)
  oracle.py          # pure S p2 rules over exported files → answer-key records
  validate.py        # DF-R13 checks, binding and full modes; validation.json
  fixtures.py        # make fixtures → data/fixtures/robustness/
  templates/
    agreements/*.md.tmpl, amendments/*.md.tmpl, phrases.yaml (term phrasings, number and date formats)
    notes/*.yaml     # pools per language and category
    references.yaml  # reference-text styles
    names.yaml       # fictional retailer, city, brand and product name parts + real-name blocklist
  SCHEMA.md
tests/
  golden_rules.json  # oracle boundary cases (also used by spec 04's findings block)
  test_oracle.py, test_docparse.py, test_generator.py, test_validate.py, test_fixtures.py
```

## Generation pipeline
1. **Config and RNG.** Load and validate the config. Values below the statement's minimums are rejected.
   `as_of_date` = the last day of a seeded month in 2026 (for example within Sep to Nov). The window is
   the 12 months before it [C].
2. **MDM.** 8 retailers. 400 or more stores split 30 to 70 per retailer. 3 to 6 clusters per retailer
   (`R001-BLR-East` style, unique). 5 regions. 150 or more products across NutriVale sub-brands and 8
   categories, with plausible list prices. Each store gets an assortment of 15 to 25 products.
3. **TPM agreements.** Repeat until 120 or more agreements are placed:
   - Choose a retailer and a mechanic (display, shelf_placement or price_cut, about 40/30/30).
   - Choose the stores: a whole cluster (about 35%) or an explicit list of 3 to 10 stores from one
     retailer.
   - Choose a duration of 2 to 7 months inside the window, products (1 to 4 from the assortment), a fee
     (₹25,000 to ₹2,40,000 monthly, so some disputes exceed the limit), a threshold (60 to 90%), an agreed
     share (20 to 45%, shelf_placement only), and a promo code `NV-<ret>-<yy>-<nnnn>`.
   - Place the agreement only if every (store, month) is free in the occupancy grid.
4. **Amendments.** On at least 12 agreements, covering every type at least twice and including one
   agreement with two amendments on the same term:
   - extend or shorten the dates
   - add or remove stores (cluster agreements switch to an explicit list, or change cluster)
   - change the fee
   - change the threshold

   Re-check occupancy using the **effective** terms. Amendment `issued_date` falls between the signing and
   the end date. The highest amendment number wins per term.
5. **Slot plan** (`plan.py`, the core). The slots are the (agreement set, month) pairs inside effective
   dates. Deductions are assigned in this order:
   1. **Boundary catalogue first** (DF-R11.3). Each boundary case is a recipe that reserves slots and
      sets constraints for the visit, amount and reference plans.
   2. **Planted groups** up to their exact counts: duplicate 20, outside_dates 20, wrong_stores 20,
      below_compliance 20, over_fee 40, no_agreement 15, insufficient_evidence 10, plus tag minimums
      (two_promotions ≥ 4, notes_contradict ≥ 6 with ≥ 3 decisive, missing_visits ≥ 10, amended ≥ 8).
   3. **Valid** deductions fill the rest, up to 600 total. Duplicate originals are valid unless a recipe
      says otherwise.

   The over-limit share: about 14 of the 120 invalid or partial cases get a disputable amount above
   ₹2,00,000. That leaves at least 96 within the limit; the default is 106.

   Guards:
   - Each slot is used at most once, except by the duplicate's repeat.
   - outside_dates months lie outside the **effective** dates.
   - no_agreement claims either name an unknown or retired code (with no known code named), or name
     nothing and cite stores in a month no agreement covers.
6. **Field visits** (`field.py`). For each agreement-month used by a deduction:
   - Choose the visited stores to hit the coverage target (≥ ½ for most, < ½ for insufficient evidence,
     exactly ½ for the boundary).
   - For each visited store, choose 1 to 3 visits and set mechanic and stock outcomes to hit the target
     store compliance (complies, fails on mechanic, fails on stock, or an exact-half boundary).
   - Set the overall rate against the threshold: ≥ for valid, < for below_compliance, = for the boundary.

   Notes are attached according to D1-4 and D1-5. Background visits (other stores and months, all
   ordinary) bring the total to at least 3,000. Raw form JSON: observed and ingest times, `not_observed`
   markers, rep ids.
7. **POS** (`pos.py`). Weekly, for each (store, product in assortment), from the start of the baseline
   window to `as_of_date`:
   - baseline demand × weekday factors
   - promo uplift (higher when the store-month complies, low when not)
   - stockout dips on out-of-stock visits
   - post-promotion decline
   - seeded "high sales, low compliance" cases

   Price = shelf price, or the promo price during price_cut promotions. The weekly price is the
   units-weighted average.
8. **ERP** (`erp.py`).
   - Deduction `date` = `period_end` + 5 to 60 days, capped at `as_of_date`. A duplicate's repeat comes
     later, or on the same date with a higher id (the boundary case).
   - Amounts follow the group rules.
   - `invoice_id` comes from an invoice event.
   - `reference_text` comes from `references.yaml` styles. At least 180 have no promo code. None leaks the
     answer.
   - Deduction ids are assigned **after** sorting by (date, a random tiebreak), so ids follow time.
9. **Export.**
   - CSVs are sorted by id, with fixed number formatting (money with no decimals unless fractional).
   - Agreements are rendered with a seeded template and phrase choice.
   - `meta.json` is written.
10. **Oracle.** Parse the agreements back, apply the rules, and write `_key/answer_key.json`. Compare
    against the planned intent per deduction. Any mismatch aborts with a diff.
11. **Validate.** Run `validate.py` in full mode, then atomically move the temp folder to `--out` and the
    raw folder to `--raw-out`.

## Oracle algorithm (pure, from files)
1. Effective terms: base terms, then amendments applied by ascending n, per term. Clusters are expanded
   from `stores.csv`.
2. Match (D1-3):
   - Named codes and ids within the retailer: all known → match all of them. Any unknown → no agreement
     (O7: the generator never mixes known and unknown).
   - Nothing named → the agreement whose effective stores ⊇ the cited stores and whose dates contain the
     period. Zero fits → no agreement.
3. Rules 1 to 7 in order, exactly as in `business-rules.md`. The duplicate index is sorted by (date, id),
   keyed by (frozenset of ids, period).
4. Compliance uses visits in the month at the agreement's stores. Effective display and price = the
   checkbox, except a True checkbox with a pool-category `negative_*` note becomes False. Shelf share and
   stock are never changed.
5. Amounts use `Decimal`.

## Validation design (DF-R13)
Checks are small functions `check_x(ctx) -> list[Failure]`, registered with a mode (`binding`, `full`)
and a level (M or P). `validation.json` lists each check, its status, the number of failures and up to 20
examples. Corruption tests (DF-R18.3) mutate a valid seed-1 copy, one check at a time.

## SCHEMA.md content
Binding columns and value lists, the id grammar, the reference grammar (D1-3), money format, the boolean
policy (including `out_of_stock` always boolean), the notes language policy, the sales grain and price
convention, chronology conventions, and the open items, each with a default.

## Performance budget
The sales panel (about 400 × 20 × 60 ≈ 480,000 weekly rows) dominates. The target total is under 2
minutes, measured in task 1.12.
