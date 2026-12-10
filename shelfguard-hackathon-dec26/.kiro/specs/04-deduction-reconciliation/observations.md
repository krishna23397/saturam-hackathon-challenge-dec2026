# 04 Deduction reconciliation: measured observations

**Run:** 10 Dec, generated seeds 1, 2 and 3, full chain offline (capture_raw → standardize_tables →
interpret_field_notes → extract_terms → resolve_amendments → match_deductions (exact) → decide_findings).
No model was used. Script: `~/sg_scratch/diag.py` (scratch, not committed).

## Result (measured)
| Seed | Findings equal to the answer key | Mismatches |
|---|---|---|
| 1 | 598 / 600 | D0094, D0215 |
| 2 | 598 / 600 | D0189, D0510 |
| 3 | 598 / 600 | D0268, D0484 |

Matching was exact on all three seeds (seed 3 measured: exact strategy 600/600, fuzzy 600/600).
Effective terms equal the oracle's for every agreement on seed 3.

## Root cause (confirmed, not assumed)
All six mismatches are planted `notes_contradict` cases with answer key `invalid / below_compliance`.
In each one, at least one deciding rep note says the display or promo price was not there, on a visit
whose checkbox is true, but the runtime lexicon (`usecase/config/notes_lexicon.yaml`) did not recognise
the wording (`note_signals = ["unmatched"]`). The one-way override therefore did not fire, the store
counted as complying, and the engine returned valid (or over_fee for D0215).

Unread negative notes, by language (from the diagnostic output):
- English: "our stand is lying in the store room", "aisle end has a rival brand stack"
- Broken English: "our unit they keep inside godown", "endcap they giving other company",
  "front place other brand only", "stand not keeping in front", "offer rate not coming in bill"
- Mixed Tamil-English: "Display innum vekkavillai", "counter la kammi rate kudukala"
- Tamil: "ஸ்டாண்ட் கிடங்கில் உள்ளது", "பழைய விலைச் சீட்டு தான் உள்ளது"

This is the gap DF-R20 was designed to expose: the generator's note pools are written independently of the
runtime lexicon, and at least 20% of decisive negatives use wording the lexicon lacks. The rule engine is
not at fault: the golden file and the 74 engine tests pass, and the engine's result is correct for the
inputs it received.

## Decision
- **Not fixed by copying the generator's phrases into the lexicon.** That would make our own data look
  perfect and say nothing about the other team's or the judges' notes (handbook §6).
- **Routed to stage 5.** Triage flags every visit with a note on a true display/price checkbox that the
  lexicon could not read (`unread_note_on_true_box`). The agent reads the note (any of the four
  languages) and, if it says the display or price was missing, the deterministic engine is re-run with that
  reading; a changed result is **escalated to the analyst**, never auto-filed on a model's reading (GR08).
- **Cost of the gap:** 6 of 360 planted invalid/partial deductions over three seeds (1.7%) would get a wrong
  finding without the agent. On the pass test (S p4, ≥ 85% of the 120 planted invalid/partial right per
  seed) this is 118/120 = 98.3% per seed before stage 5. Expected, not measured, until the full eval runs.

## Limitations
- Lexicon recall on decisive negative notes is not yet measured as a rate (task 1.15 table pending).
- Measured on our own generator only; the other team's notes may differ more.
