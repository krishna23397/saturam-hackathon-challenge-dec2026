---
inclusion: always
---

# Binding business rules (Statement 3)

These rules bind both the generator and the system. They come from the statement page, nearly word for
word. Do not paraphrase them into something weaker. Items marked **[OPEN]** are not fixed by the
statement. Agree them in `data/SCHEMA.md` with the other team and get mentor sign-off. Never guess them
alone (handbook 5.2).

## 1. Money, fees and periods
- Money is in **INR**. An agreement states a **monthly** fee.
- Agreement dates, and amended dates, start on the **1st** of a month and end on the **last day** of a
  month.
- Each deduction covers **one calendar month**: `period_start` is the 1st and `period_end` is the last day
  of that month. A period is therefore always entirely inside or entirely outside an agreement's dates.
- [OPEN] The rounding of `disputable_amount`. The judges accept a value within 1%, but the stored precision
  must be agreed in SCHEMA.md.

## 2. Amendments
- An amendment replaces the terms it states (dates, stores, fee or threshold) for **every period** of the
  agreement.
- Where several amendments change the same term, the **highest-numbered amendment wins**, term by term.
- Files are named `agreements/<agreement_id>.md` and `agreements/<agreement_id>_amend_<n>.md`.
- Effective terms = base terms, then amendment terms applied in ascending `n`, one term at a time.
- Keep **provenance** for each effective term (which file set it). Evidence for outside_dates, wrong_stores
  and over_fee must cite the file whose term decides.

## 3. Matching deductions to agreements
1. A deduction matches **every** agreement its `reference_text` names, by agreement id or promo code.
2. When it names none, it matches the agreement **of the same retailer** whose stores include **every**
   cited store and whose dates, **as amended**, contain the period.
3. It has **no agreement** when it names an id or promo code found in no agreement of its retailer, or when
   it names nothing and fits no agreement.
- Planted no_agreement deductions also fit no agreement by retailer, stores and dates.
- Planted duplicate, outside-dates, wrong-stores and two-promotion deductions always **name** their
  agreements, so they can still be matched.
- An agreement's stores, and every deduction matched to it, belong to its retailer.
- An agreement's stores are given as a list or as a **cluster**. A cluster expands to every store in
  `stores.csv` with that cluster. Cluster values are unique across retailers.
- [OPEN] A reference that names one valid id and one unknown id: does it match the valid one, or count as
  no agreement?
- [OPEN] A reference that names nothing and fits two or more agreements. A tie-break is needed, or the case
  goes to the analyst.
- [OPEN] The text normalisation used to detect ids and codes (case, separators, spaces).

## 4. Finding rules: precedence (first rule that applies decides)
| # | Rule | Condition | finding | reason | disputable_amount | route |
|---|------|-----------|---------|--------|-------------------|-------|
| 1 | No agreement | no agreement matches | no_agreement | "" | 0 | analyst |
| 2 | Duplicate | repeats an earlier deduction with the **same set of matched agreements** and the **same period** | invalid | duplicate | full amount | by limits |
| 3 | Outside dates | period outside the agreement's dates, as amended | invalid | outside_dates | full amount | by limits |
| 4 | Wrong stores | cites stores not in the agreement (as amended) | invalid | wrong_stores | full amount | by limits |
| 5 | Insufficient evidence | **fewer than half** the agreement's stores visited during the period | insufficient_evidence | "" | 0 | analyst |
| 6 | Below compliance | period compliance_rate **below** the agreed threshold | invalid | below_compliance | full amount | by limits |
| 7 | Over fee | amount **more than** the monthly fee | partial | over_fee | amount minus fee | by limits |
| - | none applies | | valid | "" | 0 | none |

- "Earlier" means an earlier `date`, then a lower `deduction_id`. Ids are zero-padded, so text order is
  number order. The later one is the duplicate. The earlier one is judged by the rules as normal.
- Worked example (PRD §6.2): fee 100000, deduction 140000, threshold 80%, measured rate 60% with enough
  visits. Rule 6 wins, so the disputable amount is the **full 140000**, not 40000. Never cap a full-amount
  dispute at the fee.
