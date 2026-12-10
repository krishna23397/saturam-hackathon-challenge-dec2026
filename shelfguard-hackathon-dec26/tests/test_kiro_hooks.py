"""Phase 9: the hook script parses IDE paths, asks before protected edits and stays quiet otherwise."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent


def hooks() -> ModuleType:
    spec = importlib.util.spec_from_file_location("kiro_hooks", ROOT / "scripts" / "kiro_hooks.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


UNC = "\\\\wsl.localhost\\Ubuntu\\home\\u\\repo\\shelfguard-hackathon-dec26\\"


def test_ide_paths_map_to_the_shelfguard_folder() -> None:
    h = hooks()
    assert h.rel(UNC + "blocks\\match_deductions\\block.py") == "blocks/match_deductions/block.py"
    assert h.rel("/home/u/repo/shelfguard-hackathon-dec26/contract/store.py") == "contract/store.py"
    assert h.rel("C:\\elsewhere\\file.py") is None


@pytest.mark.parametrize(
    ("path", "asks"),
    [
        ("contract/store.py", True),
        (".kiro/steering/business-rules.md", True),
        ("data/out/seed1/_key/answer_key.json", True),
        ("data/out/seed1/meta.json", True),
        ("tests/golden_rules.json", True),
        ("blocks/match_deductions/block.py", False),
        ("demo/views.py", False),
    ],
)
def test_guard_asks_only_for_protected_files(
    path: str, asks: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    hooks().guard({"tool": "str_replace", "input": {"path": UNC + path.replace("/", "\\")}})
    out = capsys.readouterr().out.strip()
    if asks:
        assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "ask"
    else:
        assert out == ""


def test_guard_flags_a_financial_limit_edit_in_config(capsys: pytest.CaptureFixture[str]) -> None:
    hooks().guard({"path": UNC + "usecase\\config\\x.yaml", "newStr": "auto_file_limit_inr: 300000"})
    assert "financial-limit" in capsys.readouterr().out


def test_prompt_without_keyword_does_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    assert hooks().prompt({"prompt": "please refactor the analyst view"}) == 0
    assert capsys.readouterr().out == ""


def test_block_test_ignores_payloads_without_a_block_file(capsys: pytest.CaptureFixture[str]) -> None:
    assert hooks().block_test({"path": UNC + "demo\\views.py"}) == 0
    assert "nothing to do" in capsys.readouterr().out


def test_security_scan_finds_no_secret_in_the_repo(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The scan itself (sub-checks skipped): marked test fakes pass, real-looking keys would not."""
    h = hooks()
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], title: str) -> int:  # skip the sub-checks; only the scan is under test
        calls.append(cmd)
        return 0

    monkeypatch.setattr(h, "run", fake_run)
    assert h.security() == 0
    assert "0 possible secrets" in capsys.readouterr().out
    assert calls  # the contract and test sub-checks were still requested


def test_every_action_is_offline_and_never_commits() -> None:
    text = (ROOT / "scripts" / "kiro_hooks.py").read_text(encoding="utf-8")
    assert '"MODEL_PROVIDER": ""' in text
    for forbidden in ('"commit"', '"push"', '"add"', "--no-dry-run", "ruff format .", "--fix"):
        assert forbidden not in text, forbidden
