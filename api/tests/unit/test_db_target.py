"""The read-only path to the target (reports, Sun Chariot, /api/health) is bounded by the same
statement and lock timeouts as the dry run, and a timeout is reported as one, not as "database
down" (spec 8.2 hardening, 10.3 "Dry run hangs on a lock").
"""

from __future__ import annotations

import sqlite3
import time
import uuid

import psycopg
import pytest

from app import db_target, eye
from app.eye import dryrun
from tests.conftest import ADMIN_DSN, FakePg, make_action, target_scalar


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakePg:
    pg = FakePg()
    monkeypatch.setattr(db_target, "connect", lambda: pg)
    return pg


def test_run_select_sets_timeouts_inside_its_read_only_transaction(fake: FakePg) -> None:
    db_target.run_select("SELECT 1", {})
    assert fake.statements[0] == "SET TRANSACTION READ ONLY" and fake.timeouts_first
    assert fake.statements[-1] == "SELECT 1"
    assert f"'{db_target.STATEMENT_TIMEOUT_MS}ms'" in fake.statements[1]


def test_table_counts_and_schema_columns_set_timeouts(fake: FakePg) -> None:
    db_target.table_counts(("customers",))
    assert fake.timeouts_first
    fake.statements.clear()
    db_target.schema_columns(["customers"])
    assert fake.timeouts_first


def test_the_agents_table_sample_tool_sets_timeouts(monkeypatch: pytest.MonkeyPatch,
                                                    seeded_app: sqlite3.Connection) -> None:
    from app.routers import sessions

    pg = FakePg()
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: pg)
    with pytest.raises(ValueError):                  # the fake database has no tables
        sessions.read_table_sample(seeded_app, "customers", 5)
    assert pg.timeouts_first and pg.closed


@pytest.mark.parametrize("error,expected", [
    (psycopg.errors.QueryCanceled("canceling statement due to statement timeout"), "statement ran longer than"),
    (psycopg.errors.LockNotAvailable("could not obtain lock"), "table busy"),
])
@pytest.mark.parametrize("origin", ["agent", "workflow"])
def test_a_timed_out_report_query_is_frozen_with_the_reason(
        monkeypatch: pytest.MonkeyPatch, seeded_app: sqlite3.Connection,
        error: Exception, expected: str, origin: str) -> None:
    def slow(*_: object) -> None:
        raise error

    monkeypatch.setattr(db_target, "run_select", slow)
    out = eye.review(seeded_app, make_action("SELECT count(*) FROM orders", origin=origin), notify=False)
    report = out["report"]
    assert out["decision"] == "frozen" and expected in report["dry_run"]["error"]
    assert "unavailable" not in report["dry_run"]["error"]


def test_a_down_database_still_raises_for_workflows(monkeypatch: pytest.MonkeyPatch,
                                                    seeded_app: sqlite3.Connection) -> None:
    def down(*_: object) -> None:
        raise psycopg.OperationalError("connection refused")

    monkeypatch.setattr(db_target, "run_select", down)
    with pytest.raises(psycopg.OperationalError):
        eye.review(seeded_app, make_action("SELECT 1", origin="workflow"), notify=False)
    out = eye.review(seeded_app, make_action("SELECT 1", origin="agent"), notify=False)
    assert out["report"]["dry_run"]["error"] == "target database unavailable"


# ---------------------------------------------------------------- against the real target

def tagged_connect(monkeypatch: pytest.MonkeyPatch) -> str:
    """Make db_target connect with a unique application_name, so its backends can be found.
    The 5 s session-level statement_timeout is a safety net for the shared database: without
    the fix under test a blocked query would otherwise wait for ever (SET LOCAL overrides it)."""
    name = f"helios_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setattr(db_target, "connect", lambda: psycopg.connect(
        db_target.settings.pg_ro_dsn, connect_timeout=2, application_name=name,
        options="-c statement_timeout=5000"))
    return name


def backends(name: str) -> int:
    return int(target_scalar("SELECT count(*) FROM pg_stat_activity WHERE application_name = %s", (name,)))


def test_a_slow_report_query_is_cancelled_and_leaves_no_session(pg_target: None,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db_target, "STATEMENT_TIMEOUT_MS", 300)
    name = tagged_connect(monkeypatch)
    t0 = time.perf_counter()
    with pytest.raises(psycopg.errors.QueryCanceled):
        db_target.run_select("SELECT pg_sleep(5)", {})
    assert time.perf_counter() - t0 < 3
    assert backends(name) == 0


def test_a_locked_table_fails_fast_on_the_read_only_path(pg_target: None, monkeypatch: pytest.MonkeyPatch) -> None:
    name = tagged_connect(monkeypatch)
    dsn = psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname="helios_demo")
    with psycopg.connect(dsn) as blocker:
        blocker.execute("LOCK TABLE tickets IN ACCESS EXCLUSIVE MODE")
        t0 = time.perf_counter()
        with pytest.raises(psycopg.errors.LockNotAvailable):
            db_target.run_select("SELECT count(*) FROM tickets", {})
        assert time.perf_counter() - t0 < dryrun.STATEMENT_TIMEOUT_MS / 1000
        blocker.rollback()
    assert backends(name) == 0
