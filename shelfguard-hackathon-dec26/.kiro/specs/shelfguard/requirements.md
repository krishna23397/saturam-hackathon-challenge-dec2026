# ShelfGuard requirements

Sources, all in `docs/shelfguard/`: S = `Statement_3_CPG.pdf`, H = `Gradient_Handbook (1).pdf`,
P = `ShelfGuard_PRD.md`, C = `agentic-ai-15-challenges (1).pdf`. S and H bind; P is proposed design.

Mode: **local build**. The Bitbucket starter is not available, so we build against a local stand-in contract
that mirrors H section 4 (see design.md, D-1). Every requirement below still applies. Requirements that need
the real starter are marked **[STARTER]**: they must be re-verified once it is available.

Labels: [M] mandatory (S or H) · [P] proposed (PRD or team) · [C] configurable setting · [O] open question.

---

## R1 Gate and commands
**User story:** As a judge, I can run the four commands on a fresh copy and get the outputs, so the
submission passes the gate.

Acceptance criteria:
1. [M] WHEN `make check` runs THEN format, lint, type checks, all tests, the contract test and the manifest
   check run, and it exits 0. (H §3, §8, §11)
2. [M] WHEN `make data SEED=n OUT=dir` runs THEN it writes every binding table, `agreements/*.md`,
   `meta.json` and `_key/answer_key.json` in under 10 minutes, with no model call. (H §5.2, §6)
3. [M] WHEN `make eval DATA_DIR=dir` runs THEN it runs unattended, writes `research/results.json` and
   `research/scorecard.md`, writes nothing to the outbox, and finishes in under 30 minutes. (H §3, §6)
4. [M] IF `DATA_DIR/_key/` is missing THEN `make eval` still writes `results.json` and skips scoring. (H §6)
5. [M] WHEN `make demo DATA_DIR=dir` runs THEN it runs as a dry run and prints a summary. With
   `--no-dry-run --approve ask` it writes the auto-filings to the local outbox. (H §3, §10)
6. [M] The commands work with only the variables in `.env.example` set. With `MODEL_PROVIDER` empty
   everything runs offline. (H §3, §10)
7. [M][STARTER] `contract/` is unchanged from the starter. In local mode it is our stand-in, kept in one
   folder so it can be swapped. (H §3)

## R2 Synthetic data generator
**User story:** As a judge, I can regenerate data from any seed and trust that the answer key matches the
rules.

1. [M] Sizes are at least: 8 retailers, 400 stores, 150 products, 120 agreements plus amendments, 600
   deductions, 3,000 visits, and sales_weekly for store × product × week. (S p3)
2. [M] Planted counts are exact: duplicate 20, outside_dates 20, wrong_stores 20, below_compliance 20,
   over_fee 40, no_agreement 15, insufficient_evidence 10, valid 455. (S p3)
3. [M] At least 96 of the 120 invalid or partial deductions have `disputable_amount ≤ 200000`. At least 180
   of the 600 references carry no promo code. (S p3)
4. [M] At least 2 of each tag: duplicate, two_promotions, missing_visits, notes_contradict, amended. (S p4)
5. [M] Every non-planted deduction re-evaluates to valid under the rules. (H §5.2)
6. [M] Each rendered agreement or amendment parses back to its structured terms. A different seed gives
   different documents, and the same seed gives identical output. (H §5.2)
7. [M] Format: UTF-8 CSV, `YYYY-MM-DD`, Monday weeks, pipe-separated lists, `true`/`false`, an empty cell
   for no value, and `meta.json` with `params.auto_file_limit_inr = 200000`. (H §5.1, S p3)
8. [M] A cluster is unique across retailers and belongs to its retailer. No store is in two agreements in
   the same month. Agreement and amendment dates fall on month boundaries. (S p2–3)
9. [P] The answer key comes from an independent rule oracle applied to the generated data, not from
   planting intent. On any mismatch the generator fails with diagnostics and never relabels. (P §4.4)
10. [P] Chronology: master data, then agreements and amendments, then visits and sales in the promo months,
    then deductions after month close and on or before `as_of_date`. (P §4.2)
11. [M] `data/SCHEMA.md` documents the binding layout, extras and value lists. [O] It is to be agreed with
    the other team and signed off by the mentor. (H §5.2)

## R3 Load and layers (stage 1)
1. [M] Raw tables are read unchanged. Clean tables are typed and validated, and keep source ids and raw
   values. KPI tables include weekly sales during each promotion. (S stage 1, H §7)
2. [P] Quarantine invalid rows with their source id, field and reason. Never drop a deduction: all 600 are
   output. (P §5.1)
3. [M] The data store refuses any read under `_key/`. (H §5.1)

## R4 Agreement terms (stage 2)
1. [M] Extract retailer, stores (list or cluster), products, mechanic, start and end dates, monthly fee,
   threshold %, agreed shelf share % and promo code from each agreement. (S p3)
2. [M] Apply amendments term by term for every period. The highest-numbered amendment wins. (S p2)
3. [M] Keep the provenance (the file id) of every effective term. (S p4, evidence)
4. [M] Extraction output is validated against a schema. When a model is used and validation fails, repair
   with the error, at most 2 times [C], then mark the agreement unresolved. (H §7, C3)

## R5 Matching (stage 3)
1. [M] Match every agreement the reference names, by id or promo code, within the retailer. (S p2)
2. [M] With no reference, match the same-retailer agreement whose stores include all cited stores and whose
   amended dates contain the period. (S p2)
3. [M] A named id or code unknown for the retailer, or no fit at all, means no agreement. (S p2)
4. [M] Three methods are switchable through a setting [C]: `exact`, `fuzzy` and `model`. Each has the same
   output type. (S research question)
