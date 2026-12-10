# 06 Dispute automation: requirements

**Status:** draft (10 Dec), implemented in the same session.
**Parent:** S p1 stages 5 (file the dispute, unattended within limits) and 6 (track outcomes); S p2
"Limits required"; S p4 "What your system outputs" and "Evidence ids"; H §5.3 results.json, §6 dry runs, §8
outbox. Statement 3 is Process Automation: **limits, no approval step** (H §1).
**Depends on:** spec 04 `clean.findings`, spec 05 `clean.findings_reviewed` (when the agent ran).

## Principles
1. Filing is decided by deterministic code (GR08). No model takes part in stages 5 and 6.
2. Local only: actions are files in the run's outbox; nothing is sent (H §8).
3. Dry run (`make eval`, `make demo`) writes nothing to the outbox and reports what would be filed (H §6, §8).
4. Filing is not recovery. Amounts are kept in separate buckets and recovery is reported only from explicit
   outcome events.

## DA-R1 Evidence pack (`build_evidence_pack`) [M] (S p1 stage 5, p4)
1. One pack per deduction: the deduction row, matched agreements and the files that set each deciding
   term, the finding, reason, disputable amount, the rule trace, and every citation with its quote resolved
   from the data. A quote is exact source text or null (H, PRD §10): the deduction's reference text, the
   agreement/amendment line that states the deciding term, the visit's rep note. A visit's original checkbox
   values are kept in a separate `observed` field, never in the quote. Stores have no text: quote null.
2. Citations use `source` ∈ {deductions, visits, stores, agreements} and ids that exist (file name without
   `.md` for agreements). Notes and agreement text are quoted verbatim, never rewritten.

## DA-R2 Evidence verification (`verify_evidence`) [M] (S p4 "Evidence ids")
A pack supports its finding only if every cited id exists and it cites every matched agreement, and:
- duplicate: the earlier deduction;
- outside_dates, wrong_stores, over_fee: the agreement or amendment file whose term decides (the file that
  set the dates, the stores or the fee in the effective terms);
- below_compliance: at least one visit in the deduction's period to a store of the agreement that did not
  comply.
The check is independent code; it returns the list of problems.

## DA-R3 Controlled filing (`file_disputes`) [M] (S p2, p4)
1. `auto_filed` **only if** the finding is invalid or partial, `disputable_amount ≤ auto_file_limit_inr`
   (200000 from `meta.json` params), the evidence check passes, and no earlier stage routed the case to the
   analyst (spec 04 undecided, spec 05 escalation).
2. `analyst` (the exception queue, not an approval step): no_agreement, insufficient_evidence, over the
   limit, failed evidence check, and any unresolved case, each with a reason.
3. `none`: valid.
4. No approval step for eligible automatic filings.
5. Live run: one outbox item `disputes/<deduction_id>.json` per automatic filing and
   `analyst_queue/<deduction_id>.json` per exception. Dry run: planned only, nothing written.
6. Idempotency: payloads are deterministic (no timestamps); filing twice is a no-op; a different payload
   under the same id is refused and reported, never overwritten.
7. Audit: one audit row per deduction (action, reason, idempotency key = sha256 of the payload, outbox
   target, performed true/false, dry run flag).

## DA-R4 Outcome tracking (`track_outcomes`) [M] (S p1 stage 6)
1. A ledger row per deduction with status: `none` (valid), `queued_for_analyst`, `eligible_planned`
   (auto-file eligible in dry run), `filed`, and, only from explicit outcome events, `disputed`,
   `settled`, `recovered`, `rejected`.
2. Amount buckets kept apart: claimed (deduction amount), disputable, auto-file eligible, filed (performed
   writes only), disputed, settled, recovered. Recovered is 0 unless an outcome event says otherwise.
3. The summary says "filed is not recovered". No text calls a filing a recovery.

## DA-R5 results.json [M] (H §5.3, S p4)
1. `research/results.json` = `{"statement": 3, "records": {"deductions": [...]}, "cost_usd": x,
   "runtime_s": x, "model_calls": n, "complete": bool, "errors": [...]}` with **all 600** records.
2. Each record: `deduction_id`, `agreement_ids`, `finding`, `reason`, `disputable_amount`, `route`,
   `evidence` (`[{source, id, quote}]`). Nothing else is required; extra keys are not added.
3. If a stage fails, records produced so far are written with `complete: false` and the errors listed; a
   deduction with no decision is written with `route: analyst`.
4. `cost_usd` is the cost the model adapters report (0 offline). The scorecard marks cost "unknown" when
   model prices are not verified (GR05).

## DA-R6 Pipeline and commands [M] (H §3)
1. `make eval DATA_DIR=dir` runs every stage dry, writes `research/results.json`, and scores it against
   `_key/answer_key.json` when present (the pass test lines of S p4) into `research/scorecard.md`. Without
   `_key/` it still writes results and skips scoring. Nothing is written to the outbox.
2. `make demo DATA_DIR=dir` runs the same chain dry and prints a summary (routes, amounts by bucket, cases
   per stop reason).
3. The runner reads only DATA_DIR (the data store refuses `_key/`); scoring reads the key outside the run.
