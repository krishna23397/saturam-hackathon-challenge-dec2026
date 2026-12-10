# 03 Agreement intelligence: design

**Status:** draft, written with the requirements. Implementation follows the tasks in order.

## Decisions
| ID | Decision | Why | Trade-off |
|---|---|---|---|
| D3-1 | **Read ids from master data, not from id grammar.** `extract_terms` finds the retailer, stores, clusters and products by looking up the values present in `clean.retailers`, `clean.stores` and `clean.products` as whole tokens in the text. Promo codes come from a cue-labelled line or a configurable pattern | Works on any team's id format (`R001` or `RT-1`) without settings (principle 6). A store of another retailer is visible and reported | Product or store ids that appear in prose unrelated to the term would be picked up. Our and the judge-style templates keep ids on their own term line; quotes make it auditable |
| D3-2 | **Line-scoped term reading.** Each term is read from the line (sentence, list item or table row) that carries its cue: dates by date patterns outside signed/issued lines; money on the fee line; percentages classified by the cue on their line (share before threshold); mechanic by word family over the whole text, exactly one family | The quote for evidence is the line, which is an exact substring by construction | Prose that puts two terms on one line is still read, but the quote covers both |
| D3-3 | **Runtime parser is independent of `data/docparse.py`.** Written again inside the block, with more written forms (Western grouping, crore, `rupees` suffix, labelled bare numbers, `start date:` / `end date:` lines, literal mechanic values) | The generator's parser and the system must not share code, or our accuracy on our own data would be inflated (handbook §6 trial on the other team's data) | Two parsers to maintain. The round-trip of our 198 generated documents per seed checks they agree |
| D3-4 | **One deterministic resolver, three readers.** A strategy only produces a `Reading` (named agreement ids, unknown codes, ambiguity, quotes). `resolver.resolve(reading, deduction, retailer_terms)` applies S p2 | Binding rules exist once and cannot be bent by a score or a model (principle 1, AI-R4.5) | Strategies cannot express "I am 60% sure". Confidence is recorded only |
| D3-5 | **Look-alike unknown codes by signature.** A token run "looks like" an id or code when its *signature* (digits replaced by `9`, letters kept, upper case, separators removed) equals the signature of some known agreement id or promo code in the data, of any retailer. Extra regex patterns can be added [C] | Format-agnostic version of SCHEMA.md P4: `A999` looks like `A001`, `NVR002260001` looks like `NVR001260001`, `AG0099` looks like `AG0042`, and a date such as `2026` or an invoice id does not | A brand-new code format that no agreement uses is not recognised as a code. It then names nothing and falls back, which is the binding behaviour for "names nothing" |
| D3-6 | **Fuzzy reads only malformed runs.** Fuzzy scoring runs on token runs whose signature matches no known code, after confusable folding (`O→0`, `I/l→1`, `S→5` only between digits), with edit distance ≤ `max_edits` [C]. A run whose signature is well formed stays unknown (mentor M11 default) | A one-digit change in a well-formed code is the statement's "names an id or promo code found in no agreement": fuzzy must not turn it into a match | Fuzzy gains only on typos that break the format. That is exactly what the research comparison measures |
| D3-7 | **Model reads with a closed list.** The model gets the reference text and only the retailer's ids and codes, and must return items from that list with verbatim quotes. Validation rejects anything else, then bounded repair, then exact fallback | Untrusted output (GR06). The model can never introduce another retailer's agreement or skip the fallback test | Cost per deduction; capped and counted |
| D3-8 | **Structured output helper copied per block.** `structured.py` (ask, validate with pydantic, check quotes, repair up to `max_repairs`, record calls and cost) is copied into `extract_terms` and `match_deductions` | Blocks never import each other (H §4 rule 3), same pattern as `quality.py` (D2-6) | Two copies; a test checks they are identical |
| D3-9 | **Open conventions are flags, not rules.** `needs_analyst` plus a reason code (`mixed_known_unknown`, `fallback_ambiguous`, `empty_stores_cited`, `fuzzy_tie`, `incomplete_terms`) is added to the match row. `agreement_ids` still reports what the rules read | Spec 04 routes these to the analyst (S p4 "a case your system could not decide") without a new finding value (M4) | Spec 04 must honour the flag |

## Blocks and data flow
```
clean.agreement_documents ─┐
clean.retailers/stores/products ─┼─> extract_terms ──> clean.agreement_terms (one row per document)
                                 │                      kpi.issues_extract_terms
clean.agreement_terms + clean.stores ─> resolve_amendments ──> clean.effective_terms (spec 02 interface)
                                                                kpi.issues_resolve_amendments
clean.deductions + clean.effective_terms ─> match_deductions(strategy) ──> clean.deduction_matches
                                                                           kpi.match_<strategy>
                                                                           kpi.issues_match_deductions
```

### `clean.agreement_terms` row
`doc_id`, `kind` (`base` | `amendment`), `base_id`, `amend_no`, `method` (`rules` | `model` |
`model_fallback`), `terms`: a map from term name to `{value, quote, start, end}` for the terms read, and
`missing` (mandatory base terms that could not be read). Term names: `retailer_id`, `store_ids`,
`cluster`, `product_ids`, `mechanic`, `start_date`, `end_date`, `monthly_fee`, `threshold_pct`,
`agreed_share_pct`, `promo_code`, `signed_date` / `issued_date`. Values are JSON-safe strings (dates ISO,
money and percentages as decimal strings).

