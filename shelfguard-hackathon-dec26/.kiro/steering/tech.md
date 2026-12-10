---
inclusion: always
---

# Tech stack and standards

Status: **local build**. The Bitbucket starter is not available, so `contract/` is our stand-in, built
from handbook section 4 (spec design D-1). Blocks import only from `contract/`, so the real starter can
replace it later (task 7.3). Until then, treat `contract/` as frozen once Phase 0 is done: change it only
by a deliberate spec decision, never as a shortcut inside a block task.

Environment: WSL Python 3.12.3. `uv` is not installed, so `make setup` falls back to `python3 -m venv
.venv` plus pip with pinned versions. Install `uv` before hand-in.

## Stack [MANDATORY]
- Python **3.11 or later**, environment managed with **uv**. `make setup` creates it.
- Typed Python. Format, lint and type checks, block tests, the contract test and the manifest check all run
  in `make check`.
- Commands: `make check`, `make data SEED=n OUT=dir`, `make eval DATA_DIR=dir`, `make demo DATA_DIR=dir`.
- No agent framework inside `blocks/`. A framework is allowed only in `demo/`.
- Inside blocks, any library is fine except agent frameworks and clients for databases, the network or
  model providers. Local embeddings, fuzzy matching (for example rapidfuzz) and local vector indexes are
  fine.
- [PROPOSED] Pin new dependencies exactly, and add them through the starter's dependency file only.

## Starter contract (`contract/`): do not change [MANDATORY]
The handbook says `contract/` holds the block interface, manifest format, model interface, agent loop
helper, graph, data store, run record and scoring helpers. If one looks wrong, tell the mentor. Do not
edit it.

## Models [MANDATORY]
- Use models only through the repo's model interface (the adapters in `contract/`). Never import a provider
  SDK in a block.
- Available: **Claude Sonnet 5.5** (AWS Bedrock) and **GPT-6.2-Sol** (Azure AI), with connection details
  from cloud ops. Other providers are allowed only through the model interface and within the spending
  limit.
- Leave temperature at the provider default, because Sonnet 5.5 rejects other values. Run model-based
  comparisons **2 or 3 times** and report the spread.
- Set model prices in `.env` so cost per run is correct. Each run appends a line to `runs/spend.csv`.
- Tests use the repo's **scripted fake model**. They never need a key.

## Configurable settings [CONFIG] (in usecase.yaml or meta.json, never hard-coded)
- `auto_file_limit_inr` (from meta.json params, 200000)
- matching method (`exact` | `fuzzy` | `model`), fuzzy score threshold, fuzzy tie margin
- agent caps: max agent cases per run, max steps per case, token or cost budget per case and per run,
  wall-clock timeout per case
- model choice per step (small and large split, if adopted)
- dry-run flag, outbox path, approve mode (handled by the runner)

## Budgets [MANDATORY]
- A full `make eval` should take under **30 minutes**. `make data` must take under **10 minutes**.
- Agent cases cost 25 to 60 seconds and $0.05 to $0.10 each (handbook trial numbers). Rules settle the
  clear cases, and only unclear ones go to the agent, with a per-run cap.

## Reuse from the Desk repo (parent folder)
`../desk/` is a different project (Meridian Desk). **Do not import it.** You may copy and adapt patterns
into a block's own folder: the safe calculator, permission policy, red-team cases and budget meter. Desk's
`llm.py` and MCP clients break the block contract, so they must stay out of `blocks/`.
