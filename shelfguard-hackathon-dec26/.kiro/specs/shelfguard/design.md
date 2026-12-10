# ShelfGuard design

## Design decisions

| ID | Decision | Why | Trade-off |
|---|---|---|---|
| D-1 | **Local stand-in contract** in `contract/`, mirroring H section 4: `Block`, typed `Settings`/`Input`/`Output`, `RunRecord`, `DataStore`, `Graph`, `ModelClient` (with `FakeModel`), `Outbox`, an agent-loop helper and scoring helpers | The Bitbucket starter is not reachable | Our names may differ from ROIzor's. Blocks import only from `contract/`, so swapping in the real starter is a one-folder change plus adapter fixes. Re-verify R1.7 [STARTER] |
| D-2 | **Python 3.12 venv + pip, pinned versions**. `make setup` uses `uv` if present, else `python3 -m venv` | `uv` is not installed in WSL. H asks for `uv` | Install `uv` before hand-in, so the fresh-copy check matches H |
| D-3 | **Rule oracle as a pure module**, copied into both the generator and the findings block | The same rules must label the data and decide findings. Blocks may not import each other (H section 4) | Duplicate code, kept in sync by a shared golden test file. Reason recorded in the decision note |
| D-4 | **Rules first, agent for unclear cases**, with a per-run cap | H section 6 cost guidance: $0.05 to $0.10 and 25 to 60 seconds per case | Some unclear cases fall back to the analyst when the cap is hit. Counted in the scorecard |
| D-5 | **Code owns money and routing**. The agent proposes, a deterministic verifier decides | S rules are exact. C14 privilege separation | The agent's value is resolving ambiguity (references, notes), not arithmetic |
| D-6 | **Exact decimal arithmetic** (`Decimal`, INR to 2 decimals) | Amounts must be within 1%, with no float drift | [O] Rounding to be agreed in SCHEMA.md |
| D-7 | **No git activity** until the user says so | User instruction | No history yet. The final tag comes later in the team repo |

## Layout

```
shelfguard-hackathon-dec26/
  Makefile  pyproject.toml  .env -> ../.env  .env.example
  contract/            # D-1 stand-in: block.py, records.py, store.py, graph.py, model.py, outbox.py, agent_loop.py, scoring.py, checks/
  blocks/<name>/       # block.py, manifest.yaml, test_block.py (+ private helpers, e.g. rules.py copy)
  data/                # generate.py, oracle.py, SCHEMA.md, templates/agreement_*.md.j2, out/ (ignored)
  graph/               # schema.yaml: entities, relations, KPI definitions
  usecase/             # usecase.yaml, runner.py
  research/            # eval.py, labels/, results.json, scorecard.md, decision_note.md, experiments/
  demo/                # later, optional
  tests/               # contract test, manifest check, end-to-end tests
  docs/shelfguard/     # sources, conflicts.md, mentor_questions.md
```

## Data flow

```
raw CSV + agreements/*.md
  -> ingest_validate ......... clean tables + quality issues            (stage 1)
  -> extract_terms ........... typed terms + quotes + provenance        (stage 2)
  -> resolve_amendments ...... effective terms per agreement            (stage 2)
  -> build_graph ............. retailer/store/cluster/product/agreement
  -> compute_kpis ............ weekly promo sales, coverage, store compliance per agreement-month
  -> match_records ........... deduction -> agreement_ids (+ method, confidence)    (stage 3)
  -> investigate_proof ....... rules 1-7; unclear -> agent (tools); verifier        (stage 4)
  -> prepare_evidence ........ citations checked against the store
  -> controlled_file ......... route + evidence pack (outbox only if not dry run)   (stage 5)
  -> track_outcomes .......... ledger                                                (stage 6)
  -> runner writes results.json from usecase.yaml `results:`; eval.py scores if _key present
```

## Contract stand-in (D-1)

- `Block[I, O, S]`: `run(inp: I, settings: S, ctx: Context) -> Result[O]`.
  - `Context` carries `store`, `graph`, `model`, `outbox` and `dry_run`.
  - `Result` carries `output` and `record: RunRecord`.
- `RunRecord`: `reads`, `writes` (with a would-write flag), `model_calls`, `tokens`, `cost_usd`,
  `decisions`, `errors`.
- `DataStore`: reads tables and documents from `DATA_DIR` and holds run-scoped clean and KPI tables.
  Raises `KeyAccessError` on `_key/`.