### `clean.effective_terms` row
The spec 02 interface (`agreement_id`, `retailer_id`, `store_ids`, `product_ids`, `mechanic`,
`start_date`, `end_date`, `monthly_fee`, `threshold_pct`, `agreed_share_pct`, `promo_code`, `provenance`)
plus `cluster`, `base_start_date`, `base_end_date`, `base_store_ids`, `amendments` (integers),
`evidence` (term → `{doc_id, quote}`), `incomplete` (missing mandatory terms). Agreements with missing
mandatory terms are still written, with the missing fields empty, so matching by id still works (M13)
and spec 04 can route them.

### `clean.deduction_matches` row
`deduction_id`, `retailer_id`, `strategy`, `agreement_ids` (sorted), `basis` (`named` | `fallback` |
`none`), `named`, `unknown`, `needs_analyst` (bool), `reasons` (list), `evidence` (list of
`{source, id, quote}`: the deduction row, and each matched agreement file; for a fallback, the files that
set the stores and dates), `reader` (`exact` | `fuzzy` | `model` | `exact_fallback`), `confidence`
(model only, recorded never used).

## Resolver (pure)
1. Candidates = effective terms of the deduction's retailer.
2. If `reading.named` and `reading.unknown`: agreement_ids = named, basis named, needs_analyst
   (`mixed_known_unknown`, M1).
3. Else if named: agreement_ids = named, basis named.
4. Else if unknown: agreement_ids = [], basis none.
5. Else (names nothing): fits = candidates whose stores ⊇ cited and whose dates contain the period.
   One fit → basis fallback. None → basis none. Two or more → agreement_ids = [], needs_analyst
   (`fallback_ambiguous`, M2).
6. `reading.ambiguous` (fuzzy tie) adds needs_analyst (`fuzzy_tie`). An empty `stores_cited` adds
   needs_analyst (`empty_stores_cited`, M3). A matched agreement with `incomplete` terms adds
   needs_analyst (`incomplete_terms`, M13).
7. The resolver re-checks every reading: named ids not among the retailer's candidates are dropped and
   counted (`reader_violation`), so a buggy reader cannot break AI-R3.

## Strategy details
- **exact:** token runs (all consecutive runs of `[A-Za-z0-9]+`, upper case, joined) equal to a compact
  candidate code → named. Runs with a known signature (D3-5) or matching an extra pattern, not
  overlapping a named span, not a candidate code → unknown.
- **fuzzy:** exact first. Then for runs with no known signature, of length within ±2 of a candidate code:
  fold confusables, compute Levenshtein distance to every candidate code; keep the best within
  `max_edits` and `min_similarity`. A tie between two agreements → ambiguous. Results are added to the
  exact reading, and are recorded with their score.
- **model:** one call per deduction with `schema` = `{named: [{code, quote}], unknown: [{code, quote}],
  names_nothing: bool, confidence: number}`. Validation: every named code is in the retailer list
  (mapped to its agreement id), every quote is a substring of the reference text, `names_nothing` agrees
  with empty lists. Repair up to `max_repairs` with the error list. Cap `max_calls` per run; beyond it, or
  on `ModelError`, the exact reader is used and `reader = exact_fallback` is recorded.

## Extraction details (rules path)
- Lines: the text is split into lines; table rows `| a | b |` become `a: b`; list markers are stripped
  for reading but the quote keeps the original line.
- Signed/issued lines: cue words `signed`, `dated`, `issue`, `issued`, `signature`, `executed`.
- Dates: ISO; `dd/mm/yyyy` and `dd-mm-yyyy` (day first, SCHEMA.md 4a); `d Month yyyy` with ordinals;
  `Month d, yyyy`; whole months `Month yyyy`; labelled `start`/`from`/`commencing` and `end`/`until`/
  `to`/`expiry` lines.
- Money: `INR`, `Rs`, `Rs.`, `₹`, `rupees` suffix; grouping `1,25,000` or `125,000`; `lakh`, `lac`,
  `crore`, `cr`; a bare number on a line whose cue is `fee` / `consideration` / `payment`.
- Percentages: `%`, `per cent`, `percent`, `pct`; a bare number on a threshold or share line.
- Mechanic families [C]: display (display, end-cap, endcap, gondola, floor stack), shelf_placement (shelf
  placement, shelf share, share of shelf, facings, planogram), price_cut (price cut, promotional price,
  price reduction, TPR, discount), plus the literal values.
- Promo code: the token after a `promo code` / `promotion code` / `reference code` / `claim code` cue, or
  a configured pattern [C].

## Testing plan
- Unit tests per block, plus `tests/test_agreement_intelligence.py`:
  - our generated seed 1: every document extracted with no missing term, effective terms equal the
    oracle's, and the exact strategy equals the answer key's `agreement_ids` on all 600
  - unseen templates written by hand (prose, judge ids, Western grouping, crore, labelled start/end)
  - the AI-R6.3 lists, `FakeModel` scripts for every model path
  - golden matching cases from `tests/golden_rules.json`
  - binding guards: a deliberately wrong reader output is corrected by the resolver
- The research measurement (`research/matching.py`) is pure and reads an answer key passed in by eval.
