"""ShelfGuard runner: every block in order over one DATA_DIR (spec 06 DA-R6, handbook section 3).

The runner is the only place that builds the context (data store, graph, model, outbox) and loads
settings from usecase/config. Blocks never see each other. A failing stage is recorded and the run
continues, so earlier outputs are kept and the run is marked incomplete (handbook section 5.3).

Dry run is the default: nothing is written to the outbox. The model defaults to the offline model, whose
calls fail cleanly so every model-assisted step takes its deterministic fallback.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

import yaml

from blocks.build_evidence_pack.block import EvidencePackInput, EvidencePackSettings
from blocks.build_evidence_pack.block import run as build_packs
from blocks.build_graph.block import BuildGraphInput, BuildGraphSettings
from blocks.build_graph.block import run as build_graph
from blocks.capture_raw.block import CaptureRawInput, CaptureRawSettings
from blocks.capture_raw.block import run as capture
from blocks.data_quality_report.block import DataQualityInput, DataQualitySettings
from blocks.data_quality_report.block import run as quality_report
from blocks.decide_findings.block import DecideInput, DecideSettings
from blocks.decide_findings.block import run as decide
from blocks.extract_terms.block import ExtractTermsInput, ExtractTermsSettings
from blocks.extract_terms.block import run as extract
from blocks.file_disputes.block import FileInput, FileSettings
from blocks.file_disputes.block import run as file_disputes
from blocks.interpret_field_notes.block import InterpretInput, InterpretSettings
from blocks.interpret_field_notes.block import run as interpret
from blocks.investigate_evidence.block import Budgets, InvestigateInput, InvestigateSettings
from blocks.investigate_evidence.block import run as investigate
from blocks.match_deductions.block import MatchInput, MatchSettings
from blocks.match_deductions.block import run as match
from blocks.promotion_kpis.block import PromotionKpisInput, PromotionKpisSettings
from blocks.promotion_kpis.block import run as promotion_kpis
from blocks.resolve_amendments.block import ResolveAmendmentsInput, ResolveAmendmentsSettings
from blocks.resolve_amendments.block import run as resolve
from blocks.standardize_tables.block import StandardizeInput, StandardizeSettings
from blocks.standardize_tables.block import run as standardize
from blocks.store_observations.block import StoreObservationsInput, StoreObservationsSettings
from blocks.store_observations.block import run as observe
from blocks.track_outcomes.block import OutcomeInput, OutcomeSettings
from blocks.track_outcomes.block import run as track
from blocks.verify_evidence.block import VerifyInput, VerifySettings
from blocks.verify_evidence.block import run as verify
from contract.block import BlockResult, Context
from contract.graph import Graph
from contract.model import ModelClient, load_model
from contract.outbox import Outbox
from contract.store import DataStore

CONFIG_DIR = Path(__file__).resolve().parent / "config"
DATA_TABLES = ["retailers", "stores", "products", "deductions", "visits", "sales_weekly"]
ISSUE_TABLES = [
    "issues_capture_raw",
    "issues_standardize_tables",
    "issues_interpret_field_notes",
    "issues_store_observations",
    "issues_promotion_kpis",
]
DEFAULT_LIMIT = Decimal(200000)


def load_config(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((CONFIG_DIR / name).read_text(encoding="utf-8"))
    return data


def layer_settings(block: str) -> dict[str, Any]:
    """One block's section of statement3_data_layers.yaml, with its lexicon file inlined."""
    section = dict(load_config("statement3_data_layers.yaml")[block])
    lexicon_file = section.pop("lexicon_file", None)
    if lexicon_file:
        section["lexicon"] = load_config(str(lexicon_file))
    return section


@dataclass
class PipelineRun:
    ctx: Context
    results: dict[str, BlockResult[Any]] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    timings: dict[str, float] = field(default_factory=dict)  # seconds per stage (spec 07 D7-6)
    runtime_s: float = 0.0
    auto_file_limit_inr: Decimal = DEFAULT_LIMIT

    @property
    def model_calls(self) -> int:
        return sum(r.record.model_calls for r in self.results.values())

    @property
    def cost_usd(self) -> float:
        return round(sum(r.record.cost_usd for r in self.results.values()), 6)

    @property
    def complete(self) -> bool:
        if self.errors:
            return False
        return all(getattr(r.output, "complete", True) is not False for r in self.results.values())


