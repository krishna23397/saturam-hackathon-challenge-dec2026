# 04 Deduction reconciliation: requirements

**Status:** draft, written while the user is offline (10 Dec). Implemented in the same session, task by task.
Open items are recorded as mentor questions, never decided silently.
**Parent:** master spec R6 (stage 4: check the proof), R7 (stage 5: limits and routing), R13 (contract).
**Depends on:** spec 02 `clean.deductions`, `clean.visits_interpreted` (checkbox values kept, note
contradictions flagged), spec 03 `clean.effective_terms` (with provenance) and `clean.deduction_matches`.
**Feeds:** the agent (stage 4 judgement, spec 05), filing and the ledger (stages 5 and 6), `make eval`.

**Sources:** S = `Statement_3_CPG.pdf` p2 and p4 (binding), H = handbook §5–§6.
**Labels:** [M] mandatory · [P] proposed · [C] configurable engineering setting · [O] open (mentor).

## Introduction
Stage 4 applies the statement's finding rules to every deduction and decides its finding, reason and
disputable amount, with cited evidence (S p1). These rules bind the generator and the system alike (S p2),
so they are implemented as a deterministic, pure rule engine. No model takes part in any financial
calculation or can override a rule (GR08). The agent (spec 05) may only explain, gather evidence, or send a
case to the analyst.

## Principles
1. **Rules are code.** The precedence, thresholds and arithmetic are fixed in code from S p2. Settings may
   only name input fields and the filing limit from `meta.json`.
2. **Exact arithmetic.** Money is `Decimal` INR. Comparisons are exact: no floats, no rounding before a
   comparison. Rates are compared as `complying × 100 < threshold × visited`.
3. **Strict as written.** Exactly half of the stores visited is not "fewer than half". Exactly half of a
   store's visits is not "more than half". A rate equal to the threshold is not below it. An amount equal
   to the fee is not over it. A disputable amount equal to ₹2,00,000 is within the limit.
4. **Sales never decide.** Sales lift is carried as supporting evidence only.
5. **Every decision is traceable.** Each rule's check, with its numbers, is recorded in a rule trace, and
   the citations satisfy S p4 "Evidence ids".

## DR-R1 Rule precedence [M] (S p2)
Check in this order. The first rule that applies decides the finding. If none applies, the deduction is
valid.

| # | Rule | Condition | finding | reason | disputable_amount |
|---|---|---|---|---|---|
| 1 | No agreement | no agreement matches | no_agreement | "" | 0 |
| 2 | Duplicate | repeats an earlier deduction with the same set of matched agreements and the same period | invalid | duplicate | full amount |
| 3 | Outside dates | the period is outside an agreement's dates, as amended | invalid | outside_dates | full amount |
| 4 | Wrong stores | it cites stores not in the agreement (two agreements: their stores combined) | invalid | wrong_stores | full amount |
| 5 | Insufficient evidence | fewer than half of an agreement's stores were visited in the period | insufficient_evidence | "" | 0 |
| 6 | Below compliance | an agreement's compliance_rate in the period is below its threshold | invalid | below_compliance | full amount |
| 7 | Over fee | the amount is more than the monthly fee (two agreements: the sum) | partial | over_fee | amount − fee |
| – | otherwise | | valid | "" | 0 |

1. "Earlier" means an earlier `date`, then a lower `deduction_id` (text order, ids are zero-padded). The
   later one is the duplicate; the earlier one is judged by the rules as normal.
2. Rules 3, 5 and 6 are checked **for each** matched agreement; the first rule that fails for **either**
   decides. Rules 4 and 7 use the agreements **combined**.
3. Full-amount findings are never capped at the fee (S p2 worked example: fee ₹1,00,000, amount
   ₹1,40,000, below compliance → disputable ₹1,40,000).

## DR-R2 Compliance per deduction period [M] (S p2)
1. Only visits **in the deduction's month** to **the agreement's stores** count.
2. Visited stores = the agreement's stores with at least one such visit. Coverage = visited ÷ stores.
3. A store complies only if **more than half** of its visits show the agreed mechanic **and no more than
   half** show `out_of_stock`.
