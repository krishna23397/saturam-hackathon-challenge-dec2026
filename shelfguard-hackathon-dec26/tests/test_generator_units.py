"""Fast generator tests (spec 01 tasks 1.4, 1.7, 1.13): config guards, note pools, robustness fixtures."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from data.config import GeneratorConfig, load_config
from data.docparse import ParseError, parse_agreement, parse_document
from data.fixtures import AMENDMENT_FEES, build
from data.notes import CATEGORIES, LANGUAGES, load_note_pools, normalise, vary
from data.oracle_io import effective_terms
from data.world.mdm import blocklisted, load_names

LEXICON = Path(__file__).parents[1] / "usecase" / "config" / "notes_lexicon.yaml"


def test_default_config_loads_and_meets_statement_minimums() -> None:
    cfg = load_config()
    assert cfg.deductions == 600 and cfg.auto_file_limit_inr == 200000
    assert cfg.stores >= 400 and cfg.products >= 150 and cfg.agreements_target >= 120
    disputable = 120
    assert disputable - sum(cfg.over_limit.values()) >= 96


@pytest.mark.parametrize(
    "change",
    [
        {"stores": 399},
        {"products": 149},
        {"visits_min": 2999},
        {"deductions": 601},
        {"auto_file_limit_inr": 250000},
        {"min_no_promo_share": 0.29},
        {"min_within_limit_share": 0.79},
        {"planted": {"duplicate": 19}},
        {"over_limit": {"over_fee": 30}},
        {"over_limit": {"duplicate": 13, "over_fee": 12}},
        {"notes_mix": {"en": 1.0}},
        {"decisive_notes_languages": ["fr"]},
        {"unknown_setting": 1},
    ],
)
def test_config_rejects_values_below_the_statement(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        GeneratorConfig.model_validate(change)


def test_note_pools_cover_every_language_and_category_without_clashes() -> None:
    pools = load_note_pools()
    for language in LANGUAGES:
        for category in CATEGORIES:
            assert pools.options(language, category), (language, category)
    rng = random.Random(3)
    for language in LANGUAGES:
        for category in CATEGORIES:
            for phrase in pools.options(language, category):
                for _ in range(5):
                    assert pools.classify(vary(phrase, rng)) == (language, category)


def test_note_pools_are_independent_of_the_runtime_lexicon() -> None:
    """DF-R20: at least 20% of decisive negative phrasings are absent from notes_lexicon.yaml."""
    lexicon = yaml.safe_load(LEXICON.read_text(encoding="utf-8"))
    patterns = [normalise(str(e["pattern"])) for e in lexicon["entries"]]
    pools = load_note_pools()
    negatives = [
        p
        for lang in LANGUAGES
        for cat in ("negative_display", "negative_price")
        for p in pools.options(lang, cat)
    ]
    absent = [p for p in negatives if not any(pattern in normalise(p) for pattern in patterns)]
    assert len(absent) >= 0.2 * len(negatives), absent


def test_fictional_names_pass_the_real_name_blocklist() -> None:
    names = load_names()
    for text in names["retailers"] + [b for spec in names["categories"].values() for b in spec["brands"]]:
        assert not blocklisted(text, names["blocklist"]), text
    assert blocklisted("Big Bazaar Express", names["blocklist"]) == ["Big Bazaar"]


def test_robustness_fixtures_raise_the_expected_error(tmp_path: Path) -> None:
    out = build(tmp_path / "robustness")
    expected = json.loads((out / "malformed" / "expected.json").read_text(encoding="utf-8"))
    assert len(expected) >= 15
    for name, outcome in expected.items():
        text = (out / "malformed" / f"{name}.md").read_text(encoding="utf-8")
        with pytest.raises(ParseError, match=outcome["match"]):
            parse_agreement(text)


def test_amendments_1_to_10_apply_in_numeric_order(tmp_path: Path) -> None:
    out = build(tmp_path / "robustness") / "amendments_1_to_10"
    docs = {
        p.stem: parse_document(p.stem, p.read_text(encoding="utf-8"))
        for p in (out / "agreements").glob("*.md")
    }
    terms = effective_terms(docs, {})
    assert terms["A900"].amendments == list(range(1, 11))
    assert terms["A900"].monthly_fee == AMENDMENT_FEES[-1]  # amendment 10 wins, not amendment 9
    assert terms["A900"].provenance["monthly_fee"] == "A900_amend_10"


def test_fixtures_never_land_in_a_data_folder(tmp_path: Path) -> None:
    out = build(tmp_path / "robustness")
    assert out.name == "robustness" and not (out / "deductions.csv").exists()
