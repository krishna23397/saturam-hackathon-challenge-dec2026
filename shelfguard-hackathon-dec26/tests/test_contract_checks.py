"""The contract test and manifest check catch violations and accept a clean block (spec task 0.3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from contract.checks import contract_check, manifest_check

GOOD_BLOCK = """
from contract.block import BlockInput, BlockOutput, BlockResult, BlockSettings, Context
from .helpers import double


class In(BlockInput):
    value: int


class Out(BlockOutput):
    value: int


class Cfg(BlockSettings):
    factor: int = 2


def run(inp: In, settings: Cfg, ctx: Context) -> BlockResult[Out]:
    return BlockResult(Out(value=double(inp.value)), ctx.new_record("good_block"))
"""

GOOD_MANIFEST = """
name: good_block
version: "0.1.0"
summary: Doubles an integer value so the checks have a clean example block.
use_when: ["You need a number doubled."]
not_when: ["The value is not an integer."]
inputs: {value: int}
outputs: {value: int}
settings:
  factor: {type: int, default: 2, description: Multiplier.}
reads: []
writes: []
needs_approval: false
dry_run: Pure computation; dry run and live run behave the same.
model_use: {uses_model: false, purpose: none, expected_cost: "0"}
failure_mode: Raises a validation error on bad input.
"""


def make_block(root: Path, name: str, code: str, manifest: str | None = GOOD_MANIFEST) -> Path:
    block = root / name
    block.mkdir(parents=True)
    (block / "block.py").write_text(code, encoding="utf-8")
    (block / "helpers.py").write_text("def double(x: int) -> int:\n    return x * 2\n", encoding="utf-8")
    (block / "test_block.py").write_text("import os\nos.environ.get('X')\n", encoding="utf-8")
    if manifest is not None:
        (block / "manifest.yaml").write_text(manifest, encoding="utf-8")
    return block


def test_clean_block_passes_both_checks(tmp_path: Path) -> None:
    make_block(tmp_path, "good_block", GOOD_BLOCK)
    assert contract_check.check_blocks(tmp_path) == []
    assert manifest_check.main([str(tmp_path)]) == 0
    assert contract_check.main([str(tmp_path)]) == 0


@pytest.mark.parametrize(
    ("snippet", "expected"),
    [
        ("import os\nKEY = os.environ['MODEL_KEY']\n", "reads environment: os.environ"),
        ("import os as o\nKEY = o.getenv('MODEL_KEY')\n", "reads environment: os.getenv"),
        ("from os import getenv\n", "reads environment: os.getenv"),
        ("import sqlite3\n", "forbidden import: sqlite3"),
        ("import requests\n", "forbidden import: requests"),
        ("from urllib.request import urlopen\n", "forbidden import: urllib.request"),
        ("import boto3\n", "forbidden import: boto3"),
        ("from openai import OpenAI\n", "forbidden import: openai"),
        ("from langgraph.graph import StateGraph\n", "forbidden import: langgraph.graph"),
        ("from blocks.other_block.block import run\n", "imports another block: blocks.other_block.block"),
        ("from ..other_block import block\n", "relative import outside the block folder"),
        ("m = __import__('socket')\n", "dynamic import via __import__"),
    ],
)
def test_contract_check_flags_violations(tmp_path: Path, snippet: str, expected: str) -> None:
    make_block(tmp_path, "bad_block", snippet + GOOD_BLOCK)
    messages = [v.message for v in contract_check.check_blocks(tmp_path)]
    assert expected in messages
    assert contract_check.main([str(tmp_path)]) == 1


def test_violation_in_helper_module_is_caught(tmp_path: Path) -> None:
    block = make_block(tmp_path, "good_block", GOOD_BLOCK)
    (block / "helpers.py").write_text("import httpx\n", encoding="utf-8")
    assert [v.message for v in contract_check.check_blocks(tmp_path)] == ["forbidden import: httpx"]


def test_empty_blocks_folder_passes(tmp_path: Path) -> None:
    assert contract_check.main([str(tmp_path)]) == 0
    assert manifest_check.main([str(tmp_path / "missing")]) == 0


def test_manifest_check_reports_missing_files_and_keys(tmp_path: Path) -> None:
    make_block(tmp_path, "good_block", "def not_run() -> None: ...\n", manifest=None)
    problems = manifest_check.check_block(tmp_path / "good_block")
    assert "good_block: block.py has no top-level run() function" in problems
    assert "good_block: missing manifest.yaml" in problems


SUMMARY = "Doubles an integer value so the checks have a clean example block."
SETTING = "{type: int, default: 2, description: Multiplier.}"
NOT_WHEN = 'not_when: ["The value is not an integer."]'

# (old text, new text, expected problem)
THIN_MANIFESTS = [
    ("name: good_block", "name: other", "must equal folder"),
    ("needs_approval: false\n", "", "missing key: needs_approval"),
    (SUMMARY, "Doubles.", "summary is too short"),
    (NOT_WHEN, "not_when: []", "not_when needs"),
    (SETTING, "{type: int}", "setting factor"),
    ('expected_cost: "0"', 'cost: "0"', "model_use needs"),
]


@pytest.mark.parametrize(("old", "new", "expected"), THIN_MANIFESTS)
def test_manifest_check_rejects_thin_manifests(tmp_path: Path, old: str, new: str, expected: str) -> None:
    assert old in GOOD_MANIFEST
    make_block(tmp_path, "good_block", GOOD_BLOCK, manifest=GOOD_MANIFEST.replace(old, new))
    problems = manifest_check.check_block(tmp_path / "good_block")
    assert any(expected in p for p in problems), problems
    assert manifest_check.main([str(tmp_path)]) == 1
