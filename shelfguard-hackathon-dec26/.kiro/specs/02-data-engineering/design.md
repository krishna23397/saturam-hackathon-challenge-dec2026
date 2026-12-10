# 02 Data engineering: design

## Decisions
| ID | Decision | Why | Trade-off |
|---|---|---|---|
| D2-1 | **Small, deliberate contract extension** to the stand-in `DataStore`: (a) a `"raw"` layer that is write-once per table; (b) `table_columns(name)` that returns the header; (c) reads decode `utf-8-sig`, so a BOM is tolerated; (d) `tables(layer)` lists the tables built in a layer | H §7 requires raw, clean and KPI layers. Lineage and header checks need the header even for empty tables. Judge data may carry a BOM | Touches the frozen contract. Recorded here. Task 7.3 maps these four calls when the real starter arrives |
| D2-2 | **Schema-driven standardiser.** One block, `standardize_tables`, takes the table schemas as settings. The Statement 3 schema lives in `usecase/config/statement3_schema.yaml` | Reuse score: the same block cleans any CSV-based use case | The YAML must stay in sync with S p3. A test checks every binding column is present |
| D2-3 | **Lexicon-driven note reader.** `interpret_field_notes` takes its lexicon as settings, from `usecase/config/notes_lexicon.yaml` | Deterministic, explainable, offline and cheap. Multilingual terms are data, not code | Recall is limited to the lexicon. Ambiguous notes go to the agent (spec 04). Accuracy is measured (DE-R5.6) |
| D2-4 | **Exact fractions** (`numerator`, `denominator` integers) for coverage and compliance | No rounding ambiguity at the "exactly half" and "equal to threshold" boundaries | Consumers must divide. A helper `as_decimal` is provided in the KPI rows for display only |
| D2-5 | **Tables travel through the store**, and block outputs carry summaries | Keeps outputs small and typed, and matches "the data store is handed in" | Downstream blocks read store tables and validate them with their own models |
| D2-6 | **Quality issues are rows**, returned by each block and merged by `data_quality_report` | One place for the report. Each block stays single-purpose | One extra block |
| D2-7 | **The runner, not the blocks, writes report files** under `runs/<run_id>/` | Blocks never write files themselves (H §4) | Not runnable until the master runner (task 3.1). Tests call blocks directly |
| D2-8 | **Fixtures built at test time in the root `conftest.py`** (`s3_small`, `judge_style`, effective terms), together with the shared fixtures `make_ctx`, `write_csv`, `load_config` and `layer_settings`. This replaces committed files under `tests/fixtures/` and `tests/helpers.py` (amended 9 Dec) | Nothing generated is committed. BOM and CRLF fixtures cannot be altered by line-ending normalisation. One root `conftest.py` serves both `tests/` and `blocks/*/test_block.py` without imports between test folders | Fixture data lives in Python, not as browsable CSV files. Determinism is guaranteed by construction (no random values, no clock) |

## Contract extension (D2-1), exact API
```python
Layer = Literal["raw", "clean", "kpi"]
class DataStore:
    def table_columns(self, name: str) -> list[str]          # header of DATA_DIR/<name>.csv
    def put(self, layer: Layer, name: str, rows: list[dict[str, Any]]) -> None
        # raw: raises LayerWriteError if (raw, name) already exists
    def tables(self, layer: Layer) -> list[str]
    # read_table/read_document/table_columns decode with "utf-8-sig"
```
Tests: write-once raw, BOM header, empty-table header, and `_key` refusal for `table_columns`.

## Blocks and data flow
```
DATA_DIR (prescribed files only)
  │
  ├─ capture_raw ─────────────► raw.<table> (verbatim + lineage), raw.documents, raw.meta, inventory
  │
  ├─ standardize_tables ──────► clean.retailers|stores|products|deductions|visits|sales_weekly,
  │                             clean.agreement_documents, clean.run_meta, clean.quarantine, issues
  │
  ├─ interpret_field_notes ───► clean.visits_interpreted (original + effective flags + signals)
  │
  ├─ store_observations ──────► kpi.store_month_observations, kpi.weekly_sales_panel
  │
  │   [spec 03: extract_terms → resolve_amendments → clean.effective_terms]
  │
  ├─ promotion_kpis ──────────► kpi.promo_coverage, kpi.promo_store_compliance,
  │                             kpi.promo_compliance, kpi.promo_weekly_sales, kpi.promo_sales_summary
  │
  └─ data_quality_report ─────► kpi.data_quality_issues, summary (the runner writes the files)
```