- `ModelClient`: `complete(messages, schema=None, tools=None) -> ModelReply`.
  - `FakeModel` replays scripted replies.
  - Real adapters for Bedrock and Azure live only in `contract/`, read `.env` there, and write prices to
    `runs/spend.csv`.
- Contract test: AST scan of `blocks/` that fails on `sqlite3`, `requests`, `httpx`, `boto3`, `openai`,
  `anthropic`, `os.environ` or `os.getenv`, `blocks.*` imports, and agent frameworks.
- Manifest check: required keys `name`, `summary`, `use_when`, `not_when`, `inputs`, `outputs`,
  `settings`, `reads`, `writes`, `needs_approval`, `model_use` and `failure_mode`.

## Key algorithms

**Effective terms.** Start from the base terms. For n in ascending order, overwrite only the terms each
amendment states, and set `provenance[term] = A001_amend_n`. Expand a cluster to its stores using clean
`stores`.

**Matching.**
1. Tokenise the reference (method-specific). Collect named ids and codes, resolved within the retailer.
2. If any named id or code is unknown: no agreement (mixed case is [O] and goes to the analyst).
3. If none is named: fall back to agreements whose stores contain all cited stores and whose dates contain
   the period. Exactly one gives a match. Zero gives no agreement. Two or more is [O] and goes to the
   analyst.

How each method finds the ids and codes:
- `exact`: regex for id and code patterns.
- `fuzzy`: rapidfuzz scoring over retailer-scoped ids and codes, above a threshold [C].
- `model`: the model extracts named identifiers as JSON (validated and repaired).

For all three methods, the binding validation in code decides the final match.

**Findings.**
1. Build the duplicate index after matching, sorted by `(date, deduction_id)`, keyed by
   `(frozenset(agreement_ids), period_start)`.
2. Evaluate rules 1 to 7 per agreement: dates, coverage and compliance per agreement; stores and fee on
   the union and the sum.
3. The first failing rule wins.

**Compliance** (per agreement-month):
1. Count the agreement's stores with at least one visit (visited).
2. For each visited store, count visits that show the mechanic, after the one-way notes override.
3. A store complies when `success*2 > n` and `oos*2 <= n`.
4. `rate = complying / visited`. Below compliance when `rate*100 < threshold`.

**Notes override.** A deterministic negative-phrase lexicon (English, plus a few seeded variants) gives
`negative | positive | unclear`. `unclear` notes in a decisive position go to the agent, which may call
the model. The checkbox only ever goes from true to false.

**Agent** (`investigate_proof`, unclear cases only).
- Tools, read-only: `get_agreement_terms`, `get_deduction`, `find_deductions`, `get_visits`, `get_sales`,
  `graph_query`, `compute_compliance`, `verify_finding`.
- Stops on: max steps, token budget, timeout, repeated call, and a per-run case cap [C].
- Output schema: finding, reason, amount, agreement_ids, evidence, decided, escalation_reason. Validated,
  with up to 2 repairs.
- Pre-tool hook: allow-list and retailer scope. Post-tool hook: trace. On-stop hook: `verify_finding`
  must agree, or the case is escalated.

**Evidence verification.** Every `(source, id)` must exist in the store. Then apply the rule-specific
citation requirements in R7.2. Quotes are copied from source text.

## Proposed settings [C] (usecase.yaml)

| Setting | Proposed value |
|---|---|
| `match_method` | `exact` |
| `fuzzy_threshold` | 85 |
| `agent.max_cases` | 20 |
| `agent.max_steps` | 6 |
| `agent.max_tokens` | 8000 |
| `agent.timeout_s` | 60 |
| `agent.repairs` | 2 |
| `auto_file_limit_inr` | from `meta.json` |
| `dry_run` | true |

## Testing strategy
- **Unit and behaviour** (per block, fake model): every boundary in R6, precedence clashes, amendment
  precedence, and the limit at 200000 and 200001.
- **Golden rule file** `tests/golden_rules.json`: shared by the oracle copy and the findings copy, so they
  cannot drift (D-3).
- **Generator** (3 seeds): R2 checks, determinism, document parse-back.
- **End to end**: `make data`, then `make eval` on seeds 1 to 3. Check P1 to P5, no outbox writes, and
  that removing `_key/` still writes results.
- **Robustness**: shuffled input order, a missing optional column, model timeout (fake), malformed JSON
  (fake).
