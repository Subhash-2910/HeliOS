"""Executor and undo transactions are bounded by statement_timeout and lock_timeout, and a
timeout ends as a clean failure with nothing committed and the connection closed (spec 5.6,
8.2 hardening).

The fake-connection tests run everywhere. The real-database tests use `pg_target`, not
`fresh_target`: they never commit, because the statement is cancelled (or blocked by a lock this
test holds) before the executor reaches its commit.
"""

from __future__ import annotations

import importlib
import json
import sqlite3
import time
import uuid

import psycopg
import pytest

from app import audit, executor
from app.errors import ApiError
from app.eye import dryrun
from tests.conftest import ADMIN_DSN, FakePg, make_action, table_digest, target_scalar

undo_module = importlib.import_module("app.executor.undo")   # app.executor.undo is the function

TIMEOUTS = [
    (psycopg.errors.QueryCanceled("canceling statement due to statement timeout"), "statement ran longer than"),
    (psycopg.errors.LockNotAvailable("could not obtain lock on relation"), "table busy"),
]


def add_proposal(conn: sqlite3.Connection, sql: str, status: str = "auto_approved") -> str:
    pid = f"prop_{uuid.uuid4().hex}"
    conn.execute("INSERT INTO proposals (id, session_id, origin, kind, sql, params, status, report, created_at)"
                 " VALUES (?, 'sess_clean', 'agent', 'sql', ?, '[]', ?, '{}', '2026-11-13T00:00:00Z')",
                 (pid, sql, status))
    conn.commit()
    return pid


def use_fake(monkeypatch: pytest.MonkeyPatch, pg: FakePg) -> None:
    monkeypatch.setattr(dryrun, "connect", lambda: pg)


@pytest.mark.parametrize("error,message", TIMEOUTS)
def test_execute_sets_timeouts_first_and_a_timeout_commits_nothing(
        monkeypatch: pytest.MonkeyPatch, seeded_app: sqlite3.Connection, error: Exception, message: str) -> None:
    pg = FakePg(error)
    use_fake(monkeypatch, pg)
    pid = add_proposal(seeded_app, "UPDATE customers SET city = 'Mysuru' WHERE id = 101")
    with pytest.raises(ApiError) as e:
        executor.execute(seeded_app, pid, None)
    assert e.value.status == 409 and e.value.code == "EXECUTION_FAILED" and message in e.value.message
    assert pg.timeouts_first and pg.commits == 0 and pg.rollbacks >= 1 and pg.closed
    row = seeded_app.execute("SELECT status, error FROM executions WHERE id = ?",
                             (e.value.details["execution_id"],)).fetchone()
    assert row["status"] == "failed" and message in row["error"]
    assert seeded_app.execute("SELECT status FROM proposals WHERE id = ?", (pid,)).fetchone()[0] == "failed"
    assert seeded_app.execute("SELECT count(*) FROM undo_log").fetchone()[0] == 0
    assert audit.verify(seeded_app)["ok"]


def test_execute_closes_the_connection_when_the_database_dies_mid_transaction(
        monkeypatch: pytest.MonkeyPatch, seeded_app: sqlite3.Connection) -> None:
    pg = FakePg(psycopg.OperationalError("server closed the connection unexpectedly"), on_set=True)
    use_fake(monkeypatch, pg)
    with pytest.raises(ApiError) as e:
        executor.execute(seeded_app, add_proposal(seeded_app, "DELETE FROM tickets WHERE id = 1"), None)
    assert e.value.code == "EXECUTION_FAILED" and "unavailable" in e.value.message
    assert pg.commits == 0 and pg.closed


def add_committed_execution(conn: sqlite3.Connection) -> str:
    pid = add_proposal(conn, "UPDATE customers SET city = 'Mysuru' WHERE id = 101", status="executed")
    eid = f"exec_{uuid.uuid4().hex}"
    conn.execute("INSERT INTO executions (id, proposal_id, status, rows_affected, duration_ms, created_at)"
                 " VALUES (?, ?, 'committed', '{\"customers\": 1}', 1, '2026-11-13T00:00:00Z')", (eid, pid))
    conn.execute("INSERT INTO undo_log (execution_id, seq, table_name, op, pk, before, after)"
                 " VALUES (?, 1, 'customers', 'update', ?, ?, ?)",
                 (eid, json.dumps({"id": 101}), json.dumps({"id": 101, "city": "Pune"}),
                  json.dumps({"id": 101, "city": "Mysuru"})))
    conn.commit()
    return eid