### Block interfaces
All block models subclass `contract.block` bases (`extra="forbid"`). Every block returns
`BlockResult[Output]`, where `Output` includes `issues: list[QualityIssue]` and a typed summary. Each block
keeps its own copy of the small `QualityIssue` model (D2-6). Blocks do not import each other.

| Block | Input | Settings [C] | Output summary |
|---|---|---|---|
| `capture_raw` | `tables: list[str]`, `document_folders: list[str]`, `include_meta: bool` | `amendment_pattern` (regex, default `^(?P<base>.+)_amend_(?P<n>\d+)$`) | Inventory per source (present, records, columns, sha256), document counts |
| `standardize_tables` | `tables: list[str]` | `schemas: dict[str, TableSchema]`, `bool_tokens`, `list_separator`, `date_format` | Rows in and out per table, quarantined count, issue counts |
| `interpret_field_notes` | `visits_table`, `output_table` | `lexicon: NotesLexicon`, `normalize: "NFC"` | Visits read, overrides applied, ambiguous count, signals histogram |
| `store_observations` | `visits_table`, `sales_table` | none required | Store-months, weekly rows, excluded rows (non-Monday weeks) |
| `promotion_kpis` | `terms_table`, `visits_table`, `sales_table`, `deductions_table` | `baseline_weeks=8`, `post_weeks=4` | Agreement-months, overlaps found, agreements without sales |
| `data_quality_report` | `issue_tables: list[str]`, `deductions_table` | `severity_order` | Counts by severity, check and source; affected deductions |

Issue lists are also put into the store (`kpi.issues_<block>`), so `data_quality_report` merges them
without block-to-block imports.

### `TableSchema` (settings model, `standardize_tables`)
```yaml
deductions:
  primary_key: [deduction_id]
  columns:
    deduction_id:   {type: str, required: true}
    retailer_id:    {type: str, required: true, ref: retailers.retailer_id}
    invoice_id:     {type: str}
    date:           {type: date, required: true}
    period_start:   {type: date, required: true, check: month_start}
    period_end:     {type: date, required: true, check: month_end_same_month_as: period_start}
    amount:         {type: decimal, required: true, min: 0}
    stores_cited:   {type: list, ref: stores.store_id, ref_severity: warning}
    reference_text: {type: text, preserve_raw: true}
  derived: {month: {from: period_start, fn: month}}
  cross_checks: [{name: cited_store_retailer, severity: warning}]
```
Supported types: `str`, `text` (kept verbatim plus a normalised copy), `date`, `week` (Monday), `decimal`,
`int_or_decimal`, `bool3` (True / False / None), `list`. Checks: `month_start`, `month_end_same_month_as`,
`range`, `enum`, `unique_across` (cluster to retailer). The checks are generic and named in config.

### Clean row conventions
- Each typed field `x` sits beside `x_raw` when it was standardised (`text`, `bool3`, `decimal`, `date`).
  The raw value is never overwritten.
- `_source`, `_record` and `_row_sha256` carry the lineage from raw.
- Clean `deductions` also has `stores_cited_list` (order kept, de-duplicated for set use) and
  `stores_cited_raw`.

### `clean.visits_interpreted` (from `interpret_field_notes`)
All clean visit fields, plus:
`display_effective`, `price_effective`, `note_signals: list[str]`, `note_language`,
`note_matched_terms: list[str]`, `note_needs_review: bool`, `notes_contradict_display: bool`,
`notes_contradict_price: bool`.

