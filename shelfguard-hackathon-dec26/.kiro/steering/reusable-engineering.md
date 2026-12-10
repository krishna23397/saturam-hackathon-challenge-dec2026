---
inclusion: fileMatch
fileMatchPattern: "blocks/**"
---

# Reusable block engineering (scored: "Reusable in ROIzor", 30 points)

Confirm exact type names against `contract/` once the starter is in place. The rules below come from the
handbook, section 4.

## Typed interface [MANDATORY]
- One function per block, with **typed input, output and settings** models (use the contract's base types).
- Settings arrive as input. **Nothing is hard-coded**: no limits, thresholds, file names, retailer ids or
  column lists that belong in settings.
- Output is a typed result plus a **run record**: reads, writes, model calls, cost and decisions.

## Dependency injection [MANDATORY: enforced by the contract test]
- The data store, graph, model and outbox are **handed in**.
- A block must not: import a database, HTTP or model client; read environment variables; open files outside
  what the data store gives it; or import another block.
- A block's own helper modules live in its folder. Code two blocks both need is copied, not shared.

## Manifest [MANDATORY: read by ROIzor's builder and by the award judge]
Each `manifest.yaml` states:
- what the block does, in one sentence a stranger understands
- when to use it, and when **not** to use it
- inputs and data it needs, outputs, and settings with defaults and meaning
- what it changes (reads only, or writes to the outbox)
- whether it needs approval (for us: no, Process Automation)
- model use and expected cost
- [PROPOSED] failure behaviour: what happens on model failure or a cap, and the fallback

Write the manifest so someone can pick the block **without reading the code**. Keep our data out of it:
say "promotion agreements", not "A001".

## Dry run [MANDATORY]
- Every block supports dry run. In dry run it computes everything but writes nothing outside the run. The
  run record lists what **would** have been written.
- Clean and KPI tables are still built in dry run (they live only for the run).

## Behavioural tests [MANDATORY]
- `test_block.py` checks **behaviour**, not just that the block runs. Tests pass with **no model key** and
  use the repo's scripted fake model.
- [PROPOSED] Minimum test cases per block:
  - `reference_matcher`: an exact id, a promo code with noise, no reference falling back to stores and
    dates, an unknown id giving no agreement, two named agreements.
  - `contract_terms_reader`: base terms; amendments changing dates, stores, fee and threshold; two
    amendments on the same term (highest wins); provenance kept.
  - `compliance_checker`: exactly half (fails), notes override true to false, notes never override false
    to true, shelf share never overridden, empty value, out_of_stock exactly half (passes).
  - `deduction_findings`: one case per rule, precedence clashes (duplicate and outside dates together), the
    duplicate tie on the same date with a lower id, two_promotions with summed fee and the first failing
    agreement, boundary values (amount equal to fee, rate equal to threshold, half the stores visited).
  - `limit_router`: amount equal to the limit (auto), the limit plus 1 (analyst), a valid deduction never
    auto-filed, a failed evidence check (analyst).
  - `proof_check_agent`: the fake model returns invalid JSON (repaired), an unknown id (rejected), a step
    cap reached (analyst with reason).
  - `evidence_pack_writer`: dry run writes nothing; a live run writes one pack per auto filing.
- The contract test and manifest check pass for every block.
