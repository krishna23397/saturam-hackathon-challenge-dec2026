"""results.json in the prescribed shape (handbook section 5.3, Statement 3 p4, spec 06 DA-R5).

{"statement": 3, "records": {"deductions": [...]}, "cost_usd", "runtime_s", "model_calls", "complete",
 "errors"}. Every record has exactly deduction_id, agreement_ids, finding, reason, disputable_amount, route
and evidence [{source, id, quote}]. A deduction without a decision is still written, with route analyst,
finding null and an error, so the file always covers every deduction the data holds.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from usecase.pipeline import PipelineRun

RECORD_KEYS = ("deduction_id", "agreement_ids", "finding", "reason", "disputable_amount", "route", "evidence")
ROUTES = ("auto_filed", "analyst", "none")


def _amount(value: Any) -> int | float:
    d = Decimal(str(value if value not in (None, "") else 0))
    return int(d) if d == d.to_integral_value() else float(round(d, 2))


def _table(run: PipelineRun, layer: str, name: str) -> list[dict[str, Any]]:
    store = run.ctx.store
    return store.get(layer, name) if store.has(layer, name) else []  # type: ignore[arg-type]


def build_results(run: PipelineRun) -> dict[str, Any]:
    errors = list(run.errors)
    findings = {str(f["deduction_id"]): f for f in _table(run, "clean", "findings_reviewed")}
    if not findings:
        findings = {str(f["deduction_id"]): f for f in _table(run, "clean", "findings")}
    routes = {str(r["deduction_id"]): r for r in _table(run, "clean", "dispute_routes")}
    packs = {str(p["deduction_id"]): p for p in _table(run, "clean", "evidence_packs")}
    ids = {str(d.get("_evidence_id") or d["deduction_id"]) for d in _table(run, "clean", "deductions")}
    ids |= set(findings)
    records: list[dict[str, Any]] = []
    for did in sorted(ids):
        f, r, p = findings.get(did), routes.get(did), packs.get(did)
        if f is None:
            errors.append(f"{did}: no finding was produced; written with route analyst")
            records.append(dict(zip(RECORD_KEYS, (did, [], None, "", 0, "analyst", []), strict=True)))
            continue
        route = str((r or {}).get("route") or "analyst")
        if route not in ROUTES:
            route = "analyst"
        if r is None:
            errors.append(f"{did}: no filing decision; written with route analyst")
        cited = (p or {}).get("evidence") or [
            {"source": e["source"], "id": e["id"], "quote": None} for e in f.get("evidence") or []
        ]
        records.append(
            {
                "deduction_id": did,
                "agreement_ids": sorted(str(a) for a in f.get("agreement_ids") or []),
                "finding": f.get("finding"),
                "reason": f.get("reason") or "",
                "disputable_amount": _amount(f.get("disputable_amount")),
                "route": route,
                "evidence": [
                    {"source": str(e["source"]), "id": str(e["id"]), "quote": e.get("quote")} for e in cited
                ],
            }
        )
    for name, result in run.results.items():
        errors += [f"{name}: {e}" for e in result.record.errors if _is_failure(e)]
    return {
        "statement": 3,
        "records": {"deductions": records},
        "cost_usd": run.cost_usd,
        "runtime_s": run.runtime_s,
        "model_calls": run.model_calls,
        "complete": run.complete and not any("no finding" in e or "no filing" in e for e in errors),
        "errors": errors,
    }


def _is_failure(message: str) -> bool:
    """Run-record errors that mean a stage could not do its work (missing tables), not data findings."""
    return "not built" in message or "missing or empty" in message or "no findings table" in message
