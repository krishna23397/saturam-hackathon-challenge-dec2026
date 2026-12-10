# ShelfGuard decision log

One line of context, the decision, why, and the trade-off. Newest at the bottom. Design decisions with
an id (D-n, D1-n, D2-n) are explained in full in the spec named in brackets. This log is the index and
records decisions made outside the specs.

| Date | Id | Decision | Why | Trade-off | Source |
|---|---|---|---|---|---|
| 9 Dec | D-1 | Build against a **local stand-in contract** in `contract/`, mirroring handbook section 4 | The Bitbucket starter repo was not reachable (it needs credentials). The user chose to work locally | Interface names may differ from ROIzor's. Re-verify when the starter arrives (master task 7.3) | master spec design |
| 9 Dec | D-2 | `make setup` uses a Python venv with pip and exact pins when `uv` is missing | `uv` is not installed in WSL | The handbook expects `uv`. Install it before hand-in | master spec design |
| 9 Dec | D-7 | **No git activity** (no add, commit, push or tag) until the user says so | User instruction: "first work out in local machine" | No history yet | user |
| 9 Dec | — | ShelfGuard `.env` is a **symlink to the Desk repo's `.env`** | User instruction: "have the same .env file, use that" | Desk uses `LLM_PROVIDER`, not `MODEL_PROVIDER`, so ShelfGuard runs offline until the variable names are added by the user | user |
| 9 Dec | — | **`out_of_stock` is always a boolean.** Our generator never writes it empty. In other teams' data an empty value is an error issue, stays None, and is not counted | User decision | Still to be agreed with the other team in `data/SCHEMA.md` | user; spec 01 DF-R6.2a, spec 02 DE-R2.3a |
| 9 Dec | D2-1 | Extend the stand-in `DataStore`: a raw layer (write-once), `table_columns`, `tables(layer)`, `utf-8-sig` reads, ragged rows kept | The handbook requires raw, clean and KPI layers. Header checks and BOM tolerance need it | Touches the contract after Phase 0, deliberately. Map these calls when the real starter arrives | spec 02 design |
| 9 Dec | — | **Stage 1 is split into six single-job blocks** (`capture_raw`, `standardize_tables`, `interpret_field_notes`, `store_observations`, `promotion_kpis`, `data_quality_report`), replacing the master spec's `ingest_validate` and `compute_kpis` | Reuse score: each block does one job that another use case could need (H §4, "a good block does one job"). The specifics go into `usecase/config/` | More blocks to wire in `usecase.yaml` | spec 02 design |
| 9 Dec | D2-6 | Each block carries its own copy of `quality.py` (the `QualityIssue` model) | Blocks may not import each other. Code two blocks need is copied (H §4 rule 3) | Copies must stay identical. A later test can check that | spec 02 design |
| 9 Dec | D2-8 | Test fixtures are built at test time in the root `conftest.py`, instead of committed files plus `tests/helpers.py` | Nothing generated is committed, BOM and CRLF fixtures stay intact, and one `conftest.py` serves both `tests/` and block tests | Fixture data is Python code, not browsable CSV | spec 02 design |
| 9 Dec | — | Checks never run while files are being edited. After `make format`, files are re-read before any edit | A check run rewrote line endings mid-edit and corrupted three files, which were then rewritten in full | Slightly slower loop | incident |
| 9 Dec | — | The statement-scale performance test is marked `slow`, excluded from `make check`, and run by `make check-slow` | It builds a 400,000-row fixture. Measured 30.3 s, under the 60 s target | It must be run explicitly before hand-in | spec 02 task 2.12 |
| 9 Dec | — | Local checks run through `~/sg_scratch/run_check.sh`, which kills leftover runs and writes one log per run | Stopping a run on the Windows side left bash loops alive inside WSL. They shared one log and blocked new runs | Local tooling only; the project's `make` targets are unchanged | incident |
| 9 Dec | — | Hybrid search with reranking is **deferred** as a scored technique | H §7: the research comparison is not a technique, and matching methods are the statement's research question | Pick permissions and hooks, injection tests, tracing and the model split first | assessment C1 |
