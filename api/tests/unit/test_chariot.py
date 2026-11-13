"""Sun Chariot (spec 5.7): compile literals to params, replay with zero LLM calls,
schema drift forces re-approval."""

from __future__ import annotations

import ast
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.chariot import replay
from app.chariot.compile import CompileError, compile_workflow, month_bounds, schema_hash, templatise
from app.db_app import init_db
from app.schemas import WorkflowFirstRun, WorkflowRunResponse

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ("SELECT status, count(*) AS invoices, sum(total_inr) AS total FROM invoices "
          "WHERE invoice_date >= '2026-10-01' AND invoice_date < '2026-11-01' "
          "GROUP BY status ORDER BY status")
COLS = {"invoices": [("id", "integer"), ("invoice_date", "date"), ("status", "text"),
                     ("total_inr", "numeric")]}
FIRST = WorkflowFirstRun(llm_calls=4, cost_inr=1.8, duration_ms=11000, model="m", recorded_at="t")


def cols(tables: list[str]) -> dict[str, list[tuple[str, str]]]:
    return {t: COLS.get(t, []) for t in tables}


class Reviewer:
    def __init__(self, decision: str = "auto"):
        self.decision, self.actions = decision, []

    def __call__(self, action: dict[str, Any]) -> dict[str, Any]:
        self.actions.append(action)
        return {"decision": self.decision, "columns": ["status", "invoices", "total"],
                "rows": [["paid", 431, 100.0], ["unpaid", 62, 20.0], ["void", 7, 1.0]]}


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "app.sqlite")


@pytest.fixture
def wf(conn):
    return compile_workflow(conn, sql=SOURCE, name="Monthly invoice report",
                            intent_key="monthly_invoice_report", schema_columns=cols,
                            first_run=FIRST, created_at="now")


def test_compile_turns_date_literals_into_month_params():
    template, params, tables, month = templatise(SOURCE)
    assert "%(month_start)s" in template and "%(month_end)s" in template
    assert "2026-10-01" not in template and "2026-11-01" not in template
    assert params == {"month": {"type": "month", "required": True}}
    assert tables == ["invoices"] and month == "2026-10"


@pytest.mark.parametrize("sql", [
    "DELETE FROM invoices WHERE invoice_date >= '2026-10-01' AND invoice_date < '2026-11-01'",
    "SELECT * FROM invoices WHERE invoice_date >= '2026-10-01'",
    "SELECT * FROM invoices WHERE invoice_date >= '2026-10-01' AND invoice_date < '2026-12-01'",
    "SELECT * FROM invoices WHERE invoice_date >= '2026-10-05' AND invoice_date < '2026-11-05'",
    "SELECT 1; SELECT 2",
])
def test_compile_rejects_what_is_not_supported(sql):
    with pytest.raises(CompileError):
        templatise(sql)


def test_month_bounds_including_december():
    assert month_bounds("2026-10") == (date(2026, 10, 1), date(2026, 11, 1))
    assert month_bounds("2026-12") == (date(2026, 12, 1), date(2027, 1, 1))
    for bad in ("2026-13", "2026-1", "Oct", "2026-10-01"):
        with pytest.raises(ValueError):
            month_bounds(bad)


def test_compile_saves_and_bumps_version(conn, wf):
    assert wf.version == 1 and wf.envelope.tables_read == ["invoices"]
    assert wf.envelope.tables_written == [] and not wf.envelope.allow_delete
    again = compile_workflow(conn, sql=SOURCE, name="Monthly invoice report",
                             intent_key="monthly_invoice_report", schema_columns=cols,
                             first_run=FIRST, created_at="now")
    assert again.version == 2 and again.id == wf.id
    assert replay.load(conn, wf.id).version == 2


def test_replay_makes_zero_llm_calls_and_records_the_run(conn, wf, monkeypatch):
    from app.agent import providers

    def boom(*a, **k):
        raise AssertionError("Sun Chariot called an LLM")
    monkeypatch.setattr(providers.Provider, "complete", boom)
    reviewer = Reviewer()
    out = replay.run(conn, wf, {"month": "2026-10"}, review=reviewer, schema_columns=cols)
    WorkflowRunResponse(**out)
    assert out["metrics"].llm_calls == 0 and out["metrics"].cost_inr == 0
    assert out["first_run"].llm_calls == 4
    assert sum(r[1] for r in out["rows"]) == 500
    action = reviewer.actions[0]
    assert action["origin"] == "workflow" and action["tainted"] is False and action["kind"] == "report"
    assert action["params"] == {"month_start": date(2026, 10, 1), "month_end": date(2026, 11, 1)}
    row = conn.execute("SELECT llm_calls, cost_inr, row_count FROM workflow_runs").fetchone()
    assert tuple(row) == (0, 0, 3)


def test_schema_drift_forces_reapproval(conn, wf):
    drifted = {"invoices": [*COLS["invoices"], ("discount_inr", "numeric")]}
    with pytest.raises(replay.SchemaDrift):
        replay.run(conn, wf, {"month": "2026-10"}, review=Reviewer(),
                   schema_columns=lambda t: drifted)
    assert schema_hash(drifted) != wf.schema_hash


def test_bad_params(conn, wf):
    for params in ({}, {"month": "2026-13"}, {"month": "2026-10", "extra": 1}):
        with pytest.raises(replay.BadParams):
            replay.run(conn, wf, params, review=Reviewer(), schema_columns=cols)


def test_interceptor_must_auto_approve(conn, wf):
    with pytest.raises(replay.NotAutoApproved):
        replay.run(conn, wf, {"month": "2026-10"}, review=Reviewer("frozen"), schema_columns=cols)


