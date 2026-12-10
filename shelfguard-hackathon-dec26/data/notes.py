"""Rep-note phrase pools and exact category lookup (spec 01 design D1-4, DF-R6.4, DF-R20).

Every generated note is a pool phrase with a small seeded variation (case, a doubled space, trailing
punctuation). `normalise` removes exactly those variations, so the category of any generated note is
found by exact lookup. A note that is not in the pool has no category: the validator reports it.
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

NOTES_DIR = Path(__file__).parent / "templates" / "notes"
CATEGORIES = ("positive", "negative_display", "negative_price", "stock", "unrelated", "ambiguous")
LANGUAGES = ("en", "mixed", "broken", "ta")
_PUNCT = re.compile(r"[!-/:-@\[-`{-~]")  # ASCII punctuation only; Tamil marks are kept
_SPACE = re.compile(r"\s+")


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).lower()
    return _SPACE.sub(" ", _PUNCT.sub(" ", text)).strip()


@dataclass(frozen=True)
class NotePools:
    phrases: dict[str, dict[str, tuple[str, ...]]]
    index: dict[str, tuple[str, str]]

    def options(self, language: str, category: str) -> tuple[str, ...]:
        return self.phrases[language][category]

    def classify(self, text: str) -> tuple[str, str] | None:
        """(language, category) of a generated note, or None when it is not a pool phrase."""
        return self.index.get(normalise(text))


@lru_cache(maxsize=2)
def load_note_pools(root: Path = NOTES_DIR) -> NotePools:
    phrases: dict[str, dict[str, tuple[str, ...]]] = {}
    index: dict[str, tuple[str, str]] = {}
    for language in LANGUAGES:
        data = yaml.safe_load((root / f"{language}.yaml").read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError(f"{language}.yaml must be a mapping")
        phrases[language] = {}
        for category in CATEGORIES:
            items = data.get(category)
            if not isinstance(items, list) or not items or not all(isinstance(x, str) for x in items):
                raise ValueError(f"{language}.yaml: {category} needs a non-empty list of phrases")
            phrases[language][category] = tuple(items)
            for phrase in items:
                key = normalise(phrase)
                if key in index and index[key] != (language, category):
                    raise ValueError(f"note {phrase!r} is in two categories: {index[key]} and {category}")
                index[key] = (language, category)
    return NotePools(phrases, index)


def vary(phrase: str, rng: random.Random) -> str:
    """A seeded surface variation that `normalise` undoes."""
    roll = rng.random()
    if roll < 0.45:
        text = phrase
    elif roll < 0.75:
        text = phrase[:1].upper() + phrase[1:]
    elif roll < 0.85:
        text = phrase.upper()
    else:
        text = phrase.replace(" ", "  ", 1)
    return text + rng.choice(["", "", "", ".", "!", " .."])