5. [O] Mixed known and unknown references, multiple fallback candidates and empty `stores_cited`: route to
   the analyst until the mentor answers.

## R6 Proof check and findings (stage 4)
1. [M] Apply the rules in order: no_agreement, duplicate, outside_dates, wrong_stores,
   insufficient_evidence, below_compliance, over_fee, else valid. (S p2)
2. [M] Duplicate: the same matched set and period as an earlier deduction (earlier date, then lower id),
   independent of input order. (S p2)
3. [M] Coverage below half of the agreement's stores gives insufficient_evidence. Exactly half passes. (S p2)
4. [M] Store compliance: mechanic success on more than half of its visits, and out_of_stock on no more than
   half. Empty values fail the mechanic. Notes turn a true display or price checkbox false only, never the
   reverse, and never shelf share. Compliance rate = complying ÷ visited, and a rate below the threshold
   fails. (S p2)
5. [M] Two promotions: fee summed, stores combined, and dates, evidence and compliance checked per
   agreement. The first failing rule on either decides. (S p2)
6. [M] Amounts: invalid gives the full amount, partial gives the amount minus the fee, everything else 0.
   Use exact decimal arithmetic. (S p2–3)
7. [M] An agent loop with tools (agreements, deduction ledger, visits, sales, knowledge graph) and stop
   conditions handles the cases the rules cannot settle. It quotes evidence, or escalates to the analyst
   with a reason. (S "where judgement is needed", H §7)
8. [M] The knowledge graph (retailer, store, cluster, product, agreement) is built from the data files and
   used by the agent through a tool. (H §3, §7)
9. [M] On a model failure, timeout or cap, fall back to rules or the analyst. The run never stops. Report
   the cap and fallback counts. (H §6)
10. [P] Code re-verifies every agent proposal: rule order, amount, evidence and route. (P §8)

## R7 Filing and limits (stage 5)
1. [M] `auto_filed` only when the finding is invalid or partial and the amount is at most the limit, which
   is read from settings or meta. Analyst for no_agreement, insufficient_evidence, over the limit or
   undecided. None for valid. (S p2, p4)
2. [M] An auto-filing cites every matched agreement, plus the earlier deduction (duplicate), the deciding
   agreement or amendment file (outside_dates, wrong_stores, over_fee), or at least one visit to a
   non-complying store in the period (below_compliance). Every cited id exists. (S p4)
3. [P] A record whose evidence fails verification is routed to the analyst. (P §6.4)
4. [M] Dry run writes no outbox files. A live run writes one evidence pack per auto-filing. (H §8)
5. [P] Idempotent filing keyed by deduction id and run namespace. (P §6.4)

## R8 Outcome ledger (stage 6)
1. [M] A ledger of disputes with deduction id, amount, route and status. (S stage 6)
2. [P] Status values: would_file (dry run), filed, analyst_pending. Settlement only from explicit
   synthetic events.

## R9 Results and evaluation
1. [M] `results.json` = `{statement:3, records:{deductions:[600]}, cost_usd, runtime_s, model_calls,
   complete, errors}`. Each record has `deduction_id, agreement_ids, finding, reason, disputable_amount,
   route, evidence[{source,id,quote}]`. (H §5.3, S p4)
2. [M] If a step fails, keep the earlier records, set `complete:false` and list the errors. (H §5.3)
3. [M] `research/eval.py` computes P1 to P5 exactly as S p4 defines them, with
   `ID_FIELDS=["deduction_id"]` and lists compared as sets. (H §5.3, §6)
   - P1: at least 90% of deductions with an agreement get exactly the right `agreement_ids`.
   - P2: at least 85% of the 120 get the right finding and reason, with the amount within 1%.
   - P3: correct auto-filings ÷ 120 is at least 60%.
   - P4: 0 valid deductions are auto-filed.
   - P5: every auto-filing has existing, supporting evidence.
4. [M] The scorecard reports P1 to P5 with denominators, per-tag handling, cost, runtime, model calls, cap
   hits, and every technique's with-and-without table. (H §6, §7)

## R10 Research
1. [M] Compare exact, fuzzy and model matching on all 600: accuracy, cost, and how matching errors flow
   into wrong findings. Run the model method 2 or 3 times and report the spread. (S p4, H §6)
2. [M] Hand-label 100 deductions blind, plus rep notes that contradict their checkbox. Report the
   disagreement rate and fix the generator where it was wrong. (S p4, H §5.4)
3. [M] Write `research/decision_note.md` (1 to 2 pages): question, methods, measured results, decision,
   and what failed. (H §10)

## R11 Optional techniques (at least 2, target 4)
1. [M] Each claimed technique has a with-and-without measurement on the same data in the scorecard.
   (H §7)
2. [P] Candidates, in priority order:
   - Permissions and hooks around tool calls (C10)
   - Prompt-injection test set and guardrails (C14)
   - Tracing with cost and latency (C13)
   - Small and large model split (C15)
   Hybrid search with reranking is deferred because it may count as the research question. [O]

## R12 Security
1. [M] No secrets in code, data, prompts, traces or output. `.env` is never printed. (H §8)
2. [M] Untrusted text (agreements, references, notes) never changes instructions. The model never
   authorises money or routing. (C14, P §8)
3. [M] Blocks open no connections and read no environment. The agent has no write tool. (H §4)

## R13 Block contract
1. [M] Each block has one typed function with input, output and settings, a `manifest.yaml` and a
   `test_block.py`. (H §4)
2. [M] Store, graph, model and outbox are handed in. No database, HTTP or model clients, no env reads, no
   cross-block imports. Enforced by the contract test. (H §4)
3. [M] Every block has a dry-run mode and returns a run record (reads, writes, model calls, cost,
   decisions). (H §4)
4. [M] Tests check behaviour and pass with the fake model and no key. (H §4)
