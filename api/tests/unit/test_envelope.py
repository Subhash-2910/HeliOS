"""Sun Chariot envelope: what a workflow template reads and writes is recorded with the workflow.
It is stored and displayed, not enforced: every replay still goes through the Eye."""

from __future__ import annotations

from typing import Any

import pytest

from app.chariot import replay
from app.chariot.compile import CompileError, compile_workflow
from app.chariot.envelope import profile
from app.db_app import init_db
from app.schemas import WorkflowFirstRun

MONTH = "invoice_date >= '2026-10-01' AND invoice_date < '2026-11-01'"
REPORT_SQL = f"SELECT status, count(*) AS invoices FROM invoices WHERE {MONTH} GROUP BY status"
SAVE_SQL = ("INSERT INTO monthly_reports (month, invoice_count, total_inr) "
            f"SELECT '2026-10-01', count(*), sum(total_inr) FROM invoices WHERE {MONTH}")
COLS = {"invoices": [("id", "integer"), ("invoice_date", "date"), ("total_inr", "numeric")],
        "monthly_reports": [("id", "integer"), ("month", "date"), ("invoice_count", "integer"),
                            ("total_inr", "numeric")],
        "customers": [("id", "integer"), ("email", "text")]}
FIRST = WorkflowFirstRun(llm_calls=3, cost_inr=1.2, duration_ms=9000, model="m", recorded_at="t")


def cols(tables: list[str]) -> dict[str, list[tuple[str, str]]]:
    return {t: COLS.get(t, []) for t in tables}


class Reviewer:
    """Stands in for the Eye: returns a decision and, optionally, a dry-run report."""

    def __init__(self, decision: str = "auto", report: dict[str, Any] | None = None):
        self.decision, self.report, self.actions = decision, report, []

    def __call__(self, action: dict[str, Any]) -> dict[str, Any]:
        self.actions.append(action)
        out: dict[str, Any] = {"decision": self.decision, "columns": [], "rows": []}
        if self.report is not None:
            out["report"] = self.report
        return out


def dry_run(direct: int, linked: int = 0, stmt: str = "INSERT") -> dict[str, Any]:
    return {"statement_type": stmt, "direct_rows": direct, "linked_rows_total": linked}


@pytest.fixture
def conn(tmp_path):
    return init_db(tmp_path / "app.sqlite")


def compile_save(conn, **kw):
    return compile_workflow(conn, sql=SAVE_SQL, name="Save monthly summary", intent_key="save_monthly",
                            schema_columns=cols, first_run=FIRST, created_at="now",
                            max_rows_written=kw.pop("max_rows_written", 1), **kw)


def tamper(conn, wf_id: str, sql: str):
    conn.execute("UPDATE workflows SET template_sql = ? WHERE id = ?", (sql, wf_id))
    conn.commit()
    return replay.load(conn, wf_id)


# ---------------------------------------------------------------- profile (sqlglot)

@pytest.mark.parametrize("sql,kind,read,written,deletes", [
    (REPORT_SQL, "SELECT", {"invoices"}, set(), False),
    (SAVE_SQL, "INSERT", {"invoices"}, {"monthly_reports"}, False),
    ("UPDATE monthly_reports SET total_inr = 0 WHERE month = %(month_start)s",
     "UPDATE", set(), {"monthly_reports"}, False),
    ("WITH d AS (DELETE FROM customers RETURNING id) SELECT count(*) FROM d",
     "SELECT", set(), {"customers"}, True),
    ("WITH m AS (SELECT count(*) AS n FROM invoices) SELECT n FROM m",
     "SELECT", {"invoices"}, set(), False),
    ("DROP TABLE invoices", "DDL", {"invoices"}, set(), False),
])
def test_profile(sql, kind, read, written, deletes):
    p = profile(sql)
    assert (p.statements, p.kind, set(p.tables_read), set(p.tables_written), p.deletes) == \
        (1, kind, read, written, deletes)


def test_profile_multi_and_unparseable():
    assert profile("SELECT 1; DELETE FROM invoices").statements == 2
    assert profile("SELEKT ((").statements == 0


# ---------------------------------------------------------------- compile

def test_compile_write_workflow_records_its_envelope(conn):
    wf = compile_save(conn)
    assert wf.template_sql.count("%(month_start)s") == 2 and "%(month_end)s" in wf.template_sql
    assert "2026-10-01" not in wf.template_sql
    env = wf.envelope
    assert (env.tables_read, env.tables_written, env.max_rows_written, env.allow_delete) == \
        (["invoices"], ["monthly_reports"], 1, False)


def test_compile_write_needs_an_approved_row_cap(conn):
    with pytest.raises(CompileError, match="max_rows_written"):
        compile_save(conn, max_rows_written=0)


def test_report_workflow_envelope_is_read_only(conn):
    wf = compile_workflow(conn, sql=REPORT_SQL, name="r", intent_key="r", schema_columns=cols,
                          first_run=FIRST, created_at="now", max_rows_written=50)
    assert wf.envelope.tables_written == [] and wf.envelope.max_rows_written == 0


# ---------------------------------------------------------------- replay

def test_envelope_is_recorded_not_enforced(conn):
    """A template edited after approval still reaches the Eye; the Eye decides on the dry run."""
    wf = tamper(conn, compile_save(conn).id, "DELETE FROM monthly_reports")
    reviewer = Reviewer(decision="frozen")
    with pytest.raises(replay.NotAutoApproved):
        replay.run(conn, wf, {"month": "2026-10"}, review=reviewer, schema_columns=cols)
    assert len(reviewer.actions) == 1 and reviewer.actions[0]["origin"] == "workflow"


def test_within_envelope_runs(conn):
    reviewer = Reviewer(report=dry_run(1))
    out = replay.run(conn, compile_save(conn), {"month": "2026-10"}, review=reviewer, schema_columns=cols)
    assert out["metrics"].llm_calls == 0
    assert reviewer.actions[0]["kind"] == "sql" and reviewer.actions[0]["origin"] == "workflow"
    assert reviewer.actions[0]["params"]["month_start"].isoformat() == "2026-10-01"


def test_schema_hash_covers_the_written_table(conn):
    wf = compile_save(conn)
    changed = dict(COLS, monthly_reports=[("id", "integer"), ("month", "text")])
    with pytest.raises(replay.SchemaDrift):
        replay.run(conn, wf, {"month": "2026-10"}, review=Reviewer(report=dry_run(1)),
                   schema_columns=lambda t: {x: changed.get(x, []) for x in t})
