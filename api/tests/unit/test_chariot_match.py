"""Sun Chariot from chat (spec 5.7 matching rule): an approved read-only workflow replays from a
chat prompt with zero LLM calls; anything else reaches the agent as usual."""

from __future__ import annotations

import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.chariot.compile import compile_workflow
from app.chariot.match import find, parse_month
from app.db_app import init_db
from app.schemas import WorkflowEnvelope, WorkflowFirstRun

TODAY = date(2026, 11, 10)
SOURCE = ("SELECT status, count(*) AS invoices, sum(total_inr) AS total FROM invoices "
          "WHERE invoice_date >= '2026-10-01' AND invoice_date < '2026-11-01' "
          "GROUP BY status ORDER BY status")
COLS = {"invoices": [("id", "integer"), ("invoice_date", "date"), ("status", "text"),
                     ("total_inr", "numeric")]}
FIRST = WorkflowFirstRun(llm_calls=4, cost_inr=1.8, duration_ms=11000, model="m", recorded_at="t")


def cols(tables):
    return {t: COLS.get(t, []) for t in tables}


@pytest.fixture
def wf(tmp_path):
    return compile_workflow(init_db(tmp_path / "a.sqlite"), sql=SOURCE, name="Monthly invoice report",
                            intent_key="monthly_invoice_report", schema_columns=cols,
                            first_run=FIRST, created_at="now")


@pytest.mark.parametrize("text,month", [
    ("for October", "2026-10"),
    ("for Nov", "2026-11"),
    ("for December", "2025-12"),            # the most recent December, not next month's
    ("for Oct 2025", "2025-10"),
    ("for October, 2025", "2025-10"),
    ("for 2026-03", "2026-03"),
    ("for last month", "2026-10"),
    ("for this month", "2026-11"),
    ("for May", "2026-05"),
    ("may I see it", None),                  # not a month
    ("October and September", None),         # ambiguous
    ("no month here", None),
])
def test_parse_month(text, month):
    assert parse_month(text, TODAY) == month


def test_last_month_in_january():
    assert parse_month("last month", date(2026, 1, 15)) == "2025-12"


@pytest.mark.parametrize("prompt,month", [
    ("Monthly invoice report for October", "2026-10"),
    ("Show me the invoice summary for last month", "2026-10"),
    ("can I get the report on invoices for 2026-09?", "2026-09"),
    ("Invoice totals Oct 2025", "2025-10"),
])
def test_matches_the_approved_report(wf, prompt, month):
    m = find(prompt, [wf], TODAY)
    assert m is not None and m.workflow.id == wf.id and m.params == {"month": month}


@pytest.mark.parametrize("prompt", [
    "Clean up duplicate customer records and prepare a report",   # the demo prompt: agent path
    "Monthly invoice report",                                      # no month given
    "Delete the invoice report rows for October",                  # write verb: agent + Eye
    "Void every invoice in the October invoice summary",
    "Customer report for October",                                 # not this workflow
])
def test_does_not_match(wf, prompt):
    assert find(prompt, [wf], TODAY) is None


def test_write_workflows_never_start_from_chat(wf):
    writer = wf.model_copy(update={"envelope": WorkflowEnvelope(
        tables_read=["invoices"], tables_written=["monthly_reports"], max_rows_written=1,
        allow_delete=False)})
    assert find("Monthly invoice report for October", [writer], TODAY) is None


def test_unknown_intent_has_no_pattern(wf):
    other = wf.model_copy(update={"intent_key": "something_else"})
    assert find("Monthly invoice report for October", [other], TODAY) is None


# ---------------------------------------------------------------- through the sessions route

def _run_chat(client, text):
    from app.routers import sessions
    sid = client.post("/api/sessions", json={"mode": "replay"}).json()["id"]
    assert client.post(f"/api/sessions/{sid}/messages", json={"text": text}).status_code == 202
    deadline = time.monotonic() + 5
    while sid in sessions._running and time.monotonic() < deadline:
        time.sleep(0.05)
    return sid, client.get(f"/api/sessions/{sid}").json()


def test_chat_replays_with_zero_llm_calls(monkeypatch):
    from app import db_target
    from app.main import app

    monkeypatch.setattr(db_target, "schema_columns", cols)
    monkeypatch.setattr(db_target, "run_select", lambda sql, params: (
        ["status", "invoices", "total"], [["paid", 431, 100.0], ["unpaid", 62, 20.0]]))
    with TestClient(app) as client:
        db = app.state.db
        compile_workflow(db, sql=SOURCE, name="Monthly invoice report",
                         intent_key="monthly_invoice_report", schema_columns=cols,
                         first_run=FIRST, created_at="now")
        runs_before = db.execute("SELECT count(*) FROM workflow_runs").fetchone()[0]
        sid, detail = _run_chat(client, "Monthly invoice report for October")
        steps = detail["steps"]
        assert [s["kind"] for s in steps] == ["user", "assistant"]
        wf_payload = steps[1]["payload"]["workflow"]
        assert wf_payload["params"]["month"].endswith("-10")  # the most recent October (real clock)
        assert wf_payload["metrics"]["llm_calls"] == 0 and wf_payload["rows"][0] == ["paid", 431, 100.0]
        assert "Sun Chariot" in steps[1]["payload"]["text"]
        assert db.execute("SELECT count(*) FROM llm_calls WHERE session_id = ?", (sid,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM workflow_runs").fetchone()[0] == runs_before + 1

        monkeypatch.setattr(db_target, "schema_columns", lambda t: {"invoices": [("x", "y")]})
        _, detail = _run_chat(client, "Monthly invoice report for October")
        last = detail["steps"][-1]["payload"]
        assert last.get("error") is True and "re-approval" in last["text"]
