# Statement 3 data layout (SCHEMA.md)

**Status: DRAFT, pending agreement with the other Statement 3 team and mentor sign-off** (handbook 5.2).

This file is meant to be identical in both repos. It records only the layout and the conventions the
statement leaves open. It never contains generated data, answer keys or seeds.

Items marked **[agreed]** are fixed by the statement or handbook and cannot change. Items marked
**[proposed]** are our defaults until both teams and the mentor agree.

## 1. Files and format [agreed: H 5.1, S p3]
- `DATA_DIR/<table>.csv`: UTF-8, header row, comma-separated.
- Dates are `YYYY-MM-DD`. Weeks are the Monday's date. Months are `YYYY-MM`.
- Lists inside a cell are pipe-separated (`a|b|c`).
- Booleans are `true` or `false`. An empty cell means no value.
- Documents: `DATA_DIR/agreements/<agreement_id>.md`, and amendments `<agreement_id>_amend_<n>.md` with
  n = 1, 2, …
- `DATA_DIR/meta.json` = `{"statement": 3, "seed": n, "as_of_date": "YYYY-MM-DD", "params":
  {"auto_file_limit_inr": 200000}}`.
- `DATA_DIR/_key/answer_key.json` is read by the scorer only.

## 2. Binding columns, in this order [agreed: S p3]
| File | Minimum size | Columns |
|---|---|---|
| `retailers.csv` | 8 | retailer_id, name |
| `stores.csv` | 400 | store_id, retailer_id, region, cluster |
| `products.csv` | 150 | product_id, brand, category, list_price |
| `agreements/*.md` | 120 + amendments | text stating retailer, stores (list or cluster), products, mechanic, start and end dates, monthly fee, compliance threshold %, agreed shelf share % where relevant, promo code |
| `deductions.csv` | 600 | deduction_id, retailer_id, invoice_id, date, period_start, period_end, amount, stores_cited, reference_text |
| `visits.csv` | ≥ 3,000 | visit_id, store_id, date, display_present, shelf_share_pct, promo_price_seen, out_of_stock, rep_notes |
| `sales_weekly.csv` | store × product × week | week, store_id, product_id, units, price |

**Extra columns:** none planned by us [proposed]. A system may rely only on the binding columns above
and on extras listed here.

## 3. Value lists and ranges [agreed: S p2–3]
- `mechanic` ∈ {`display`, `shelf_placement`, `price_cut`}.
- `shelf_share_pct` and the agreed share: numbers from 0 to 100.
- A `cluster` value is unique across retailers and belongs to its retailer.
- Agreement and amended dates start on the 1st of a month and end on its last day.
- A deduction covers one calendar month: `period_start` is the 1st, `period_end` the last day.
- Two agreements never cover the same store in the same month.
- At least 30% of `reference_text` values carry no promo code.

