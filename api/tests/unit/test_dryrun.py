"""Dry run in a rolled-back transaction (spec 5.4, P0-4). Needs the seeded target; skips otherwise.

Expected numbers are read from the live database, never typed in.
"""

from __future__ import annotations

import sqlite3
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
