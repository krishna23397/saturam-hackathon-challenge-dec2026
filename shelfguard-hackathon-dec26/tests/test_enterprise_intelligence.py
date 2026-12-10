"""Spec 08: the enterprise UI computes everything from pipeline outputs, counts money once, keeps the
three gap kinds apart, never changes binding findings, and stays out of the evaluation path."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from datetime import date
from decimal import Decimal
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from demo import field_form, replay
from demo.server import App, make_handler
from demo.views import (
    Tables,
    all_views,
    allocate,
    allocated_by,
    classify_store,
    dec,
    executive,
    from_run,
    gap_rows,
)
from usecase.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def small_tables(tmp_path_factory: pytest.TempPathFactory) -> Tables:
    from conftest import build_s3_small

    data = tmp_path_factory.mktemp("s3") / "s3_small"
    build_s3_small(data)
    return from_run(run_pipeline(data, dry_run=True, outbox_dir=data.parent / "outbox"))


# --------------------------------------------------------------------------------- EI-R1 / EI-R3
def test_executive_totals_equal_the_ledger(small_tables: Tables) -> None:
    v = executive(small_tables)
    claimed = sum((Decimal(r["amount_claimed_inr"]) for r in small_tables.ledger), Decimal(0))
    assert Decimal(v["claimed_exposure_inr"]) == claimed
    assert v["deductions"] == len(small_tables.findings) > 0
    assert sum(r["deductions"] for r in v["routes"].values()) == len(small_tables.findings)
    open_n = sum(f["finding"] in ("invalid", "partial") for f in small_tables.findings)
    assert v["automation_rate"]["d"] == str(open_n)


def test_allocation_reconciles_and_never_doubles() -> None:
    parts = allocate(Decimal("100.00"), ["S2", "S1", "S3"])
    assert sum(parts.values()) == Decimal("100.00") and parts["S3"] == Decimal("33.34")
    t = Tables(
        stores=[
            {"store_id": "S1", "region": "North", "cluster": "C1"},
            {"store_id": "S2", "region": "South", "cluster": "C2"},
        ],
        deductions=[
            {"deduction_id": "D1", "amount": Decimal(1000), "stores_cited": ["S1", "S2"]},
            {"deduction_id": "D2", "amount": Decimal(500), "stores_cited": []},
        ],
    )
    rows, rec = allocated_by(t, "region", lambda d: Decimal(d["amount"]))
    by = {r["region"]: r for r in rows}
    assert by["North"]["allocated_inr"] == "500.00" and by["South"]["allocated_inr"] == "500.00"
    assert by["(unattributed)"]["allocated_inr"] == "500.00"
    assert rec["reconciles"] and rec["total_inr"] == "1500.00"  # not 2000: the two-region claim is split


def test_kam_tables_reconcile_on_pipeline_output(small_tables: Tables) -> None:
    kam = all_views(small_tables, None)["key_account"]
    for dim in ("regions", "clusters", "stores"):
        assert kam[dim]["reconciliation"]["reconciles"], dim
    total = sum((dec(d.get("amount")) for d in small_tables.deductions), Decimal(0))  # empty amount = 0
    assert sum(Decimal(r["claimed_inr"]) for r in kam["retailers"]) == total


def test_metrics_are_data_driven(small_tables: Tables, judge_style_dir: Path, tmp_path: Path) -> None:
    other = from_run(run_pipeline(judge_style_dir, dry_run=True, outbox_dir=tmp_path / "o"))
    a, b = executive(small_tables), executive(other)
    assert (a["deductions"], a["claimed_exposure_inr"]) != (b["deductions"], b["claimed_exposure_inr"])


# ------------------------------------------------------------------------------------------ EI-R4
def test_three_gap_kinds_are_kept_apart() -> None:
    assert classify_store({"store_complies": True, "visits": 2, "oos_true": 0}) is None
    assert classify_store({"store_complies": None}) == "not_computable"
    assert classify_store({"store_complies": False, "visits": 4, "oos_true": 3}) == "stockout_unresolved"
    assert classify_store({"store_complies": False, "visits": 4, "oos_true": 2}) == "retailer_execution_gap"
    month = {"agreement_id": "A1", "month": "2026-08", "store_complies": False, "visits": 2}
    t = Tables(
        terms=[{"agreement_id": "A1", "retailer_id": "R1", "store_ids": ["S1", "S2", "S3"]}],
        coverage=[
            {"agreement_id": "A1", "month": "2026-08", "in_effective_dates": True},
            {"agreement_id": "A1", "month": "2026-09", "in_effective_dates": False},
        ],
        store_compliance=[
            {**month, "store_id": "S1", "oos_true": 2},
            {**month, "store_id": "S2", "oos_true": 0},
        ],
    )
    kinds = {g["store_id"]: g["kind"] for g in gap_rows(t)}
    assert kinds == {"S1": "stockout_unresolved", "S2": "retailer_execution_gap", "S3": "cpg_monitoring_gap"}


def test_promotion_tables_are_filled_in_a_full_run(small_tables: Tables) -> None:
    assert small_tables.coverage and small_tables.compliance  # D8-10: promotion_kpis reads effective_terms


# ------------------------------------------------------------------------------------------ EI-R5
def test_recommendations_are_not_binding_and_findings_are_unchanged(small_tables: Tables) -> None:
    views = all_views(small_tables, None)
    for r in views["monitoring"]["recommendations"]:
        assert r["binding"] is False and "not binding" in r["label"]
    analyst = views["analyst"]
    shown = {r["deduction_id"]: r for key in ("auto_filed", "exceptions", "valid") for r in analyst[key]}
    for f in small_tables.findings:
        row = shown.get(f["deduction_id"])
        if row is not None:
            assert (row["finding"], row["reason"], row["route"]) == (f["finding"], f["reason"], f["route"])
            assert Decimal(row["disputable_amount_inr"]) == dec(f["disputable_amount"])
    assert "never decides" in views["sales"]["note"]


# ------------------------------------------------------------------------------------------ EI-R6
def test_field_form_validation_and_verbatim_notes(tmp_path: Path) -> None:
    stores = {"S1"}
    bad = {"store_id": "S9", "date": "2026-13-01", "shelf_share_pct": "101", "rep_notes": "x" * 1001}
    row, errors = field_form.validate(bad, stores)
    assert row is None and len(errors) == 4
    tamil = "எண்ட்-கேப் இல்லை, display not set up"
    good = {"store_id": "S1", "date": "2026-08-05", "shelf_share_pct": "35.5", "display_present": True}
    row, errors = field_form.validate({**good, "rep_notes": tamil}, stores)
    assert not errors and row is not None and row["rep_notes"] == tamil and row["shelf_share_pct"] == "35.5"
    path = tmp_path / "runs" / "field_capture" / "visits.csv"
    assert field_form.append_capture(row, [{"agreement_id": "A1"}], path) == "FC00001"
    assert field_form.append_capture(row, [], path) == "FC00002"
    assert tamil in path.read_text(encoding="utf-8")


def test_field_form_shows_active_agreements_and_previews_with_the_runtime_lexicon() -> None:
    august = {"start_date": date(2026, 8, 1), "end_date": date(2026, 8, 31)}
    terms = [{"agreement_id": "A1", "store_ids": ["S1"], "mechanic": "display", **august}]
    assert [a["agreement_id"] for a in field_form.active_agreements(terms, "S1", date(2026, 8, 5))] == ["A1"]
    assert field_form.active_agreements(terms, "S1", date(2026, 9, 1)) == []
    payload = {"store_id": "S1", "date": "2026-08-05", "display_present": True}
    payload["rep_notes"] = "no end-cap set up"
    row, _ = field_form.validate(payload, {"S1"})
    assert row is not None
    p = field_form.preview(row)
    assert p["display_effective"] is False and "not a finding" in p["label"]  # notes override, one way


# ------------------------------------------------------------------------------------------ EI-R7
def test_replay_is_monotonic_and_ends_with_every_event(small_tables: Tables) -> None:
    idx = replay.build_index(small_tables)
    assert idx.first is not None and idx.last is not None
    previous: dict[str, Any] | None = None
    clock = idx.first
    while clock <= idx.last:
        s = replay.state_at(idx, clock)
        if previous is not None:
            assert s["visits_received"] >= previous["visits_received"]
            assert s["deductions_received"] >= previous["deductions_received"]
            for k, v in s["closed_month_gaps"].items():
                assert v >= previous["closed_month_gaps"][k], k
        previous = s
        clock = replay.step(clock, 7)
    end = replay.state_at(idx, idx.last)
    assert end["visits_received"] == len(idx.visits) > 0
    assert end["deductions_received"] == len(idx.deductions) > 0


# ------------------------------------------------------------------------------------------ EI-R1.3
def test_evaluation_path_never_imports_the_ui() -> None:
    for folder in ("usecase", "research", "blocks", "contract", "data"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "from demo" not in text and "import demo" not in text, path
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    eval_recipe = makefile.split("\neval:")[1].split("\n\n")[0]
    assert "demo." not in eval_recipe


# ------------------------------------------------------------------------------------------ EI-R8
def _json_request(url: str, payload: dict[str, Any]) -> urllib.request.Request:
    return urllib.request.Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})


def test_server_routes_answer_json_with_security_headers(small_tables: Tables, tmp_path: Path) -> None:
    app = App.from_tables(small_tables, None, tmp_path / "captures.csv")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        store = sorted(app.stores)[0]
        did = small_tables.findings[0]["deduction_id"]
        paths = ["/api/views", "/api/view/executive", "/api/view/monitoring", "/api/view/observability",
                 f"/api/case?id={did}", "/api/replay", "/api/field/stores",
                 f"/api/field/agreements?store={store}&date=2026-08-05"]  # fmt: skip
        for path in paths:
            with urllib.request.urlopen(base + path) as r:
                assert r.headers["Content-Type"].startswith("application/json"), path
                assert "default-src 'none'" in r.headers["Content-Security-Policy"], path
                json.loads(r.read())
        with urllib.request.urlopen(base + "/") as r:
            assert b'<script src="/app.js">' in r.read() and r.headers["X-Frame-Options"] == "DENY"
        good = {"store_id": store, "date": "2026-08-05", "rep_notes": "ok"}
        with urllib.request.urlopen(_json_request(base + "/api/field/submit", good)) as r:
            assert json.loads(r.read())["capture_id"] == "FC00001"
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(_json_request(base + "/api/field/submit", {"store_id": "nope"}))
        assert err.value.code == 422
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "/api/view/nope")
        assert err.value.code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_app_js_never_uses_inner_html() -> None:
    js = (ROOT / "demo" / "static" / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js and "eval(" not in js
