"""Typed generator config with the statement's minimums as guards (spec 01 task 1.4, DF-R15)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

CONFIG_PATH = Path(__file__).parent / "generator_config.yaml"

# Statement 3 p3: exact planted counts, 600 deductions, the INR 2,00,000 limit and the 80% / 30% minimums.
STATEMENT_PLANTED: dict[str, int] = {
    "duplicate": 20,
    "outside_dates": 20,
    "wrong_stores": 20,
    "below_compliance": 20,
    "over_fee": 40,
    "no_agreement": 15,
    "insufficient_evidence": 10,
}
DEDUCTIONS = 600
AUTO_FILE_LIMIT_INR = 200000
DISPUTABLE_GROUPS = ("duplicate", "outside_dates", "wrong_stores", "below_compliance", "over_fee")
LANGUAGES = ("en", "mixed", "broken", "ta")


class GeneratorConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    retailers: int = Field(8, ge=8, le=10)
    stores: int = Field(480, ge=400)
    products: int = Field(160, ge=150)
    agreements_target: int = Field(175, ge=120)
    window_months: int = Field(12, ge=8, le=18)
    as_of_months: list[str] = Field(default_factory=lambda: ["2026-10", "2026-11"])
    baseline_weeks: int = Field(10, ge=8)
    deductions: int = DEDUCTIONS
    planted: dict[str, int] = Field(default_factory=lambda: dict(STATEMENT_PLANTED))
    auto_file_limit_inr: int = AUTO_FILE_LIMIT_INR
    over_limit: dict[str, int] = Field(
        default_factory=lambda: {
            "duplicate": 3,
            "outside_dates": 3,
            "wrong_stores": 2,
            "below_compliance": 3,
            "over_fee": 3,
        }
    )
    min_no_promo_share: float = Field(0.30, ge=0.30, le=1.0)
    min_within_limit_share: float = Field(0.80, ge=0.80, le=1.0)
    visits_min: int = Field(3000, ge=3000)
    background_cells: int = Field(500, ge=0)
    notes_mix: dict[str, float] = Field(
        default_factory=lambda: {"en": 0.5, "mixed": 0.2, "broken": 0.2, "ta": 0.1}
    )
    notes_missing_share: float = Field(0.2, ge=0.05, le=0.5)
    decisive_notes_languages: list[str] = Field(default_factory=lambda: list(LANGUAGES))
    two_promotions: int = Field(4, ge=4)
    amended_share: float = Field(0.12, ge=0.10, le=0.5)
    dispute_events: bool = False
    pos_daily_raw: Literal["promoted_only", "none"] = "promoted_only"
    max_attempts: int = Field(6, ge=1, le=20)

    @model_validator(mode="after")
    def _statement_rules(self) -> GeneratorConfig:
        if self.deductions != DEDUCTIONS:
            raise ValueError(f"deductions must be {DEDUCTIONS} (Statement 3 p3)")
        if self.planted != STATEMENT_PLANTED:
            raise ValueError(f"planted counts are fixed by Statement 3: {STATEMENT_PLANTED}")
        if self.auto_file_limit_inr != AUTO_FILE_LIMIT_INR:
            raise ValueError("auto_file_limit_inr must be 200000 (Statement 3 p3)")
        if not set(self.over_limit) <= set(DISPUTABLE_GROUPS):
            raise ValueError(f"over_limit keys must be among {DISPUTABLE_GROUPS}")
        disputable = sum(self.planted[g] for g in DISPUTABLE_GROUPS)
        within = disputable - sum(self.over_limit.values())
        if within < self.min_within_limit_share * disputable:
            raise ValueError(f"only {within} of {disputable} invalid/partial would be within the limit")
        if any(v < 0 or v > self.planted[g] for g, v in self.over_limit.items()):
            raise ValueError("over_limit counts must fit inside their planted group")
        if self.over_limit.get("over_fee", 0) < 1:
            raise ValueError("at least one over-limit partial is needed (boundary disputable = 200001)")
        if set(self.notes_mix) != set(LANGUAGES) or abs(sum(self.notes_mix.values()) - 1.0) > 1e-9:
            raise ValueError(f"notes_mix needs {LANGUAGES} summing to 1")
        if not self.decisive_notes_languages or not set(self.decisive_notes_languages) <= set(LANGUAGES):
            raise ValueError(f"decisive_notes_languages must be a non-empty subset of {LANGUAGES}")
        for month in self.as_of_months:
            if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
                raise ValueError(f"as_of_months entries are YYYY-MM, got {month!r}")
        if not self.as_of_months:
            raise ValueError("as_of_months must not be empty")
        return self


def load_config(path: Path | None = None) -> GeneratorConfig:
    data = yaml.safe_load((path or CONFIG_PATH).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError("generator config must be a mapping")
    return GeneratorConfig.model_validate(data)