def test_chariot_never_imports_a_provider():
    for path in (ROOT / "api" / "app" / "chariot").glob("*.py"):
        tree = ast.parse(path.read_text())
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        mods |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        assert not any(m and (m.startswith("app.agent") or m in ("anthropic", "openai")) for m in mods), path


def test_routes(monkeypatch):
    from app import db_target
    from app.main import app
    from app.routers import workflows as wr

    monkeypatch.setattr(db_target, "schema_columns", cols)
    monkeypatch.setattr(db_target, "run_select", lambda sql, params: (
        ["status", "invoices", "total"], [["paid", 500, 1.0]]))
    with TestClient(app) as client:
        compile_workflow(app.state.db, sql=SOURCE, name="Monthly invoice report",
                         intent_key="monthly_invoice_report", schema_columns=cols,
                         first_run=FIRST, created_at="now")
        listed = client.get("/api/workflows").json()["workflows"]
        wf_id = next(w["id"] for w in listed if w["intent_key"] == "monthly_invoice_report")
        r = client.post(f"/api/workflows/{wf_id}/run", json={"params": {"month": "2026-10"}})
        assert r.status_code == 200, r.text
        assert r.json()["metrics"]["llm_calls"] == 0
        assert client.post(f"/api/workflows/{wf_id}/run",
                           json={"params": {"month": "Oct"}}).json()["error"]["code"] == "VALIDATION"
        monkeypatch.setattr(db_target, "schema_columns", lambda t: {"invoices": [("x", "y")]})
        r = client.post(f"/api/workflows/{wf_id}/run", json={"params": {"month": "2026-10"}})
        assert r.status_code == 409 and r.json()["error"]["code"] == "SCHEMA_DRIFT"
        assert client.post("/api/workflows/wf_nope/run", json={"params": {}}).status_code == 404
    # The replay went through the Eye of Helios as a proposal with origin=workflow.
    assert not hasattr(wr, "review_report")


# Recorded first run: the LIVE recording in fixtures/replays wins over the
# workflow's stored first_run, so the number is right without re-seeding the app DB.

RECORDED = {"llm_calls": 3, "cost_inr": 0.0, "duration_ms": 14250, "model": "claude-sonnet",
            "recorded_at": "2026-11-13T10:00:00Z"}


def _write(path: Path, data: Any) -> Path:
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def test_recorded_first_run_overrides_the_stored_one(tmp_path, wf):
    f = _write(tmp_path / "first.json", {**RECORDED, "intent_key": "monthly_invoice_report"})
    out = replay.with_recorded_first_run(wf, {"monthly_invoice_report": f})
    assert out.first_run == WorkflowFirstRun(**RECORDED)
    assert out.model_dump(exclude={"first_run"}) == wf.model_dump(exclude={"first_run"})
    assert wf.first_run == FIRST  # the stored workflow object is not mutated


def test_recorded_first_run_without_intent_key_field_is_accepted(tmp_path, wf):
    f = _write(tmp_path / "first.json", RECORDED)
    assert replay.with_recorded_first_run(wf, {"monthly_invoice_report": f}).first_run.llm_calls == 3


@pytest.mark.parametrize("content", [
    None,                                                     # file missing
    "{not json",                                              # unreadable
    {"llm_calls": 3},                                         # not a WorkflowFirstRun
    {**RECORDED, "llm_calls": 0},                             # no LIVE calls: not a recording
    {**RECORDED, "model": "unrecorded"},                      # the seed placeholder
    {**RECORDED, "intent_key": "something_else"},             # recorded for another workflow
])
def test_invalid_recording_falls_back_to_the_stored_first_run(tmp_path, wf, content):
    f = tmp_path / "first.json"
    if content is not None:
        _write(f, content)
    assert replay.with_recorded_first_run(wf, {"monthly_invoice_report": f}).first_run == FIRST


def test_recording_only_applies_to_its_own_workflow(tmp_path, conn):
    other = compile_workflow(conn, sql=SOURCE, name="Other report", intent_key="other_report",
                             schema_columns=cols, first_run=FIRST, created_at="now")
    f = _write(tmp_path / "first.json", RECORDED)
    assert replay.with_recorded_first_run(other, {"monthly_invoice_report": f}).first_run == FIRST


def test_default_recording_path_is_the_fixture():
    assert replay.RECORDED_FIRST_RUNS == {
        "monthly_invoice_report": ROOT / "fixtures" / "replays" / "monthly_report_first_run.json"}


def test_run_route_returns_the_recorded_first_run(tmp_path, monkeypatch):
    from app import db_target
    from app.main import app

    f = _write(tmp_path / "first.json", RECORDED)
    monkeypatch.setattr(replay, "RECORDED_FIRST_RUNS", {"monthly_invoice_report": f})
    monkeypatch.setattr(db_target, "schema_columns", cols)
    monkeypatch.setattr(db_target, "run_select", lambda sql, params: (
        ["status", "invoices", "total"], [["paid", 500, 1.0]]))
    with TestClient(app) as client:
        compile_workflow(app.state.db, sql=SOURCE, name="Monthly invoice report",
                         intent_key="monthly_invoice_report", schema_columns=cols,
                         first_run=FIRST, created_at="now")
        listed = client.get("/api/workflows").json()["workflows"]
        w = next(w for w in listed if w["intent_key"] == "monthly_invoice_report")
        assert w["first_run"] == RECORDED
        r = client.post(f"/api/workflows/{w['id']}/run", json={"params": {"month": "2026-10"}})
        assert r.status_code == 200, r.text
        assert r.json()["first_run"] == RECORDED
        assert r.json()["metrics"]["llm_calls"] == 0
