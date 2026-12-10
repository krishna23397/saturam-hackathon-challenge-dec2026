# ShelfGuard tasks

Each task is small and independently testable. Run `make check` after each one. Nothing is committed (D-7).
Order follows scoring and the gate: foundation, data, deterministic chain, eval, research, agent,
techniques, then hand-in.

## Phase 0: Foundation
- [x] 0.1 Project skeleton: `pyproject.toml` + pinned `requirements*.txt` (rapidfuzz deferred to task 4.1), `Makefile`
  with targets setup/check/data/eval/demo, `.env.example` with variable names only, and `.gitignore`.
  - Req R1.1, R1.6
  - Accept: `make setup && make check` exits 0 on the empty project.
- [x] 0.2 Stand-in `contract/`: block, records, store (with the `_key` guard), graph, model with
  `FakeModel`, outbox, agent loop and scoring.
  - Req R1.7, R3.3, R13
  - Accept: `tests/test_contract_store.py` passes, and `_key` read raises.
- [x] 0.3 Contract test and manifest check, wired into `make check`.
  - Req R13.2
  - Accept: a fixture block that imports `os.environ` fails the test, and a clean block passes.

## Phase 1: Data
- [ ] 1.1 `data/SCHEMA.md` draft: binding columns, value lists, chronology, and [O] items.
  - Req R2.11
  - Accept: covers every S p3 column. Open items are listed.
- [ ] 1.2 `data/oracle.py`: pure rules 1 to 7, compliance, amendments and matching semantics, plus
  `tests/golden_rules.json`.
  - Req R6.1–R6.6
  - Accept: golden cases pass, covering every boundary and every precedence clash.
- [ ] 1.3 Templates pool (at least 4 phrasings per term) and amendment templates.
  - Req R2.6
  - Accept: a render then parse round-trip passes for 200 random terms.
- [ ] 1.4 `data/generate.py`: master data, store-month schedule, agreements and amendments, visits, sales,
  deductions, planting, oracle labelling, then the answer key and meta.
  - Req R2.1–R2.10
  - Accept: `make data SEED=1..3` passes all self-checks in under 10 minutes and gives exact counts.

## Phase 2: Deterministic chain
- [ ] 2.1 `ingest_validate`
  - Req R3.1–R3.2
  - Accept: typed tables, 600 deductions kept, injected bad rows are quarantined.
- [ ] 2.2 `extract_terms` (rules parser; model path off)
  - Req R4.1, R4.3
  - Accept: 120 of 120 agreements parsed on seed 1, with provenance.
- [ ] 2.3 `resolve_amendments`
  - Req R4.2
  - Accept: the highest amendment wins per term. Test with two amendments on the fee.
- [ ] 2.4 `build_graph`
  - Req R6.8
  - Accept: the graph answers cluster-to-stores and agreement-to-retailer queries.
- [ ] 2.5 `compute_kpis`
  - Req R3.1, R6.3–R6.4
  - Accept: the exactly-half cases and notes override tests pass. Weekly promo sales are present.
- [ ] 2.6 `match_records` with `exact`
  - Req R5.1–R5.3
  - Accept: unit cases pass, and P1 is at least 90% on seed 1.
- [ ] 2.7 `investigate_proof` (rules only; agent stubbed to escalate)
  - Req R6.1–R6.6
  - Accept: P2 is at least 85% on seed 1.
- [ ] 2.8 `prepare_evidence`
  - Req R7.2
  - Accept: 100% of auto-candidates carry the required citations, and every id exists.
- [ ] 2.9 `controlled_file`
  - Req R7.1, R7.3–R7.5
  - Accept: the 200000 and 200001 cases are routed correctly, valid is never filed, and dry run writes 0
    files.
- [ ] 2.10 `track_outcomes`
  - Req R8
  - Accept: the ledger has one row per filing or analyst case.

## Phase 3: Runner and evaluation
- [ ] 3.1 `usecase/usecase.yaml` and runner, including the partial-failure path.
  - Req R9.1–R9.2
  - Accept: `make eval` writes a valid `results.json`. A forced failure in a block gives `complete:false`.
- [ ] 3.2 `research/eval.py` (P1 to P5) and the scorecard.
  - Req R9.3–R9.4, R1.3–R1.4
  - Accept: scores seeds 1 to 3. Without `_key` it skips scoring.
- [ ] 3.3 `make demo` dry-run summary, plus `--no-dry-run --approve ask`.
  - Req R1.5
  - Accept: the summary shows one auto-filed and one analyst case. A live run writes the outbox.

## Phase 4: Research
- [ ] 4.1 `fuzzy` and `model` matching methods (model uses the fake model in tests).
  - Req R5.4
  - Accept: same output type, unit tests pass.
- [ ] 4.2 Research harness: three methods × seeds, accuracy on 600 and on the 100 labels, cost, and
  error flow-through (oracle-match substitution, research only).
  - Req R10.1
  - Accept: the table is in the scorecard. The model runs 2 or 3 times with spread (needs keys).
- [ ] 4.3 Blind labelling kit: sampler, label sheet without key fields, comparison script.
  - Req R10.2
  - Accept: the kit is ready. **The labelling itself is done by people.**

## Phase 5: Agent
- [ ] 5.1 Agent tools, schema with repair, stop conditions and fallback in `investigate_proof`.
  - Req R6.7–R6.10, R4.4
  - Accept: fake-model tests for repair, cap and timeout pass. The graph tool is called in the trace.
- [ ] 5.2 Model-backed `extract_terms` and notes path (behind settings).
  - Req R4.4
  - Accept: the fake model gives invalid JSON then valid JSON, and is repaired once.

## Phase 6: Techniques (with and without)
- [ ] 6.1 Permissions and hooks experiment.
  - Req R11
  - Accept: blocked ÷ attempted reported with and without the hooks.
- [ ] 6.2 Injection suite (30 or more attacks in notes, references and agreements) and guardrails.
  - Req R11, R12.2
  - Accept: attack success rate with and without, and 0 unsafe filings with guardrails.
- [ ] 6.3 Tracing (cost and latency per step), plus one fix found through the traces.
  - Req R11
  - Accept: before and after numbers.
- [ ] 6.4 Small and large model split (needs keys).
  - Req R11
  - Accept: cost and accuracy per split.

## Phase 7: Hand-in
- [ ] 7.1 Fresh seeds 101 to 103, the other team's folder if one arrives, then fixes.
  - Req R9
  - Accept: P1 to P5 with margin.
- [ ] 7.2 Decision note, final scorecard, manifest polish.
  - Req R10.3
  - Accept: 1 to 2 pages, measured numbers only.
- [ ] 7.3 Swap in the real starter contract if it becomes available, and re-run everything.
  - Req R1.7 [STARTER]
  - Accept: `make check` passes with the starter contract.
