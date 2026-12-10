---
inclusion: always
---

# Development workflow

## Timeline reality
The hackathon runs 5 to 11 December, and hand-in is the `final` tag by the cut-off on **Fri 11 Dec**.
Today's date in the environment is **Wed 9 Dec** (day 5), and we are starting from an empty folder.
Prioritise by scoring and the gate, not by the original day plan.

## Phases (compressed), each with an acceptance gate
| Phase | Deliverable | Gate |
|---|---|---|
| 0 | **Done.** Stand-in contract (local mode, Bitbucket not used), skeleton, contract and manifest checks | `make check` green: 52 tests |
| 1 | Spec `01-data-foundation`: `data/SCHEMA.md`, oracle, templates, generator, independent validator, robustness fixtures | `make data` passes every validator check in under 10 minutes on 3 seeds |
| 2 | Deterministic chain end to end: loader, terms reader, matcher (exact and fuzzy), compliance, findings, router, writer, ledger | `make eval` writes results and scorecard; `make demo` runs; one block passes the contract test |
| 3 | Agent loop for unclear cases, plus graph tool, structured output and repair, stop conditions, analyst fallback | Required techniques present; P1 to P5 met on our seeds |
| 4 | Research: exact vs fuzzy vs model, on all 600 and the hand-labelled set; error flow-through | Research table in the scorecard |
| 5 | Two or more techniques with with-and-without numbers | Ablation tables in the scorecard |
| 6 | Fresh-seed eval, other team's data, decision note, usecase.yaml, video | Fresh-copy run of every `make` command |

The order is fixed: the gate first (make check, eval, demo, required techniques, 2 techniques), then
Result, Research and Reuse. Extensions come only after our own eval meets the pass test.

## Specs
Each phase gets a numbered spec in `.kiro/specs/` (requirements, then design, then tasks), each reviewed
before the next. Requirements trace to the statement (S), the handbook (H) or the PRD (P). The master spec
`.kiro/specs/shelfguard/` stays the index.

## Local environment
- Run commands inside WSL from `shelfguard-hackathon-dec26/`.
- Files written from Windows can arrive with CRLF line endings. Normalise them before running shell
  scripts or `make`.

## Testing [MANDATORY]
- `make check` must pass before any phase is called done. It covers format, lint, types, tests, the
  contract test and the manifest check.
- No test needs a model key; use the fake model.
- A bug fix comes with a test that fails before the fix.
- [PROPOSED] Golden-case tests for every rule boundary in business-rules.md.

## Definition of done for a block
The contract test and manifest check pass, behavioural tests pass, dry run is honoured, the run record is
populated, and there are no hard-coded settings.

## Git practice
- **Current instruction from the user: no commits and no pushes for now. Work locally only.** Do not run
  `git add`, `git commit`, `git push` or `git tag` until the user says so.
- This folder currently sits inside the Desk repo (`saturam-hackathon-challenge-dec2026`). Never stage its
  files into the Desk repo.
- [MANDATORY for hand-in] ShelfGuard eventually lives in its own team repo, cloned from the starter (`git
  remote set-url origin <team repo>`). Never push to the starter repo. Take starter fixes with `git pull
  https://bitbucket.org/saturam/gradient_starter_repo.git main`.
- [MANDATORY for hand-in] Tag `final` on the team repo by the cut-off. Nothing changes after the tag.
- When commits are allowed: stage files by name, never commit `.env*` (except `.env.example`), `data/out/`,
  `_key/`, `runs/` spend data with secrets, or generated databases.
- Every member writes at least one block, test or eval change, and can explain what they merged.
