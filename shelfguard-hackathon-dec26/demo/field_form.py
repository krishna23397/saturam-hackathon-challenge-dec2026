"""Field executive form (spec 08 EI-R6): agreement-aware visit capture, validation, lexicon preview.

Captures are appended to a local CSV outside DATA_DIR (default `runs/field_capture/visits.csv`, git
ignored). Seed data is never modified and captures never feed the evaluation. The notes preview runs the
real `interpret_field_notes` block on a one-row in-memory context: it is advice, not a finding.
"""

from __future__ import annotations

import csv
import tempfile
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from demo.views import Row

NOTES_MAX = 1000
CAPTURE_COLUMNS = [
    "visit_id",
    "store_id",
    "date",
    "display_present",
    "shelf_share_pct",
    "promo_price_seen",
    "out_of_stock",
    "rep_notes",
    "agreements_shown",
]
DEFAULT_CAPTURE = Path("runs/field_capture/visits.csv")


def active_agreements(terms: list[Row], store_id: str, day: date) -> list[Row]:
    """Agreements (effective terms after amendments) covering the store on that day."""
    out = []
    for t in terms:
        start, end = t.get("start_date"), t.get("end_date")
        if not (isinstance(start, date) and isinstance(end, date)):
            continue
        if store_id in (t.get("store_ids") or []) and start <= day <= end:
            mechanic = str(t.get("mechanic"))
            need = {
                "display": "Display present (end-cap / display unit set up)",
                "shelf_placement": f"Shelf share at or above {t.get('agreed_share_pct')}%",
                "price_cut": "Promotional price on shelf",
            }.get(mechanic, f"Mechanic: {mechanic}")
            out.append(
                {
                    "agreement_id": t["agreement_id"],
                    "mechanic": mechanic,
                    "needs": need,
                    "agreed_share_pct": None
                    if t.get("agreed_share_pct") is None
                    else str(t["agreed_share_pct"]),
                    "promo_code": t.get("promo_code"),
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                }
            )
    return sorted(out, key=lambda a: str(a["agreement_id"]))


def _flag(value: Any) -> bool:
    return value is True or str(value).lower() in ("true", "on", "1", "yes")


def validate(payload: dict[str, Any], known_stores: set[str]) -> tuple[Row | None, list[str]]:
    """Server-side checks (EI-R6.3). Returns the clean row or the list of problems; nothing is written."""
    errors: list[str] = []
    store = str(payload.get("store_id") or "").strip()
    if store not in known_stores:
        errors.append("unknown store id")
    day: date | None = None
    try:
        day = date.fromisoformat(str(payload.get("date") or ""))
    except ValueError:
        errors.append("date must be YYYY-MM-DD")
    share_raw = str(
        payload.get("shelf_share_pct") if payload.get("shelf_share_pct") is not None else ""
    ).strip()
    share: Decimal | None = None
    if share_raw:
        try:
            share = Decimal(share_raw)
            if not share.is_finite() or not Decimal(0) <= share <= Decimal(100):
                errors.append("shelf share must be between 0 and 100")
        except InvalidOperation:
            errors.append("shelf share must be a number")
    notes = str(payload.get("rep_notes") or "")
    if len(notes) > NOTES_MAX:
        errors.append(f"notes are limited to {NOTES_MAX} characters")
    if errors or day is None:
        return None, errors
    return {
        "store_id": store,
        "date": day.isoformat(),
        "display_present": _flag(payload.get("display_present")),
        "shelf_share_pct": None if share is None else str(share),
        "promo_price_seen": _flag(payload.get("promo_price_seen")),
        "out_of_stock": _flag(payload.get("out_of_stock")),
        "rep_notes": notes,  # verbatim, any language
    }, []


def preview(row: Row) -> Row:
    """How the runtime lexicon reads the note: the same block the pipeline runs (advice only)."""
    from blocks.interpret_field_notes.block import InterpretInput, InterpretSettings
    from blocks.interpret_field_notes.block import run as interpret
    from contract.block import Context
    from contract.graph import Graph
    from contract.model import load_model
    from contract.outbox import Outbox
    from contract.store import DataStore
    from usecase.pipeline import layer_settings

    with tempfile.TemporaryDirectory() as tmp:
        ctx = Context(
            store=DataStore(tmp),
            graph=Graph(),
            model=load_model(None, {}),
            outbox=Outbox(Path(tmp) / "outbox", dry_run=True),
            dry_run=True,
            run_id="field_form",
        )
        visit = {
            "visit_id": "PREVIEW",
            "store_id": row["store_id"],
            "date": date.fromisoformat(row["date"]),
            "month": row["date"][:7],
            "display_present": row["display_present"],
            "promo_price_seen": row["promo_price_seen"],
            "out_of_stock": row["out_of_stock"],
            "shelf_share_pct": None if row["shelf_share_pct"] is None else Decimal(row["shelf_share_pct"]),
            "rep_notes": row["rep_notes"],
            "rep_notes_raw": row["rep_notes"],
            "_evidence_id": "PREVIEW",
        }
        ctx.store.put("clean", "visits", [visit])
        interpret(
            InterpretInput(), InterpretSettings.model_validate(layer_settings("interpret_field_notes")), ctx
        )
        out = ctx.store.get("clean", "visits_interpreted")[0]
    return {
        "note_language": out.get("note_language"),
        "note_signals": out.get("note_signals"),
        "note_matched_terms": out.get("note_matched_terms"),
        "note_needs_review": out.get("note_needs_review"),
        "display_effective": out.get("display_effective"),
        "price_effective": out.get("price_effective"),
        "label": "Preview of how the notes lexicon reads this note (advice, not a finding).",
    }


def append_capture(row: Row, agreements: list[Row], path: Path = DEFAULT_CAPTURE) -> str:
    """Append one capture to the local CSV (outside DATA_DIR). Returns the new capture id."""
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.is_file()
    count = 0
    if exists:
        with path.open(encoding="utf-8", newline="") as fh:
            count = max(0, sum(1 for _ in fh) - 1)
    capture_id = f"FC{count + 1:05d}"
    with path.open("a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CAPTURE_COLUMNS)
        if not exists:
            writer.writeheader()
        writer.writerow(
            {
                **row,
                "visit_id": capture_id,
                "shelf_share_pct": row["shelf_share_pct"] or "",
                "agreements_shown": "|".join(str(a["agreement_id"]) for a in agreements),
            }
        )
    return capture_id
