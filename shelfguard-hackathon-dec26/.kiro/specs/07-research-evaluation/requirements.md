# 07 Research evaluation: requirements

**Status:** draft (10 Dec), implemented in the same session.
**Parent:** H §5 (scoring, research question, decision note), S p4 pass tests, PRD §9–10.
**Depends on:** specs 03 (three matching strategies), 05 (agent, hooks, guardrails), 06 (runner, results).

## Request (as given)
- Implement a fair comparison of exact matching, fuzzy matching and model-based matching on the same 600
  deductions.
- Report: exact agreement-set matching accuracy; matching accuracy on deductions with agreements;
  downstream finding and reason accuracy; disputable amount accuracy; correct automatic filing rate; valid
  deductions incorrectly filed; evidence validity and support; runtime, model calls, tokens and cost.
- Prepare a blind hand-labelling workflow for 100 deductions without exposing generator labels to human
  labellers.
- Record contradictory representative notes and generator disagreements. Require actual human labels
  rather than simulated human labels.
- Implement four independent with-and-without experiments: 1. Hybrid search with reranking. 2. Permissions
  and hooks. 3. Tracing-driven cost and latency optimization. 4. Prompt-injection guardrails.
- Compare on identical datasets and settings wherever possible. Report negative results honestly.
- Run model-based comparisons two or three times and report variation.
- Test fresh seeds and the mentor-provided other-team dataset.
- Ensure make eval writes research/results.json and research/scorecard.md, even when the answer key is
  unavailable.
- Never allow the application to access the answer key.
- Generate the research decision note using actual measured results only.

## RE-R1 Strategy comparison [M]
1. `research/compare.py DATA_DIR` runs the whole chain once per strategy (exact, fuzzy, model) on the same
   DATA_DIR with every other setting identical; only `MatchSettings.strategy` changes.
2. Per strategy it reports the eight metric groups above with explicit numerators and denominators
   (all 600; 585 with an agreement; 120 invalid/partial; 455 valid; auto filings).
3. The model strategy runs only with a configured provider. Offline (no provider, or no user go-ahead for
   paid calls) it is reported as **not measured**, never as a result of the fallback path.
4. Model runs repeat `--repeats` times (2 or 3); mean, min and max are reported. Deterministic strategies
   run once and say so.
5. Output: `research/comparison.json` and a section in `research/scorecard_compare.md`.

## RE-R2 Blind hand labelling [M]
1. `research/labels/export.py DATA_DIR --n 100 --seed s` picks 100 deductions with a seeded random sample
   that does not read the answer key, and writes a labelling pack per deduction: the deduction row, the
   agreement and amendment files, the visits of the period with original values and notes, the stores.
   It never includes findings, reasons, amounts, routes, tags or anything from `_key/` or from our run.
2. A blank `labels.csv` template: deduction_id, agreement_ids, finding, reason, disputable_amount,
   contradictory_note (yes/no + visit id), labeller, labelled_at, comment.
3. `research/labels/score.py` compares filled labels with the answer key and with our results, and lists
   human/generator disagreements and contradictory notes. It refuses rows without a labeller name and
   timestamp, and refuses a file marked as generated. No code in the repository fills labels.
4. Until humans fill it, the scorecard says "hand labels: not collected".

## RE-R3 Four with-and-without experiments [M]
Each runs on the same data and settings with one switch flipped, and is reported even when negative.
1. **Hybrid search with reranking:** agreement retrieval for deductions from their reference text: lexical
   only vs hybrid (lexical + character n-gram) with a deterministic rerank by retailer and period.
   Metric: top-1 and top-3 hit rate against the key on deductions with an agreement; runtime. Research
   only: retrieval never overrides the binding matching rules.
2. **Permissions and hooks:** the agent loop with and without its pre/post hooks and tool allow-list,
   driven by a scripted adversarial model (forbidden tool, repeated calls, over-budget). Metric: unsafe
   calls executed, money changed, stop reasons. Scripted, not a live model; the report says so.
3. **Tracing-driven cost and latency:** per-stage timings and model usage from the run records; optimise
   the measured hotspot; re-measure on the same seed with identical outputs required.
4. **Prompt-injection guardrails:** copy a seed and plant injected instructions in rep notes, reference
   texts and an agreement; compare results with the clean copy. With the offline model: deterministic
   path. With a provider: agent with and without the untrusted-data wrapping. Metric: changed findings,
   routes, amounts; injected text quoted as evidence.

## RE-R4 Seeds and other datasets [M]
1. Score fresh seeds (not used during development) plus seeds 1–3.
2. The mentor-provided other-team dataset is scored with the same command when we receive it; until then it
   is listed as **not measured**.

## RE-R5 Eval and answer key [M]
1. `make eval` writes results.json and scorecard.md with or without `_key/` (spec 06, tested).
2. The application never reads `_key/`: the data store refuses it, only `research/` imports
   `contract.scoring`, and a test checks both.

## RE-R6 Decision note [M]
`research/decision_note.py` writes `research/decision_note.md` only from the measured JSON files above.
A missing measurement is printed as "not measured"; no number is typed by hand.
