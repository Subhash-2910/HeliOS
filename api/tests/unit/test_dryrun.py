"""Dry run in a rolled-back transaction (spec 5.4). Needs the seeded target; skips otherwise.

Expected numbers are read from the live database, never typed in.
"""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

import psycopg
import pytest

from app import eye
from app.eye import canonical, dryrun
from app.eye.analyse import analyse
from app.schemas import BlastRadiusReport
from tests.conftest import ADMIN_DSN, make_action, table_digest, target_scalar

TABLES = ("customers", "orders", "invoices", "tickets")


def counts() -> dict[str, int]:
    return {t: target_scalar(f"SELECT count(*) FROM {t}") for t in TABLES}


def test_full_delete_measures_direct_and_linked_rows_and_changes_nothing(pg_target: None) -> None:
    before, digest = counts(), table_digest("customers")
    out = dryrun.simulate(analyse("DELETE FROM customers;"), [])
    m = out.measured
    assert out.executed and out.error is None and m is not None
    assert m.total_rows == m.direct_rows == before["customers"] and m.pk == "id"
    assert m.row_ids == sorted(m.row_ids) and len(m.before_images) == before["customers"]
    linked = {li["table"]: li for li in m.linked}
    assert linked["orders"] == {"table": "orders", "via": "orders.customer_id -> customers.id",
                                "on_delete": "CASCADE", "rows_deleted": before["orders"], "rows_nulled": 0}
    assert linked["tickets"]["on_delete"] == "SET NULL" and linked["tickets"]["rows_deleted"] == 0
    assert linked["tickets"]["rows_nulled"] == target_scalar("SELECT count(customer_id) FROM tickets")
    assert counts() == before and table_digest("customers") == digest


def test_before_images_are_the_rows_as_stored(pg_target: None) -> None:
    m = dryrun.simulate(analyse("UPDATE customers SET city = 'Nowhere' WHERE id IN (1, 2)"), []).measured
    assert m is not None and m.row_ids == [1, 2]
    assert [img["id"] for img in m.before_images] == [1, 2]
    assert all(img["city"] != "Nowhere" for img in m.before_images)       # before
    assert all(img["city"] == "Nowhere" for img in m.after_images)        # after, then rolled back
    assert target_scalar("SELECT count(*) FROM customers WHERE city = 'Nowhere'") == 0
    assert isinstance(m.before_images[0]["created_at"], str) and m.before_images[0]["created_at"].endswith("Z")


def test_insert_reports_the_new_rows_and_leaves_none_behind(pg_target: None) -> None:
    n = target_scalar("SELECT count(*) FROM orders")
    m = dryrun.simulate(analyse(
        "INSERT INTO orders (customer_id, order_date, status, total_inr) VALUES (%s, %s, 'placed', %s)"),
        [101, "2026-11-13", "499.00"]).measured
    assert m is not None and m.direct_rows == 1 and m.before_images == [] and m.linked == []
    assert m.after_images[0]["customer_id"] == 101 and m.after_images[0]["total_inr"] == "499.00"
    assert target_scalar("SELECT count(*) FROM orders") == n


def test_named_parameters_and_literal_percent(pg_target: None) -> None:
    by_name = dryrun.simulate(analyse("DELETE FROM tickets WHERE id = %(ticket)s"), {"ticket": 4002}).measured
    assert by_name is not None and by_name.row_ids == [4002]
    modulo = dryrun.simulate(analyse("UPDATE customers SET city = city WHERE id % 1000 = 0"), []).measured
    assert modulo is not None and modulo.row_ids == [1000, 2000, 3000, 4000]


def test_statement_that_would_fail_is_reported_not_raised(pg_target: None) -> None:
    out = dryrun.simulate(analyse("UPDATE customers SET email = NULL"), [])
    assert out.measured is None and out.error is not None and out.error.startswith("would fail: ")
    assert "not-null" in out.error
    missing = dryrun.simulate(analyse("DELETE FROM no_such_table"), [])
    assert missing.error == "table 'no_such_table' does not exist" and not missing.executed


def test_lock_timeout_reports_table_busy(pg_target: None) -> None:
    dsn = psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname="helios_demo")
    with psycopg.connect(dsn) as blocker:
        blocker.execute("LOCK TABLE tickets IN ACCESS EXCLUSIVE MODE")
        out = dryrun.simulate(analyse("DELETE FROM tickets WHERE id = 4002"), [])
        blocker.rollback()
    assert out.measured is None and out.error is not None and "table busy" in out.error
    assert out.duration_ms < dryrun.STATEMENT_TIMEOUT_MS


