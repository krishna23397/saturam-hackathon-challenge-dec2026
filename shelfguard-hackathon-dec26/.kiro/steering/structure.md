---
inclusion: always
---

# Repository structure and block conventions

## Folders
| Folder | Contents | Status |
|--------|----------|--------|
| `contract/` | Stand-in block contract (spec D-1): `block.py`, `records.py`, `store.py`, `graph.py`, `model.py`, `outbox.py`, `agent_loop.py`, `scoring.py`, `checks/`. Frozen after Phase 0. Swapped for the starter's when it is available | built |
| `blocks/<block_name>/` | `__init__.py`, `block.py` (top-level `run`), `manifest.yaml`, `test_block.py`, plus private helper modules | [MANDATORY] layout |
| `data/` | `generate.py`, `oracle.py`, `validate.py`, `SCHEMA.md`, `templates/` (committed phrasing pools), `fixtures/robustness/` (malformed-agreement fixtures, never the official 600). Output goes to `data/out/`, never committed | spec 01 |
| `graph/` | Graph definition: entities, relations, KPI definitions. Built **from the data files at run time**, never from a committed graph.json | later |
| `usecase/` | `usecase.yaml` (chain, settings, `results:` entry) and the runner | later |
| `research/` | `eval.py` (`ID_FIELDS = ["deduction_id"]`), labels, `results.json`, `scorecard.md`, `decision_note.md`, experiments | later |
| `tests/` | Contract tests, config tests (`test_statement3_schema.py`), generator and validator tests, integration and data-rules conformance tests | built |
| `conftest.py` (root) | Shared pytest fixtures for `tests/` and every `blocks/*/test_block.py`: `make_ctx`, `write_csv`, `load_config`, `layer_settings`, and the `s3_small` / `judge_style` DATA_DIR fixtures, built deterministically at test time (spec 02, decision D2-8) | built |
| `usecase/config/` | Use-case settings consumed by generic blocks: `statement3_schema.yaml`, `notes_lexicon.yaml`, `statement3_data_layers.yaml` | built |
| `demo/` | Optional UI. Frameworks allowed. Not part of the judge-facing pipeline | later |
| `docs/shelfguard/` | Source documents, `decisions.md` (decision log), `conflicts.md` (PRD vs official documents), `mentor_questions.md` | built |
| `.kiro/specs/` | `shelfguard/` (master spec), `01-data-foundation/` and later numbered specs | built |

## Data output layout [PROPOSED, spec 01]
- `OUT/` = **binding DATA_DIR only**: the prescribed CSVs, `agreements/*.md`, `meta.json`, `_key/`.
- `OUT/../<seed folder>_raw/` = optional simulated source-system events. These live **outside** DATA_DIR.
  The system never reads them, and the judges never receive them.

## Block rules [MANDATORY]
- One function per block, with typed input, output and settings.
- Blocks import only `contract.*`, the standard library, allowed third-party libraries and their own
  helpers (`from .x import y`). They never import each other. `usecase.yaml` links them.
- Code two blocks both need is **copied** into each, or the two stages become one block, with the reason in
  the decision note.
- A block's name and manifest describe a **reusable job**, not our data.

## Block split [PROPOSED; stage 1 refined by spec 02]
The master spec named stage 1 `ingest_validate` + `compute_kpis`. Spec 02 split these into single-job
blocks so each is reusable on its own. The reason is recorded in `docs/shelfguard/decisions.md`.

| Stage | Block | Reusable job | Model? | Status |
|-------|-------|--------------|--------|--------|
| 1 | `capture_raw` | Files to a verbatim raw layer with lineage and verbatim evidence ids | no | built |
| 1 | `standardize_tables` | Schema-driven typing, format, reference and ownership checks; key-defect quarantine | no | built |
| 1 | `interpret_field_notes` | Lexicon-based notes reading; one-way checkbox override; review flags | no | in progress |
| 1 | `store_observations` | Store-month visit observations and the weekly sales panel | no | spec 02 |
| 1 | `promotion_kpis` | Coverage, store compliance inputs, compliance rate (fractions), weekly promotion sales | no | spec 02 |
| 1 | `data_quality_report` | Merge issues, link affected deductions structurally, summary | no | spec 02 |
| 2 | `extract_terms` | Contract text to typed terms with quotes | optional, with repair | spec 03 |
| 2 | `resolve_amendments` | Base plus amendments to effective terms with provenance | no | spec 03 |
| 2 | `build_graph` | Clean entities and terms to a knowledge graph | no | spec 03 |
| 3 | `match_records` | Messy references to contract ids (exact, fuzzy or model) | optional | spec 04 |
| 4 | `investigate_proof` | Ordered rules, plus an agent for unclear cases, giving finding, amount and evidence | yes, for unclear cases | spec 04 |
| 5 | `prepare_evidence` | Verified citations for a finding | no | spec 04 |
| 5 | `controlled_file` | Limit routing plus an evidence pack in the outbox (dry run: planned only) | no | spec 04 |
| 6 | `track_outcomes` | Ledger of actions and status | no | spec 04 |

Every block folder also holds a private `quality.py` (the `QualityIssue` model). It is copied, not
shared, because blocks may not import each other (spec 02, D2-6).

## Naming
- snake_case block folders. The manifest `name` equals the folder name.
- Spec folders are numbered by phase: `01-data-foundation`, `02-...`.
