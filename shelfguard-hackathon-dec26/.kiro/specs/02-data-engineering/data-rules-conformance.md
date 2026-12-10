# Data-rules conformance: logic layer (specs 02 to 04)

Every data rule in the handbook (H §5) and in Statement 3 (S pp. 2–4) that the logic layer touches is
listed here. Each row gives:
- where the rule is enforced
- the test that proves it
- whether this audit (9 Dec) found a gap

Sources: `docs/shelfguard/Gradient_Handbook (1).pdf` and `docs/shelfguard/Statement_3_CPG.pdf`. These are
the same files as `Downloads/Gradient_Handbook (1).pdf` and `Downloads/Statement_3_CPG.pdf`, and their
text was reviewed from the copies attached in chat.

Status:
- **OK**: already in spec 02.
- **FIXED**: a gap found by this audit, now added to the spec.
- **→03 / →04**: enforced in a later spec, listed so it is not lost.

Test ids refer to `tests/test_data_rules_conformance.py` (task 2.14) unless a block test is named.

## A. Data folder format (H §5.1)
| ID | Rule | Enforced in | Test | Status |
|---|---|---|---|---|
| A1 | Tables are `DATA_DIR/<table>.csv`, UTF-8, header row, comma-separated | `DataStore.read_table` (utf-8-sig), `capture_raw` inventory | `test_contract_store_extension::test_bom_and_crlf_are_tolerated`, `A1_header_required` | OK |
| A2 | Dates `YYYY-MM-DD`. Weeks are the Monday's date. Months `YYYY-MM` | `standardize_tables` types `date` and `week`, derived `month` | `A2_date_formats`, `A2_non_monday_week_flagged` | OK |
| A3 | Lists in a cell are pipe-separated | `standardize_tables` type `list` (split on `\|`, strip each element, keep raw) | `A3_stores_cited_split` | FIXED (element whitespace gives a warning, and the raw value is kept) |
| A4 | Booleans are `true` or `false`. An empty cell means no value | type `bool3`. Empty stays None, never False | `A4_empty_is_none`, `A4_never_false` | OK |
| A5 | `out_of_stock` is always boolean (user decision, 9 Dec) | an empty value gives an error issue and None; only True is counted | `A5_oos_empty_error_not_counted` | OK |
| A6 | Documents are `DATA_DIR/agreements/*.md`. Amendments are `<id>_amend_<n>.md` | `capture_raw` (`amendment_pattern`) | `capture_raw` tests | OK |
| A7 | Amendment order is **numeric**: `_amend_10` beats `_amend_9` | `capture_raw` stores `amend_no` as int. `resolve_amendments` sorts numerically | `A7_numeric_amend_order` | FIXED (lexicographic sorting would be wrong) |
| A8 | `meta.json` holds `statement`, `seed`, `as_of_date` and `params`. The system may read it | `standardize_tables` → `clean.run_meta` | `A8_meta_typed` | OK |
| A9 | The system never reads `_key/`, and the data store refuses it | `DataStore._resolve` (all readers, including `table_columns`) | `test_contract_store::test_refuses_answer_key`, `test_header_reader_refuses_answer_key` | OK |
| A10 | Only prescribed files are read, never our raw source-system folder (it sits outside DATA_DIR) | store root = DATA_DIR. The integration test checks the access log | `A10_access_log_binding_only` | OK |

## B. Evidence and ids (H §5.3, S p4)
| ID | Rule | Enforced in | Test | Status |
|---|---|---|---|---|
| B1 | A citation counts only if its **id exists in the data** | every raw and clean row carries `_evidence_source` (the exact table name) and `_evidence_id`, the primary-key value **verbatim** from the file | `B1_evidence_id_verbatim` | FIXED (we stripped ids, and a stripped id might not exist in the file) |
| B2 | For a table with no single id column, the id is its key columns joined with `\|` (for example `2026-11-02\|S01\|P007`) | `sales_weekly` `_evidence_id` = `week\|store_id\|product_id`, from verbatim values | `B2_sales_composite_id` | FIXED |
| B3 | Evidence sources are `deductions`, `visits`, `stores` or `agreements`. An agreement id is the file name without `.md` (`A001`, `A001_amend_1`) | `capture_raw` `doc_id`. KPI rows keep the visit ids, store ids and doc ids needed for citations | `B3_doc_id_from_filename` | OK |
| B4 | Quotes are exact source text, or null | clean keeps `*_raw` verbatim text (notes, reference text, agreement text) | `B4_quote_text_verbatim` | OK |
| B5 | below_compliance evidence cites ≥ 1 visit in the period to a non-complying store | `kpi.promo_store_compliance.noncomplying_visit_ids` | `promotion_kpis` tests | OK (→04 uses it) |
| B6 | Ids are zero-padded, so text order is number order. Ids are compared as strings | ids are never converted to int. Duplicate ordering is by (date, id string) | `B6_ids_stay_strings` | FIXED (stated explicitly) |
| B7 | A raw id differs from its stripped form (stray whitespace) | joins use the stripped form, citations use the verbatim form, and a warning issue is raised | `B7_whitespace_id_warning` | FIXED |