4. Showing the mechanic: display → `display_present` is true; shelf_placement → `shelf_share_pct` is at or
   above the agreed share; price_cut → `promo_price_seen` is true. An empty value does not show it.
5. **Notes override one way only:** when the rep's notes say the display or price was not there, a true
   checkbox becomes false. Notes never turn false into true, and shelf share is never overridden. The
   engine reads the checkbox and the note-contradiction flag from spec 02 and applies the rule itself;
   ambiguous notes are never contradictions (spec 02).
6. `compliance_rate` = complying stores ÷ visited stores, kept as an exact fraction.
7. `out_of_stock` empty (a data defect, spec 02) is not counted as out of stock.

## DR-R3 Money and amounts [M]
1. Amounts and fees are `Decimal` INR from the clean layer; no float conversion anywhere in the engine.
2. `disputable_amount` is the full amount (rules 2, 3, 4, 6), amount − fee (rule 7) or 0. The output keeps
   the exact decimal; the results writer formats it (whole rupees when integral).

## DR-R4 Routing and limits [M] (S p2 "Limits required")
1. `auto_filed` only if the finding is invalid or partial **and** `disputable_amount ≤ auto_file_limit_inr`
   (from `meta.json` params, 200000, passed in as a setting).
2. `analyst`: no_agreement, insufficient_evidence, anything over the limit, and any case the system could
   not decide (a `needs_analyst` match, an agreement with missing terms, missing visit data).
3. `none`: valid.
4. [P] A case routed to the analyst because it could not be decided keeps the rule result as its finding
   and adds `route_reason`. No new finding value is invented (mentor M4).

## DR-R5 Evidence [M] (S p4)
1. Every decision cites every matched agreement (`agreements`, file name without `.md`) and the deduction
   row (`deductions`, `deduction_id`).
2. duplicate: the earlier deduction. outside_dates: the file whose dates decide (base or amendment).
   wrong_stores: the file whose store list decides, plus the stores not in the agreement. over_fee: the
   file(s) whose fee decides. below_compliance: at least one visit in the period to a store that did not
   comply (all such visits up to a cap [C]).
3. Every cited id exists in the clean tables (checked by a test on generated data).

## DR-R6 Sales lift [M]
1. The engine never reads sales. The block may attach `supporting.sales` (promo vs baseline units from
   `kpi.promo_sales_summary`) to the record, labelled "supporting evidence only".
2. A test changes the sales to extreme values and requires identical findings, amounts and routes.

## DR-R7 Block and tests [M] (H §4)
1. `decide_findings` follows the block contract (typed I/O, manifest, dry run, record, no model, no
   other-block imports). The rule engine is a pure module (`rules.py`) testable without the data store.
2. Tests cover **each rule alone**, **each boundary**, and **conflicts between rules**:
   - exactly 50% coverage (passes) and one store fewer (insufficient)
   - exactly 50% of a store's visits showing the mechanic (store fails)
   - exactly 50% out-of-stock visits (store passes) and more than half (store fails)
   - compliance equal to the threshold (passes) and just below it
   - amount equal to the fee (valid) and fee + ₹1 (partial ₹1)
   - disputable amount equal to ₹2,00,000 (auto-filed) and ₹2,00,001 (analyst)
   - duplicate on the same date decided by the lower id; duplicate also outside dates (duplicate wins);
     outside dates also below compliance (outside wins); wrong stores also below compliance; below
     compliance with amount over the fee (full amount)
   - empty mechanic value; shelf share equal to the agreed share; notes override true → false; notes
     never false → true; shelf share never overridden; ambiguous note no effect
   - two agreements: summed fee, combined stores, one agreement failing compliance, one agreement
     insufficient, outside dates on one agreement
   - sales lift extreme values change nothing
3. Every case in `tests/golden_rules.json` passes through the engine with the oracle's answer.
4. On generated seeds, `decide_findings` equals the answer key on all 600 deductions.

## Open items (mentor)
- M4: the finding value for cases the system cannot decide (default: the rule result + route analyst).
- M16: a matched agreement whose month has no visits at any of its stores and whose stores number 1:
  coverage 0/1 is "fewer than half" → insufficient_evidence (no special case added).