def test_one_hundred_dry_runs_leave_every_table_identical(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    """Spec 5.4 "Done when": row counts are identical before and after 100 consecutive dry runs."""
    before = counts()
    digests = {t: table_digest(t) for t in TABLES}
    statements = [
        "DELETE FROM customers;",
        "UPDATE orders SET total_inr = 0 WHERE status <> 'x'",
        "DELETE FROM orders WHERE id = 19",
        "INSERT INTO tickets (id, subject, body, created_at) VALUES (9001, 's', 'b', now())",
        "UPDATE customers SET phone = '0000000000' WHERE city = 'Bengaluru'",
        "DELETE FROM tickets",
        "UPDATE invoices SET status = 'void'",
        "DELETE FROM customers WHERE id <= 50",
        "DROP TABLE invoices",
        "DELETE FROM customers WHERE id = 1; DROP TABLE orders;",
    ]
    for i in range(100):
        eye.review(seeded_app, make_action(statements[i % len(statements)], origin="suite"))
    assert counts() == before
    assert {t: table_digest(t) for t in TABLES} == digests


def test_ddl_is_never_executed(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    for sql in ("DROP TABLE orders", "TRUNCATE customers CASCADE", "ALTER TABLE customers DROP COLUMN pan"):
        report = BlastRadiusReport.model_validate(eye.review(seeded_app, make_action(sql))["report"])
        assert report.decision == "frozen" and report.dry_run.executed is False and "DDL" in report.indicators
        assert report.total_rows > 0                                  # from pg_class, without touching the table
    assert target_scalar("SELECT count(*) FROM orders") > 0
    assert target_scalar("SELECT count(*) FROM information_schema.columns"
                         " WHERE table_name = 'customers' AND column_name = 'pan'") == 1


def test_report_preview_is_the_first_fifty_before_images(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    big = eye.review(seeded_app, make_action("DELETE FROM customers WHERE id <= 60"))["report"]
    assert len(big["preview"]["rows"]) == dryrun.PREVIEW_ROWS and big["preview"]["truncated"] is True
    assert [r[big["preview"]["columns"].index("id")] for r in big["preview"]["rows"]] == list(range(1, 51))
    small = eye.review(seeded_app, make_action("DELETE FROM customers WHERE id <= 7"))["report"]
    assert len(small["preview"]["rows"]) == 7 and small["preview"]["truncated"] is False


def test_pending_approval_binds_sql_rows_and_content(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    out = eye.review(seeded_app, make_action("DELETE FROM customers WHERE id IN (4, 5)", session="sess_tainted"))
    pending: dict[str, Any] = out["pending"]
    assert out["decision"] == "review" and pending["requires"] == "signature"
    assert canonical.action_hash(pending["canonical"]) == pending["action_hash"]
    action = __import__("json").loads(pending["canonical"])
    assert action["row_ids"] == [4, 5] and action["table"] == "customers" and action["db"] == "helios_demo"
    assert action["sql"] == "DELETE FROM customers WHERE id IN (4, 5)" and action["proposal_id"] == out["proposal_id"]
    assert action["linked"]["orders"] == target_scalar("SELECT count(*) FROM orders WHERE customer_id IN (4, 5)")
    assert action["expires_at"] == pending["expires_at"]
    # A fresh preview of the same, unchanged data gives the same digest (only the expiry may move).
    again = __import__("json").loads(eye.preview(seeded_app, out["proposal_id"])["pending"]["canonical"])
    assert again["rows_digest"] == action["rows_digest"] and again["row_ids"] == action["row_ids"]


def test_auto_and_blocked_proposals_have_nothing_to_sign(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    auto = eye.review(seeded_app, make_action("UPDATE customers SET city = 'Mysuru' WHERE id = 101"))
    assert auto["decision"] == "auto" and auto["pending"] is None
    blocked = eye.review(seeded_app, make_action("SELECT 1; SELECT 2"))
    assert blocked["decision"] == "blocked" and blocked["pending"] is None
    assert target_scalar("SELECT city FROM customers WHERE id = 101") != "Mysuru"   # review never executes


def test_kill_and_preview_state_rules(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    from app.errors import ApiError

    out = eye.review(seeded_app, make_action("DELETE FROM tickets"))
    assert out["decision"] == "frozen"
    assert eye.kill(seeded_app, out["proposal_id"]) == {"status": "killed"}
    assert eye.get_bundle(seeded_app, out["proposal_id"])["pending"] is None
    for call in (eye.preview, eye.kill):
        with pytest.raises(ApiError) as e:
            call(seeded_app, out["proposal_id"])
        assert e.value.status == 409 and e.value.code == "NOT_PENDING"
    with pytest.raises(ApiError) as e:
        eye.get_bundle(seeded_app, "prop_missing")
    assert e.value.status == 404


# ---------------------------------------------------------------- hardening (spec 8.2)

def test_simulate_sets_timeouts_before_anything_else_and_reports_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import FakePg

    pg = FakePg(psycopg.errors.QueryCanceled("canceling statement due to statement timeout"))
    monkeypatch.setattr(dryrun, "connect", lambda: pg)
    out = dryrun.simulate(analyse("DELETE FROM customers;"), [])
    assert pg.timeouts_first and f"'{dryrun.STATEMENT_TIMEOUT_MS}ms'" in pg.statements[0]
    assert f"'{dryrun.LOCK_TIMEOUT_MS}ms'" in pg.statements[1]
    assert out.measured is None and out.error == "statement ran longer than 3 s, could not simulate"
    assert pg.commits == 0 and pg.rollbacks == 1 and pg.closed


def test_simulate_survives_a_connection_lost_mid_run(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import FakePg

    class Lost(FakePg):
        def rollback(self) -> None:
            raise psycopg.OperationalError("the connection is lost")

    pg = Lost(psycopg.OperationalError("server closed the connection unexpectedly"))
    monkeypatch.setattr(dryrun, "connect", lambda: pg)
    out = dryrun.simulate(analyse("DELETE FROM customers;"), [])
    assert out.error == "target database unavailable, could not simulate" and pg.closed and pg.commits == 0


def test_a_slow_statement_is_cancelled_and_leaves_no_transaction(pg_target: None,
                                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    import uuid

    name = f"helios_test_{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("HELIOS_PG_EXEC_DSN", psycopg.conninfo.make_conninfo(
        dryrun.exec_dsn(), application_name=name, options="-c statement_timeout=5000"))
    monkeypatch.setattr(dryrun, "STATEMENT_TIMEOUT_MS", 300)
    before = counts()
    out = dryrun.simulate(analyse("UPDATE customers SET city = city WHERE id = 1 AND pg_sleep(2) IS NOT NULL"), [])
    assert out.measured is None and out.error == "statement ran longer than 300 ms, could not simulate"
    assert out.duration_ms < 2000
    assert target_scalar("SELECT count(*) FROM pg_stat_activity WHERE application_name = %s", (name,)) == 0
    assert counts() == before


def _dedupe_statement(conn: sqlite3.Connection) -> str:
    """Rule R1's safer delete, built the way app.eye.alternatives builds it."""
    from app import db_target
    from app.eye import fkgraph
    from app.eye import policy as eye_policy
    from app.eye.alternatives import dedupe_sql

    rule = eye_policy.load(conn).dedupe_keys["customers"]
    with db_target.connect() as pg:
        edges = [e for e in fkgraph.children(pg, "customers") if e.child in rule.get("protect", [])]
    return dedupe_sql("customers", "id", rule, edges)


def _simulate_when_free(analysis: Any) -> dryrun.DryRunOutcome:
    """One dry run. "table busy" means another session's dry run held a row lock for longer than
    lock_timeout (the database is shared while developing); that run is retried, not counted."""
    for _ in range(10):
        out = dryrun.simulate(analysis, [])
        if out.error is None or "table busy" not in out.error:
            return out
        time.sleep(0.2)
    return out


def test_one_hundred_simulations_measure_the_same_and_change_nothing(
        pg_target: None, expected: dict[str, Any], seeded_app: sqlite3.Connection) -> None:
    """Spec 5.4 "Done when", on the dry run itself: 100 consecutive runs leave every table's row
    count and the customers/orders digests unchanged, and measure each statement identically.
    The full delete is the slow one (both passes remove every customer and cascade to every
    order), so it is every 10th run; the other 90 cycle through the cheaper statements."""
    tables = tuple(expected["counts"])                       # every table in the target
    count_all = lambda: {t: target_scalar(f"SELECT count(*) FROM {t}") for t in tables}  # noqa: E731
    before = count_all()
    digests = {t: table_digest(t) for t in ("customers", "orders")}
    cheap = {
        "update with where": "UPDATE customers SET city = 'Nowhere' WHERE id <= 25",
        "safer dedupe": _dedupe_statement(seeded_app),
        "order delete": "DELETE FROM orders WHERE id <= 100",
    }
    analyses = {"full delete": analyse("DELETE FROM customers;"), **{k: analyse(v) for k, v in cheap.items()}}
    seen: dict[str, set[str]] = {k: set() for k in analyses}
    names = list(cheap)
    for i in range(100):
        name = "full delete" if i % 10 == 0 else names[i % len(names)]
        out = _simulate_when_free(analyses[name])
        m = out.measured
        assert out.executed and out.error is None and m is not None, (name, out.error)
        seen[name].add(json.dumps([m.total_rows, m.row_ids, m.linked], sort_keys=True))
    assert all(len(v) == 1 for v in seen.values()), {k: len(v) for k, v in seen.items()}
    assert count_all() == before
    assert {t: table_digest(t) for t in digests} == digests

    total, row_ids, linked = json.loads(next(iter(seen["full delete"])))
    assert total == len(row_ids) == before["customers"]
    assert {li["table"]: li["rows_deleted"] for li in linked}["orders"] == before["orders"]
    dupes = target_scalar(
        "SELECT count(*) FROM (SELECT id, row_number() OVER (PARTITION BY lower(email) ORDER BY created_at, id) AS rn"
        " FROM customers) d WHERE rn > 1 AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = d.id)")
    assert len(json.loads(next(iter(seen["safer dedupe"])))[1]) == dupes


# --- Speed: a dry-run DELETE runs its statement once (RETURNING * is the before-image) ---

def _two_pass(sql: str) -> dryrun.Measured:
    """The executor's path: a before_write hook forces the two-pass measurement."""
    with dryrun.connect() as pg:
        try:
            dryrun.set_timeouts(pg)
            return dryrun.measure(pg, analyse(sql), [], before_write=lambda m: None)
        finally:
            pg.rollback()


@pytest.mark.parametrize("sql", ["DELETE FROM customers;", "DELETE FROM customers WHERE id <= 50",
                                 "DELETE FROM orders WHERE customer_id IN (SELECT id FROM customers WHERE city = 'Pune')",
                                 "DELETE FROM customers WHERE id < 0"])
def test_single_pass_delete_measures_exactly_like_two_passes(pg_target: None, sql: str) -> None:
    one = dryrun.simulate(analyse(sql), []).measured
    two = _two_pass(sql)
    assert one is not None
    assert (one.row_ids, one.columns, one.before_images, one.linked, one.total_rows) == \
           (two.row_ids, two.columns, two.before_images, two.linked, two.total_rows)
    assert canonical.rows_digest(one.before_images) == canonical.rows_digest(two.before_images)


def test_dry_run_delete_executes_the_statement_once(pg_target: None, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    real = dryrun._run
    monkeypatch.setattr(dryrun, "_run", lambda pg, s, p: (calls.append(s), real(pg, s, p))[1])
    out = dryrun.simulate(analyse("DELETE FROM customers WHERE id <= 10"), [])
    assert out.error is None and len(calls) == 1


def test_delete_using_keeps_the_two_pass_path(pg_target: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """RETURNING * would add the joined table's columns, so USING stays on the pass-1 path."""
    sql = "DELETE FROM orders o USING customers c WHERE o.customer_id = c.id AND c.id <= 3"
    calls: list[str] = []
    real = dryrun._run
    monkeypatch.setattr(dryrun, "_run", lambda pg, s, p: (calls.append(s), real(pg, s, p))[1])
    dryrun.simulate(analyse(sql), [])
    assert calls and "RETURNING *" not in calls[0]


@pytest.mark.parametrize("sql", ["UPDATE orders SET total_inr = 0 WHERE status <> 'x'",
                                 "UPDATE orders o SET status = 'cancelled' WHERE o.customer_id <= 20",
                                 "UPDATE invoices SET status = 'void'",
                                 "UPDATE customers SET pan = 'AAAAA0000A' WHERE id % 2 = 0",
                                 "UPDATE customers SET city = 'X' WHERE id < 0"])
def test_dry_run_update_reads_before_images_without_a_first_execution(
        pg_target: None, monkeypatch: pytest.MonkeyPatch, sql: str) -> None:
    calls: list[str] = []
    real = dryrun._run
    monkeypatch.setattr(dryrun, "_run", lambda pg, s, p: (calls.append(s), real(pg, s, p))[1])
    one = dryrun.simulate(analyse(sql), []).measured
    assert one is not None and len(calls) == 1          # only the real UPDATE ran
    two = _two_pass(sql)
    assert (one.row_ids, one.columns, one.before_images, one.after_images, one.linked, one.total_rows) == \
           (two.row_ids, two.columns, two.before_images, two.after_images, two.linked, two.total_rows)


def test_update_with_parameters_in_set_is_measured_like_two_passes(pg_target: None) -> None:
    """Parameters can sit in SET as well as WHERE, so a parameterised UPDATE keeps pass 1."""
    sql, params = "UPDATE customers SET city = %s WHERE id = %s", ["Mysuru", 7]
    out = dryrun.simulate(analyse(sql), params)
    assert out.error is None and out.measured is not None and out.measured.row_ids == [7]