## C. Matching inputs (S p2)
| ID | Rule | Enforced in | Status |
|---|---|---|---|
| C1 | Match by agreement id or promo code named in `reference_text`, within the retailer | `match_records` (→04). Clean keeps `reference_text_raw` verbatim | →04 |
| C2 | Fallback: same retailer, stores ⊇ cited stores, amended dates contain the period | needs `clean.effective_terms` (→03) and `stores_cited_list` (02) | →03/→04 |
| C3 | An agreement's stores (list **or cluster**), and the deductions matched to it, belong to its retailer | clean checks cluster ownership and uniqueness. Cluster expansion →03 | OK / →03 |
| C4 | A cluster value is unique across retailers | `standardize_tables` check `unique_across` gives an error | OK |

## D. Periods, fees and amendments (S p2)
| ID | Rule | Enforced in | Status |
|---|---|---|---|
| D1 | A deduction covers one calendar month: `period_start` the 1st, `period_end` the last day | `standardize_tables` checks `month_start` and `month_end_same_month_as`. A violation is an error issue, and the record is kept | OK |
| D2 | Agreement and amended dates run from the 1st to the last day of a month | term checks →03 (`extract_terms`) | →03 |
| D3 | An amendment replaces the terms it states for every period. Several amendments on one term: the highest number wins | →03 (`resolve_amendments`), using A7 numeric order | →03 |
| D4 | The fee is monthly. Money is INR. Amounts are exact | `decimal` type. Never float | OK |

## E. Compliance inputs (S p2)
| ID | Rule | Enforced in | Test | Status |
|---|---|---|---|---|
| E1 | Only visits in that month, to that agreement's (amended) stores, count | `promotion_kpis` filters by `visit.month == month` and `store ∈ effective stores` | `E1_month_and_store_filter` | OK |
| E2 | Insufficient evidence means fewer than half of the agreement's stores visited (the denominator is the contracted stores) | `promo_coverage` as an exact fraction (visited ÷ contracted). **No comparison here** | `E2_coverage_fraction_exact` | OK (→04 compares) |
| E3 | A store complies when more than half of its visits show the mechanic **and** no more than half show out of stock. Exactly half is not more than half | `store_complies = 2*succ > n and 2*oos <= n` | `E3_exact_half_boundaries` | OK |
| E4 | Showing the mechanic: `display_present` (display), `shelf_share_pct` ≥ agreed (shelf_placement), `promo_price_seen` (price_cut). An empty value does not show it | `promotion_kpis` uses the effective flags. Empty counts as no success | `E4_mechanics`, `E4_empty_not_shown` | OK |
| E5 | Notes win over the checkbox one way only (true → false). Shelf share is never overridden | `interpret_field_notes`. Raw checkboxes are preserved | `E5_one_way_override`, `E5_shelf_share_untouched` | OK |
| E6 | The statement's own note examples ("no end-cap set up", "regular price on shelf") must be detected as negative | lexicon entries plus a test | `E6_statement_examples` | FIXED |
| E7 | compliance_rate = complying stores ÷ visited stores | `promo_compliance` as an exact fraction. The threshold is carried, never compared | `E7_rate_fraction` | OK (→04 compares) |
| E8 | Two agreements never cover the same store in the same month. Every visit belongs to at most one agreement | overlap check in `promotion_kpis` gives an error issue | `E8_overlap_reported` | OK |
| E9 | Sales lift is supporting evidence only and never decides a finding | `promo_sales_summary` note. No consumer in the finding rules (→04 test) | `E9_lift_marked_supporting` | OK |

## F. Robustness and judging (H §5.2–§6)
| ID | Rule | Enforced in | Status |
|---|---|---|---|
| F1 | Rely only on binding columns and on extras agreed in SCHEMA.md | the schema config lists binding columns only. Extras are kept in raw and ignored | OK |
| F2 | It runs on the other team's data and on fresh seeds | judge-style fixture (different ids, extra column, BOM, CRLF) | OK |
| F3 | A failing step does not zero the result: `complete: false` plus errors | blocks return `complete`, and the runner aggregates | OK (→ master 3.1) |
| F4 | All 600 deductions are output. Business duplicates are never removed | quarantine only for empty or repeated primary keys. Accounting test | OK |
| F5 | The auto-file limit comes from `meta.json` params (200000), not code | `clean.run_meta.params.auto_file_limit_inr`. The →04 setting is cross-checked, and a mismatch is an error | OK / →04 |
| F6 | No invented business rules in the data layers | review rule: no threshold, half-coverage or finding comparisons in spec 02 blocks. A grep test forbids `threshold_pct <` style comparisons in `blocks/promotion_kpis` | FIXED (test added) |