def _limit(ctx: Context, errors: list[str]) -> Decimal:
    """The auto-filing limit from meta.json params (via clean.run_meta); the statement value if absent."""
    if ctx.store.has("clean", "run_meta"):
        params = (ctx.store.get("clean", "run_meta") or [{}])[0].get("params") or {}
        if "auto_file_limit_inr" in params:
            try:
                value = Decimal(str(params["auto_file_limit_inr"]))
                if value > 0:
                    return value
            except InvalidOperation:
                pass
            errors.append("meta.json params.auto_file_limit_inr is not a positive number; using 200000")
            return DEFAULT_LIMIT
    errors.append("meta.json params.auto_file_limit_inr missing; using the statement value 200000")
    return DEFAULT_LIMIT


def run_pipeline(
    data_dir: str | Path,
    *,
    dry_run: bool = True,
    outbox_dir: str | Path | None = None,
    model: ModelClient | None = None,
    provider: str | None = None,
    env: Mapping[str, str] | None = None,
    match_strategy: Literal["exact", "fuzzy", "model"] = "exact",
    counterfactual_triage: bool = True,
    agent_budgets: dict[str, Any] | None = None,
    clock: Callable[[], float] = time.perf_counter,
) -> PipelineRun:
    """Run every stage in order. Never raises for a failing stage: the error is recorded instead."""
    started = clock()
    data_dir = Path(data_dir)
    outbox = Outbox(outbox_dir or Path("outbox") / data_dir.name, dry_run=dry_run)
    ctx = Context(
        store=DataStore(data_dir),
        graph=Graph(),
        model=model if model is not None else load_model(provider, env),
        outbox=outbox,
        dry_run=dry_run,
        run_id=data_dir.name,
    )
    run = PipelineRun(ctx=ctx)

    def stage(name: str, call: Callable[[], BlockResult[Any]]) -> None:
        begun = clock()
        try:
            run.results[name] = call()
        except Exception as exc:  # a stage failure must not lose earlier outputs
            run.errors.append(f"{name}: {type(exc).__name__}: {exc}")
        run.timings[name] = round(clock() - begun, 3)

    stage(
        "capture_raw",
        lambda: capture(
            CaptureRawInput(tables=DATA_TABLES, document_folders=["agreements"]),
            CaptureRawSettings.model_validate(layer_settings("capture_raw")),
            ctx,
        ),
    )
    stage(
        "standardize_tables",
        lambda: standardize(
            StandardizeInput(tables=DATA_TABLES),
            StandardizeSettings.model_validate(load_config("statement3_schema.yaml")),
            ctx,
        ),
    )
    limit = run.auto_file_limit_inr = _limit(ctx, run.errors)
    stage(
        "interpret_field_notes",
        lambda: interpret(
            InterpretInput(), InterpretSettings.model_validate(layer_settings("interpret_field_notes")), ctx
        ),
    )
    stage("extract_terms", lambda: extract(ExtractTermsInput(), ExtractTermsSettings(), ctx))
    stage("resolve_amendments", lambda: resolve(ResolveAmendmentsInput(), ResolveAmendmentsSettings(), ctx))
    stage(
        "store_observations",
        lambda: observe(
            StoreObservationsInput(),
            StoreObservationsSettings.model_validate(layer_settings("store_observations")),
            ctx,
        ),
    )
    stage(
        "promotion_kpis",
        lambda: promotion_kpis(
            PromotionKpisInput(), PromotionKpisSettings.model_validate(layer_settings("promotion_kpis")), ctx
        ),
    )
    stage("match_deductions", lambda: match(MatchInput(), MatchSettings(strategy=match_strategy), ctx))
    stage("decide_findings", lambda: decide(DecideInput(), DecideSettings(auto_file_limit_inr=limit), ctx))
    stage("build_graph", lambda: build_graph(BuildGraphInput(), BuildGraphSettings(), ctx))
    stage(
        "investigate_evidence",
        lambda: investigate(
            InvestigateInput(),
            InvestigateSettings(
                auto_file_limit_inr=limit,
                counterfactual_triage=counterfactual_triage,
                prices_verified=bool(getattr(getattr(ctx.model, "config", None), "prices_verified", False)),
                budgets=Budgets(**(agent_budgets or {})),
            ),
            ctx,
        ),
    )
    stage(
        "data_quality_report",
        lambda: quality_report(DataQualityInput(issue_tables=ISSUE_TABLES), DataQualitySettings(), ctx),
    )
    stage("build_evidence_pack", lambda: build_packs(EvidencePackInput(), EvidencePackSettings(), ctx))
    stage("verify_evidence", lambda: verify(VerifyInput(), VerifySettings(), ctx))
    stage("file_disputes", lambda: file_disputes(FileInput(), FileSettings(auto_file_limit_inr=limit), ctx))
    stage("track_outcomes", lambda: track(OutcomeInput(), OutcomeSettings(), ctx))
    run.runtime_s = round(clock() - started, 3)
    return run