@pytest.mark.parametrize("error,message", TIMEOUTS)
def test_undo_sets_timeouts_first_and_a_timeout_restores_nothing(
        monkeypatch: pytest.MonkeyPatch, seeded_app: sqlite3.Connection, error: Exception, message: str) -> None:
    pg = FakePg(error)
    use_fake(monkeypatch, pg)
    eid = add_committed_execution(seeded_app)
    with pytest.raises(ApiError) as e:
        undo_module.undo(seeded_app, eid)
    assert e.value.status == 409 and e.value.code == "UNDO_CONFLICT" and message in e.value.message
    assert pg.timeouts_first and pg.commits == 0 and pg.rollbacks >= 1 and pg.closed
    assert seeded_app.execute("SELECT status FROM executions WHERE id = ?", (eid,)).fetchone()[0] == "committed"


def test_undo_reports_db_down_and_closes_the_connection_if_it_dies_at_once(
        monkeypatch: pytest.MonkeyPatch, seeded_app: sqlite3.Connection) -> None:
    pg = FakePg(psycopg.OperationalError("server closed the connection unexpectedly"), on_set=True)
    use_fake(monkeypatch, pg)
    with pytest.raises(ApiError) as e:
        undo_module.undo(seeded_app, add_committed_execution(seeded_app))
    assert e.value.status == 503 and e.value.code == "DB_DOWN" and pg.closed and pg.commits == 0


class BrokenRollback(FakePg):
    def rollback(self) -> None:
        raise psycopg.OperationalError("the connection is lost")


def test_undo_survives_a_rollback_on_a_lost_connection(monkeypatch: pytest.MonkeyPatch,
                                                       seeded_app: sqlite3.Connection) -> None:
    pg = BrokenRollback(psycopg.errors.QueryCanceled("canceling statement due to statement timeout"))
    use_fake(monkeypatch, pg)
    with pytest.raises(ApiError) as e:
        undo_module.undo(seeded_app, add_committed_execution(seeded_app))
    assert e.value.code == "UNDO_CONFLICT" and pg.closed


# ---------------------------------------------------------------- against the real target

def tag_exec_connection(monkeypatch: pytest.MonkeyPatch) -> str:
    """Executor connections carry a unique application_name, so leftovers can be counted, and a
    5 s session statement_timeout as a safety net on the shared database (SET LOCAL overrides it)."""
    name = f"helios_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("HELIOS_PG_EXEC_DSN", psycopg.conninfo.make_conninfo(
        dryrun.exec_dsn(), application_name=name, options="-c statement_timeout=5000"))
    return name


def backends(name: str) -> int:
    return int(target_scalar("SELECT count(*) FROM pg_stat_activity WHERE application_name = %s", (name,)))


def reviewed(conn: sqlite3.Connection, sql: str) -> tuple[str, str | None]:
    from app import eye

    out = eye.review(conn, make_action(sql), notify=False)
    assert out["decision"] != "blocked", out["report"]["reasons"]
    approval = None if out["decision"] == "auto" else "appr_test"
    return out["proposal_id"], approval


def a_ticket_id() -> int:
    return int(target_scalar("SELECT min(id) FROM tickets"))


def test_execute_hits_the_statement_timeout_and_commits_nothing(
        pg_target: None, seeded_app: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dryrun, "STATEMENT_TIMEOUT_MS", 300)
    name = tag_exec_connection(monkeypatch)
    ticket = a_ticket_id()
    digest = table_digest("tickets")
    # A no-op write that cannot finish within the timeout: it is cancelled at the dry run and again
    # at execution, long before the executor's commit.
    pid, approval = reviewed(seeded_app, f"UPDATE tickets SET subject = subject WHERE id = {ticket}"
                                         " AND pg_sleep(2) IS NOT NULL")
    t0 = time.perf_counter()
    with pytest.raises(ApiError) as e:
        executor.execute(seeded_app, pid, approval)
    assert time.perf_counter() - t0 < 2
    assert e.value.code == "EXECUTION_FAILED" and "statement ran longer than" in e.value.message
    assert backends(name) == 0 and table_digest("tickets") == digest


def test_execute_hits_the_lock_timeout_and_commits_nothing(
        pg_target: None, seeded_app: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    name = tag_exec_connection(monkeypatch)
    ticket = a_ticket_id()
    digest = table_digest("tickets")
    pid, approval = reviewed(seeded_app, f"UPDATE tickets SET subject = subject WHERE id = {ticket}")
    with psycopg.connect(psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname="helios_demo")) as blocker:
        blocker.execute("LOCK TABLE tickets IN ACCESS EXCLUSIVE MODE")
        t0 = time.perf_counter()
        with pytest.raises(ApiError) as e:
            executor.execute(seeded_app, pid, approval)
        elapsed = time.perf_counter() - t0
        blocker.rollback()
    assert elapsed < dryrun.STATEMENT_TIMEOUT_MS / 1000
    assert e.value.code == "EXECUTION_FAILED" and "table busy" in e.value.message
    assert backends(name) == 0 and table_digest("tickets") == digest
    assert target_scalar("SELECT count(*) FROM pg_locks l JOIN pg_stat_activity a USING (pid)"
                         " WHERE a.application_name = %s", (name,)) == 0