**Override algorithm**, per visit:
1. Normalise the note (NFC, casefold, collapse whitespace).
2. Find lexicon matches per signal. A match is a phrase or regex. Negation entries ("display illa", "no
   end-cap", "காட்சி அமைக்கவில்லை") map to the negative signals. Affirmations ("display irukku", "end-cap
   ready") map to the positive ones.
3. If a negative and a positive signal for the same mechanic both match, the result is `ambiguous`, and
   nothing is overridden for that mechanic.
4. `display_effective = False if display_present is True and "negative_display" in signals else
   display_present`. `price_effective` follows the same rule for `promo_price_seen`.
5. `shelf_share_pct` and `out_of_stock` are never touched.

**Lexicon file** (`usecase/config/notes_lexicon.yaml`): it has a `version`, then entries with `signal`,
`lang`, `pattern`, `kind: phrase|regex`, and an example. Each entry is validated (it compiles, and its
example matches). A test asserts that every example matches its own signal, and that a list of positive
examples never triggers a negative signal.

### KPI tables (from `promotion_kpis`)
Input `clean.effective_terms` rows (the interface to spec 03):

`agreement_id, retailer_id, store_ids: list[str], product_ids: list[str], mechanic,
start_date: date, end_date: date, monthly_fee: Decimal, threshold_pct: Decimal,
agreed_share_pct: Decimal|None, promo_code: str|None, provenance: dict[str, str]`.

`promotion_kpis` validates this table with its own model. A malformed row produces an error issue, and
that agreement is skipped.

| Table | Key | Columns |
|---|---|---|
| `kpi.promo_coverage` | agreement_id, month | contracted_n, visited_n, visited_store_ids, coverage_num, coverage_den, in_effective_dates |
| `kpi.promo_store_compliance` | agreement_id, month, store_id | visits, successes, mechanic_empty, oos_true, oos_empty, store_complies, visit_ids, noncomplying_visit_ids |
| `kpi.promo_compliance` | agreement_id, month | visited_n, complying_n, rate_num, rate_den, threshold_pct (carried, not compared), mechanic, agreed_share_pct |
| `kpi.promo_weekly_sales` | agreement_id, week, product_id | phase, days_in_promo, units, revenue, stores_with_sales |
| `kpi.promo_sales_summary` | agreement_id | baseline_weeks_n, promo_weeks_n, baseline_avg_units, promo_avg_units, lift (Decimal or None), note: "supporting evidence only" |

Relevant months per agreement = the months inside the effective dates, plus the months of every deduction
of the same retailer. That keeps the table small and covers every deduction period that spec 04 may check.

`store_complies = successes * 2 > visits and oos_true * 2 <= visits`.

### `QualityIssue`
`issue_id = sha1(check|source|record_id|field)[:12]`, plus `severity`, `check`, `source`, `record_id`,
`field`, `raw_value`, `message`, `affected_deduction_ids`, `status="open"`.

Severity guide:
- `error`: the value is unusable, or a binding format is broken (bad date, bad period, missing column,
  orphan amendment, store in two agreements in the same month)
- `warning`: kept as-is but suspicious (unknown cited store, cited store of another retailer, event after
  `as_of_date`)
- `info`: standardised or ignored (case-normalised boolean, extra column, BOM, no sales observed)

### Quarantine
`clean.quarantine` rows: `table`, `record` (raw row), `_record`, `reason` (`empty_primary_key` or
`duplicate_primary_key`) and `kept_record` (the `_record` of the first occurrence). Only key defects are
quarantined. Business duplicates are untouched.

## Error handling
- A missing table or folder produces an error issue. The block returns with `complete=False` in its
  summary, and the run continues (H §5.3).
- No block raises on bad data. They raise only on programming or contract misuse (for example a second
  raw write).

## Testing
| Area | Key cases |
|---|---|
| Contract extension | raw write-once; BOM and CRLF header; empty-table header; `_key` refused |
| `capture_raw` | verbatim strings kept (Tamil note, trailing spaces, empty cells); ragged row; missing table gives an issue and the run continues; amendment pattern parsing; extra column inventory |
| `standardize_tables` | each type and each check; empty → None; `yes` → None + error; `TRUE` → True + info; period not month-aligned is kept with an error; business duplicate deductions both kept; same `deduction_id` twice → second quarantined; unknown cited store is a warning and kept; cluster across retailers is an error; record accounting |
| `interpret_field_notes` | each lexicon example; true → false override; false stays false; None stays None; shelf share and stock untouched; ambiguous gives no override plus review; Tamil, mixed and broken-English negatives; positive Tamil ("display irukku") never negative; raw checkbox preserved |
| `store_observations` | counts per store-month; non-Monday week excluded with an issue; `month_days` split for a week straddling two months |
| `promotion_kpis` | coverage exactly half (stored as a fraction); mechanic success exactly half → store fails; oos exactly half → store passes; shelf share equal to agreed counts as success; empty value is not a success; visits outside the month ignored; overlap detection; two agreements on disjoint stores; phases and `days_in_promo`; lift None without a baseline; threshold never compared |
| `data_quality_report` | merge and de-duplicate issues; affected-deduction derivation; counts |
| Integration | Statement 3 fixture and judge-style fixture (different ids, extra column, BOM): every layer built, accounting holds, no `_key` access, the dry-run record lists reads and store writes only |