## 4. Conventions the statement leaves open [proposed]
| # | Topic | Proposal |
|---|---|---|
| P1 | Id formats | `R001` retailers, `S0001` stores, `P0001` products, `A001` agreements, `D0001` deductions, `V00001` visits, `INV-<retailer>-<6 digits>` invoices. Zero-padded, so text order is number order. Ids never contain spaces |
| P2 | Promo code format | `NV-<retailer_id>-<yy>-<4 digits>`, for example `NV-R001-26-0001` |
| P3 | **Reference grammar**: when does a `reference_text` *name* an agreement? | Split the text into tokens on every non-letter, non-digit character. Upper-case them. A reference names a known agreement id or promo code when the code with only its letters and digits (for example `NVR001260001`) equals one token, or several consecutive tokens joined. So `NV-R001-26-0001`, `nv r001 26 0001` and `NVR001260001` all name it. A one-character typo never matches |
| P4 | When does a reference name an **unknown** code? | A token run that looks like an id or code but is not one of the retailer's agreements. "Looks like" means it fully matches `^A\d{3,}$` (agreement id) or `^NV[A-Z]\d{3}\d{2}\d{4}$` (promo code) after compaction. The deduction then has no agreement (S p2). A look-alike run that overlaps a run naming a known code is ignored, so `A001 2026-08` names A001 and not an unknown `A0012026` |
| P5 | Mixed known and unknown references in one deduction | Never generated. If found, the case goes to the analyst |
| P6 | A reference naming nothing that fits two or more agreements | Cannot happen while P1–P4 and "one store-month, one agreement" hold. If found, the case goes to the analyst |
| P7 | Empty `stores_cited` | Never generated |
| P8 | `out_of_stock` | Always `true` or `false`, never empty. An empty value is a data defect and is not counted as out of stock |
| P9 | Other booleans (`display_present`, `promo_price_seen`) and `shelf_share_pct` | May be empty, meaning "not observed". Empty never shows the mechanic |
| P10 | Money | INR, whole rupees by default, at most 2 decimals, no thousands separators |
| P11 | Threshold comparison | Exact arithmetic: below threshold means `complying × 100 < threshold × visited`. Equal passes |
| P12 | Weekly `price` | Units-weighted average transaction price of the week. Shelf price when units are 0 |
| P13 | Sales grain | The products each store carries (about 15 to 25), every Monday week from at least 8 weeks before the first promotion to `as_of_date`. Not a full cross product |
| P14 | Notes language | English, Tamil (Unicode), mixed Tamil-English (romanised) and broken English. **To agree:** may non-English notes be decisive (change a finding)? |
| P15 | Chronology | Agreements are signed before they start. Deduction `date` is after `period_end` (5 to 60 days) and on or before `as_of_date`. All dates are on or before `as_of_date` |
| P16 | Week-to-month attribution (display KPIs only) | A week is "in the promotion" if any of its days is inside the dates. Never used by a finding |

## 4a. How our agreement documents are written [proposed]
Documents vary in layout (letter, numbered clauses, table), wording and term order. These forms are
used, so a parser on either side knows what to expect:
- **Dates:** `1 August 2026`, `1st Aug 2026`, `2026-08-01`, `01/08/2026` (always **day first**),
  `August 1, 2026`, or whole months (`August 2026`, `Aug 2026` to `Oct 2026`, meaning the 1st of the first
  month to the last day of the last).
- **Money:** `INR 1,25,000`, `Rs. 125000`, `₹1,25,000` (Indian digit grouping) or `₹1.25 lakh`
  (1 lakh = 1,00,000). Paise as `.50`. The monthly fee is the only amount in a document.
- **Percentages:** `75%`, `75 per cent`, `75 percent`. The agreed shelf share sits on a line naming shelf
  share, share of shelf or facings; the threshold on a line naming compliance or threshold.
- **Stores:** a list of store ids, or `cluster <value>` (for example `cluster R001-BLR-East`).
- **Signed and issued dates** sit on a line with signed, dated, issue(d) or signature. Every other date is
  the promotion period.
- **Amendments** have a title with `Amendment <n>` (or `Amendment No. <n>`) and the agreement id, and state
  only the changed terms: dates (start and end together), stores, fee or threshold.

## 5. Answer key [agreed: S p3, H 5.3]
Record type `deductions`, all 600 records: `deduction_id`, `agreement_ids` (a list, empty for
no_agreement), `finding` (valid, invalid, partial, no_agreement, insufficient_evidence), `reason`
(below_compliance, outside_dates, wrong_stores, duplicate, over_fee, or ""), `disputable_amount`, `tags`
(any of duplicate, two_promotions, missing_visits, notes_contradict, amended). For valid, no_agreement and
insufficient_evidence, `reason` is "" and `disputable_amount` is 0.

## 6. Sign-off
| Team | Name | Date | Agreed items |
|---|---|---|---|
| ShelfGuard (us) | | | |
| Other Statement 3 team | | | |
| Mentor | | | |