- Comparisons are strict as written. Exactly half of the stores visited is **not** "fewer than half". A
  rate equal to the threshold is **not** below it. An amount equal to the fee is **not** over it.
- [OPEN] Whether the threshold is compared as a percentage (rate × 100 against threshold %) and with what
  precision. Agree it in SCHEMA.md.

## 5. Compliance (per deduction period)
- Only visits **in that month** to **the agreement's stores** count.
- visited stores = the agreement's stores with at least one visit in the month.
- A store **complies** only if **more than half** of its visits show the agreed mechanic **and no more than
  half** show `out_of_stock`. Exactly half is not more than half.
- Showing the mechanic means:
  - display: `display_present` is true
  - shelf_placement: `shelf_share_pct` is at or above the agreed share
  - price_cut: `promo_price_seen` is true
- An **empty** value does not show the mechanic.
- **Notes override, one way only.** When `rep_notes` say the display or price was not there (for example
  "no end-cap set up", "regular price on shelf"), the notes win, so a true checkbox becomes false. Notes
  never turn false into true. Shelf share is **never** overridden by notes.
- `compliance_rate` = complying stores ÷ visited stores.
- **Sales lift is supporting evidence only. It never decides a finding.**
- **Decided (user, 9 Dec):** `out_of_stock` is always a boolean (`true`/`false`). Our generator never
  leaves it empty. If another team's data has an empty value, it is a data-quality error, stays None, and
  is not counted as out of stock. Confirm with the other team in SCHEMA.md.

## 6. Two agreements on one deduction (`two_promotions`)
- The fee is the **sum** of their monthly fees.
- Cited stores are checked against their stores **combined** (rule 4).
- Dates, evidence and compliance are checked **for each** agreement (rules 3, 5 and 6). The first rule that
  fails for **either** agreement decides the finding.
- Two agreements never cover the same store in the same month, so every visit belongs to at most one
  agreement.

## 7. Routing and limits [MANDATORY, no approval step]
- `auto_filed` **only if** the finding is invalid or partial **and** `disputable_amount ≤
  auto_file_limit_inr`. The limit comes from `meta.json` params (value 200000, written 2,00,000 in INR) and
  must be passed in as a setting.
- `analyst`: no_agreement, insufficient_evidence, anything over the limit, or any case the system could not
  decide. This includes an agent failure, a timeout, a budget cap or a failed evidence check.
- `none`: valid.
- [PROPOSED] A guard in code: a record is auto-filed only when its evidence passes the evidence check in
  `security.md`. Otherwise it goes to the analyst with that reason.
- In `make eval` and `make demo` (dry run), route is what **would** happen. Nothing is written to the
  outbox.

## 7a. Data rules for the logic layer (H §5, S p2–4)
Full list: `.kiro/specs/02-data-engineering/data-rules-conformance.md`.
- Ids stay **strings**, never numbers. Compare ids as text: zero-padded text order is number order.
- Citations use ids **verbatim from the file**. For a table with no single id column, the id is the key
  columns joined with `|` (`sales_weekly`: `week|store_id|product_id`). An agreement id is the file name
  without `.md`.
- Amendment numbers are integers: `_amend_10` comes after `_amend_9`.
- An empty cell means no value. It is never False, never 0, and never filled or imputed.
- Raw values are never overwritten. Derived values sit beside them, including effective checkboxes next to
  the original ones.
- Data layers compute inputs only: no threshold comparisons, no half-coverage tests, no findings and no
  routes.
- Only DATA_DIR files are read: never `_key/`, never our raw source folder.

## 8. Output record (results.json, record type `deductions`, all 600)
`deduction_id, agreement_ids (list, empty for no_agreement), finding, reason, disputable_amount, route,
evidence`. Each evidence item is `{"source", "id", "quote"}`, where source is one of `deductions`,
`visits`, `stores` or `agreements`. For agreements, the id is the file name without `.md` (A001,
A001_amend_1).
