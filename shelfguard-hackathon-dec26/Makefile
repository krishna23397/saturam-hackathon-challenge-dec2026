# ShelfGuard commands (handbook section 3). Run from this folder inside WSL.
PY := .venv/bin/python
SEED ?= 1
OUT ?= data/out/seed$(SEED)
DATA_DIR ?= data/out/seed1

.PHONY: setup check check-slow format data validate fixtures eval demo dashboard snapshot clean \
	hook-regression hook-eval-audit hook-security

setup:
	@if command -v uv >/dev/null 2>&1; then \
		uv venv .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt; \
	else \
		echo "uv not found: falling back to python3 -m venv + pip"; \
		python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt; \
	fi

check:
	$(PY) -m ruff format --check .
	$(PY) -m ruff check .
	$(PY) -m mypy
	$(PY) -m contract.checks.contract_check blocks
	$(PY) -m contract.checks.manifest_check blocks
	$(PY) -m pytest

# Statement-scale performance checks (spec 02 task 2.12); kept out of `make check` to keep it fast.
check-slow:
	$(PY) -m pytest -m slow -s

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

data:
	$(PY) -m data.generate --seed $(SEED) --out $(OUT)

# Independent audit of a data folder (full mode needs the sibling <dir>_raw folder).
validate:
	$(PY) -m data.validate $(DATA_DIR) --strict

fixtures:
	$(PY) -m data.fixtures

# Dry runs only: nothing is written to the outbox (spec 06 DA-R6). Scores when DATA_DIR/_key exists.
eval:
	$(PY) -m research.eval $(DATA_DIR)

demo:
	$(PY) -m usecase.demo $(DATA_DIR)

# Optional enterprise UI (spec 08). Not part of eval: it only reads one dry run's outputs.
PORT ?= 8765
dashboard:
	$(PY) -m demo.server $(DATA_DIR) --port $(PORT)

snapshot:
	$(PY) -m demo.snapshot $(DATA_DIR)

# Manual hook checks (phase 9), also reachable from chat with sg:regression / sg:eval-audit / sg:security.
hook-regression:
	$(PY) scripts/kiro_hooks.py regression

hook-eval-audit:
	DATA_DIR=$(DATA_DIR) $(PY) scripts/kiro_hooks.py eval-audit

hook-security:
	$(PY) scripts/kiro_hooks.py security

clean:
	rm -rf .mypy_cache .ruff_cache .pytest_cache
