---
inclusion: fileMatch
fileMatchPattern: "data/**"
---

# Synthetic data generation

Bronze, Silver and Gold are our names for the handbook's **raw, clean and KPI** layers. Use the handbook
terms in deliverables.

Detailed requirements: `.kiro/specs/01-data-foundation/requirements.md`.

## Two entry paths [MANDATORY outcome, PROPOSED design]
- **A (our generator):** simulate six source systems, then export the prescribed files into DATA_DIR.
- **B (judges and the other team):** the system reads the prescribed files only. It must never need our
  raw source events, our tags or any extras not agreed in SCHEMA.md.

## Six simulated source systems [PROPOSED, PRD §4.1]
| System | Raw events (outside DATA_DIR) | Binding export |
|---|---|---|
| MDM | Retailer, store and product snapshots | `retailers.csv`, `stores.csv`, `products.csv` |
| TPM | Structured authoring terms, signing events, amendment events | `agreements/*.md` |
| ERP / retailer finance | Invoices, short-payment events, claim lines | `deductions.csv` |
| Field visit app | Form submissions: answers, "not observed", notes, observed and ingest times | `visits.csv` |
| Retail POS | Daily transaction lines | `sales_weekly.csv` (Monday-week aggregate) |
| Dispute management | Investigation and settlement events, **derived after the fact. Truth-bearing, never input** | none |

## Notes languages [PROPOSED, interoperability is OPEN]
Representative `rep_notes` are written in English, Tamil (Unicode), mixed Tamil-English (romanised) and
broken English. Categories: positive, negative display, negative price, stock, unrelated and ambiguous.
Which languages may appear in **decisive** notes (ones that change a finding) must be agreed with the other
team in SCHEMA.md. Their system has to read our data.

## Robustness fixtures [PROPOSED, PRD §5.1]
Malformed mandatory agreement fields live only in `data/fixtures/robustness/`. They are never in the
official 600 or in `make data` output.

## Format [MANDATORY, handbook 5.1]
- `DATA_DIR/<table>.csv`: UTF-8, header row, comma-separated.
- Dates are `YYYY-MM-DD`, weeks are the **Monday's date**, months are `YYYY-MM`.
- Lists are pipe-separated (`a|b|c`). Booleans are `true`/`false`. An empty cell means no value.
- Documents go in `DATA_DIR/agreements/*.md`.
- `DATA_DIR/meta.json` = `{"statement": 3, "seed": n, "as_of_date": "YYYY-MM-DD", "params":
  {"auto_file_limit_inr": 200000}}`.
- `DATA_DIR/_key/answer_key.json` = `{"statement": 3, "seed": n, "records": {"deductions": [...]}}`.
- For a table with no single id column, the id is its key columns joined with `|`. For example
  `sales_weekly` is `week|store_id|product_id`.

## Source systems and binding columns [MANDATORY]
| Source system (proposed label) | File | Min size | Binding columns |
|---|---|---|---|
| Master data | `retailers.csv` | 8 | retailer_id, name |
| Master data | `stores.csv` | 400 | store_id, retailer_id, region, cluster |
| Product catalogue | `products.csv` | 150 | product_id, brand, category, list_price |
| Trade promotion contracts | `agreements/<id>.md` (+ `<id>_amend_<n>.md`) | 120 agreements + amendments | text stating retailer, stores (list or cluster), products, mechanic, start and end dates, monthly fee, compliance threshold %, agreed shelf share % where relevant, promo code |
| Accounts receivable / deductions | `deductions.csv` | 600 | deduction_id, retailer_id, invoice_id, date, period_start, period_end, amount, stores_cited, reference_text |
| Field execution | `visits.csv` | ≥ 3,000 | visit_id, store_id, date, display_present, shelf_share_pct, promo_price_seen, out_of_stock, rep_notes |
| Retail POS | `sales_weekly.csv` | store × product × week | week, store_id, product_id, units, price |

Extra columns are allowed. The system may rely only on binding columns and on extras written into
`data/SCHEMA.md` by both teams.

## Value rules [MANDATORY]
- The mechanic is `display`, `shelf_placement` or `price_cut`.
- `shelf_share_pct` and the agreed share are numbers from 0 to 100.
- `stores_cited` is pipe-separated store ids.
- A cluster is unique across retailers. An agreement's cluster belongs to its retailer.
- At least **30%** of `reference_text` values carry **no promo code**. Make them messy.
- Some `rep_notes` are missing.
- Agreement and amendment dates start on the 1st and end on the last day of a month. A deduction period is
  one calendar month.
