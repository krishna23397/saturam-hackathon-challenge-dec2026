---
inclusion: fileMatch
fileMatchPattern: "research/**"
---

# Research and evaluation (scored: "Research", 25 points, and "Result", 15 points)

## Research question [MANDATORY]
How should deductions be matched to agreements: **exact keys**, **fuzzy scoring**, or **a model that reads
the reference text**? Report:
- matching accuracy on **all 600** (exact `agreement_ids` set; no_agreement counts as correct when we output
  an empty list)
- cost per run for each method
- **how matching errors flow through to wrong findings**: for each method, the findings that are wrong
  because the match was wrong

[PROPOSED] Run the model method 2 or 3 times and report the spread. Run all methods on the same seeds, the
other team's data folder, and the hand-labelled set. The decision must follow the numbers.

## Hand-labelled set [MANDATORY]
- Match **100 deductions** to agreements by hand, **blind**: the labeller does not see the generator's
  answer. Also record any rep notes that contradict their checkbox.
- Record both labels. Investigate every disagreement and fix the generator or template where it was wrong.
- Report the disagreement rate in the decision note.
- [PROPOSED] Choose the 100 by stratified sampling: every planted group, every tag, a range of
  no-promo-code references, and valid deductions.

## Pass test [MANDATORY: the judges compute it exactly this way]
| # | Line | Threshold |
|---|------|-----------|
| P1 | Deductions **with an agreement** that get exactly the right `agreement_ids` | ≥ 90% |
| P2 | Of the **120** planted invalid and partial: right finding and reason, amount within 1% | ≥ 85% (≥ 102) |
| P3 | Correct **automatic** filings (right finding and reason, amount within 1%) ÷ 120 | ≥ 60% (≥ 72) |
| P4 | Valid deductions filed automatically | **0** |
| P5 | Every automatic filing cites ids that exist and support its finding | 100% |

Leave margin above each threshold, because model replies vary between runs. Our own `research/eval.py`
must compute the same numbers, with `ID_FIELDS = ["deduction_id"]` and list fields compared as sets.

## What `make eval` must do [MANDATORY]
- Run unattended. Write `research/results.json` with `statement, records, cost_usd, runtime_s,
  model_calls, complete, errors`.
- Score against `_key/` if it is present and write `research/scorecard.md`. If `_key/` is missing, still
  write results and skip scoring.
- Write nothing to the outbox, and finish in under 30 minutes.

## Scorecard contents [MANDATORY plus PROPOSED]
- P1 to P5, with pass or fail and margin.
- Per-tag handling for duplicate, two_promotions, missing_visits, notes_contradict and amended.
- Per-reason confusion (expected against predicted finding and reason).
- Routes: auto_filed, analyst, none, with INR totals.
- Cost, runtime, model calls, agent cases, and capped or fallback cases.
- Research table: the three matching methods by accuracy, cost and downstream wrong findings.
- One with-and-without table per claimed technique.

## Ablations [MANDATORY for each claimed technique]
- Same data, same seeds, one change at a time. Report even if the result went the wrong way.
- Something the statement already requires counts only if we go beyond it.
- The research comparison is not a technique.

## Judging data [MANDATORY]
- Final numbers are on **fresh seeds** and on the other team's generator. Run `make eval` on the
  mentor-provided folder from the other team and fix what breaks.
- Report suspected answer-key errors to the mentor within 24 hours, with record ids.

## Decision note `research/decision_note.md` [MANDATORY]
One to two pages: the question, the methods tried, the measured results, the decision, and what failed.
Say "measured" only for numbers we actually ran.