- Two agreements never cover the same store in the same month.

## Planted counts [MANDATORY: exact]
Total deductions: 600.

| Group | Count | finding / reason |
|---|---|---|
| duplicate | 20 | invalid / duplicate |
| outside_dates | 20 | invalid / outside_dates |
| wrong_stores | 20 | invalid / wrong_stores |
| below_compliance | 20 | invalid / below_compliance |
| over_fee | 40 | partial / over_fee |
| no_agreement | 15 | no_agreement / "" |
| insufficient_evidence | 10 | insufficient_evidence / "" |
| valid | 455 | valid / "" |

- At least 80% of the 120 invalid and partial deductions (at least 96) have `disputable_amount ≤ 200000`.
- Tags: at least 2 each of `duplicate`, `two_promotions`, `missing_visits`, `notes_contradict` and
  `amended`. A tagged case that is also a finding counts inside its planted group. A tagged case that is
  valid is extra.
- Answer-key fields: `deduction_id, agreement_ids, finding, reason, disputable_amount, tags`. Valid,
  no_agreement and insufficient_evidence records have `reason` "" and amount 0.

## Business chronology [PROPOSED, record in SCHEMA.md if both teams agree]
1. `as_of_date` is "today". All agreements, visits, sales and deductions fall on or before it.
2. Agreements run in whole months within a window of about 12 months before `as_of_date`. Amendments are
   issued during the agreement.
3. Visits fall inside promotion months at the agreement's stores, plus background visits elsewhere.
4. Weekly sales cover the pre-promotion baseline weeks and the promotion weeks.
5. A deduction's `date` falls after its `period_end` (for example 15 to 60 days later) and on or before
   `as_of_date`. A duplicate gets a later date, or the same date with a higher id.

## Generator rules [MANDATORY, handbook 5.2 and 6]
- `make data SEED=n OUT=dir` recreates everything from the seed. No hand-edited data. **Never call a
  model** during `make data`.
- Agreement text is rendered from structured terms using the committed pool in `data/templates/`. A
  different seed must give different documents.
- Generate the **answer key by applying business-rules.md to the generated data**, not only from planting
  intent, so labels and rules cannot drift.
- [PROPOSED, PRD §4.4] Build a feasible store-month schedule before assigning claims. Generate valid cases
  first, reserve unique (agreement set, month) slots so duplicates cannot happen by accident, then plant.
  The oracle is a pure rule module, independent of the runtime matcher (spec design D-3). On any mismatch
  the generator fails with diagnostics. **Never silently relabel.**
- [PROPOSED] Plant boundary cases inside the planted or valid groups: coverage exactly half, mechanic
  exactly half, stock exactly half, rate equal to threshold, amount equal to fee, amount equal to the limit,
  and a same-date duplicate decided by the lower id.
- Self-checks the generator must run (fail loudly if any fails):
  1. Sizes are at least the minimums, and planted counts are exact.
  2. Every non-planted deduction re-evaluates to `valid` under the rules (no action needed).
  3. Every document still states the terms in the answer key: parse each rendered file back and compare it
     to its structured terms.
  4. Planted no_agreement deductions fit no agreement by retailer, stores and dates. Planted duplicate,
     outside_dates, wrong_stores and two_promotions deductions name their agreements.
  5. No store is covered by two agreements in the same month.
  6. At least 30% of references have no promo code, and at least 80% of planted invalid and partial
     amounts are within the limit.
  7. Runtime is under 10 minutes.
- Day 1 deliverable: `data/SCHEMA.md`, agreed with the other team on Statement 3 and identical in both
  repos.

## Layers [MANDATORY: raw, clean, KPI]
- **Raw (Bronze)**: the files as generated, read unchanged.
- **Clean (Silver)**: typed, validated and joined. Booleans parsed (empty means None). Cluster stores
  expanded. Effective agreement terms with provenance. Each visit mapped to its month. Rejected rows reported.
- **KPI (Gold)**: per deduction period, the visited and complying stores and `compliance_rate` per
  agreement. Weekly sales during each promotion. Sales lift against baseline (supporting only). Store visit
  coverage.
- The data store lives only for the run. `make eval` and `make demo` build clean and KPI as usual.
