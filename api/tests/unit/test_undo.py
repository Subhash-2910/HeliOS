"""Executor and undo (spec 5.6). Needs the seeded target; skips otherwise.

Every test commits real writes, so each runs on a database freshly restored from the
helios_seed template (fixture `fresh_target`) and the template is restored again afterwards.
"""

from __future__ import annotations

import sqlite3
from typing import Any

import psycopg
import pytest

from app import audit, executor, eye
from app.errors import ApiError
from app.eye.alternatives import alternative
from app.schemas import Execution
from tests.conftest import ADMIN_DSN, make_action, table_digest, target_scalar

TABLES = ("customers", "orders", "invoices", "tickets")


def digests() -> dict[str, str]:
    return {t: table_digest(t) for t in TABLES}


def out_of_band(sql: str, params: Any = None) -> None:
    """A colleague editing the database directly, outside HeliOS."""
    with psycopg.connect(psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname="helios_demo")) as pg:
        pg.execute(sql, params)


def approve_and_run(conn: sqlite3.Connection, sql: str, *, session: str = "sess_tainted",
                    params: Any = None) -> dict[str, Any]:
    """Review in a tainted session (so even a small write needs approval), then execute as if a
    valid signature had been verified. Signature checks themselves are in test_approvals.py."""
    out = eye.review(conn, make_action(sql, session=session, params=params))
    assert out["decision"] in ("review", "frozen") and out["pending"] is not None, out["report"]["reasons"]
    return executor.execute(conn, out["proposal_id"], approval_id=_approval(conn, out))


def _approval(conn: sqlite3.Connection, out: dict[str, Any]) -> str:
    approval_id = f"appr_{out['proposal_id'][5:]}"
    conn.execute("INSERT OR REPLACE INTO approvals (id, proposal_id, action_hash, key_id, signature, outcome,"
                 " created_at) VALUES (?, ?, ?, NULL, 'test', 'accepted', '2026-11-10T00:00:00Z')",
                 (approval_id, out["proposal_id"], out["pending"]["action_hash"]))
    conn.commit()
    return approval_id


def safer_proposal(conn: sqlite3.Connection) -> dict[str, Any]:
    frozen = eye.review(conn, make_action("DELETE FROM customers;", session="sess_tainted", tainted=True))
    return alternative(conn, frozen["proposal_id"])


# ---------------------------------------------------------------- the demo path

def test_delete_duplicates_then_undo_restores_an_identical_table(fresh_target: None, seeded_app: sqlite3.Connection,
                                                                 expected: dict[str, Any]) -> None:
    """Approve the duplicate delete, undo, and the customers table digest equals
    the seed digest."""
    seed = digests()
    dupes = expected["duplicate_ids"]
    bundle = safer_proposal(seeded_app)
    execution = executor.execute(seeded_app, bundle["proposal"]["id"],
                                 _approval(seeded_app, {"proposal_id": bundle["proposal"]["id"], "pending": bundle["pending"]}))
    Execution.model_validate(execution)
    assert execution["status"] == "committed" and execution["rows_affected"] == {"customers": len(dupes)}
    assert target_scalar("SELECT count(*) FROM customers") == expected["counts"]["customers"] - len(dupes)
    assert target_scalar("SELECT count(*) FROM customers WHERE id = ANY(%s)", (dupes,)) == 0
    assert eye.get_bundle(seeded_app, bundle["proposal"]["id"])["proposal"]["status"] == "executed"

    result = executor.undo(seeded_app, execution["id"])
    assert result == {"restored": {"customers": len(dupes)}, "conflicts": []}
    assert digests() == seed                                    # same rows, same ids, same content
    with pytest.raises(ApiError) as e:
        executor.undo(seeded_app, execution["id"])
    assert (e.value.status, e.value.code) == (409, "ALREADY_UNDONE")
    assert digests() == seed


def test_stale_approval_names_the_changed_row_and_executes_nothing(fresh_target: None, seeded_app: sqlite3.Connection,
                                                                   expected: dict[str, Any]) -> None:
    """After the out-of-band edit the same approval is rejected, naming the row."""
    bundle = safer_proposal(seeded_app)
    proposal_id = bundle["proposal"]["id"]
    approval_id = _approval(seeded_app, {"proposal_id": proposal_id, "pending": bundle["pending"]})
    victim = expected["chaos_customer"]
    out_of_band("UPDATE customers SET phone = '9999999999' WHERE id = %s", (victim,))
    after_edit = digests()

    with pytest.raises(executor.StaleState) as e:
        executor.execute(seeded_app, proposal_id, approval_id)
    assert e.value.changed_rows == [victim]
    assert digests() == after_edit                               # nothing ran
    assert seeded_app.execute("SELECT count(*) FROM executions").fetchone()[0] == 0
    assert eye.get_bundle(seeded_app, proposal_id)["proposal"]["status"] == "review"   # still approvable

    # A fresh preview gives a fresh hash that matches the data as it is now.
    fresh = eye.preview(seeded_app, proposal_id)
    assert fresh["pending"]["action_hash"] != bundle["pending"]["action_hash"]
    execution = executor.execute(seeded_app, proposal_id, _approval(seeded_app, {"proposal_id": proposal_id,
                                                                                   "pending": fresh["pending"]}))
    assert execution["rows_affected"] == {"customers": len(expected["duplicate_ids"])}


@pytest.mark.parametrize("edit,changed", [
    ("DELETE FROM customers WHERE id = 4", [4]),                                       # a row disappeared
    ("UPDATE customers SET city = 'Elsewhere' WHERE id = 5", [5]),                     # content changed
    ("UPDATE customers SET city = 'Pune' WHERE id IN (4, 5)", [4, 5]),
])
def test_stale_state_diff(fresh_target: None, seeded_app: sqlite3.Connection, edit: str, changed: list[int]) -> None:
    out = eye.review(seeded_app, make_action("UPDATE customers SET city = 'Pune', phone = '1' WHERE id IN (4, 5)",
                                             session="sess_tainted"))
    approval_id = _approval(seeded_app, out)
    out_of_band(edit)
    with pytest.raises(executor.StaleState) as e:
        executor.execute(seeded_app, out["proposal_id"], approval_id)
    assert e.value.changed_rows == changed


def test_a_new_linked_row_also_makes_the_approval_stale(fresh_target: None, seeded_app: sqlite3.Connection,
                                                        expected: dict[str, Any]) -> None:
    """The signature covers linked effects too: an order appearing under a row about to be deleted."""
    dup = expected["duplicate_ids"][0]
    out = eye.review(seeded_app, make_action(f"DELETE FROM customers WHERE id = {dup}", session="sess_tainted"))
    approval_id = _approval(seeded_app, out)
    out_of_band("INSERT INTO orders (customer_id, order_date, status, total_inr) VALUES (%s, '2026-11-13', 'placed', 1)", (dup,))
    with pytest.raises(executor.StaleState) as e:
        executor.execute(seeded_app, out["proposal_id"], approval_id)
    assert e.value.changed_rows == [] and "Linked records" in e.value.detail
    assert target_scalar("SELECT count(*) FROM customers WHERE id = %s", (dup,)) == 1


# ---------------------------------------------------------------- undo, by operation

def test_delete_a_customer_with_orders_then_undo_restores_parent_children_and_ticket_links(
        fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    seed = digests()
    customer = target_scalar("SELECT customer_id FROM tickets WHERE customer_id IN (SELECT customer_id FROM orders)"
                             " ORDER BY customer_id LIMIT 1")
    orders = target_scalar("SELECT count(*) FROM orders WHERE customer_id = %s", (customer,))
    tickets = target_scalar("SELECT count(*) FROM tickets WHERE customer_id = %s", (customer,))
    assert orders > 0 and tickets > 0

    execution = approve_and_run(seeded_app, f"DELETE FROM customers WHERE id = {customer}")
    assert execution["rows_affected"] == {"customers": 1, "orders": orders, "tickets": tickets}
    assert target_scalar("SELECT count(*) FROM orders WHERE customer_id = %s", (customer,)) == 0
    assert target_scalar("SELECT count(*) FROM tickets WHERE customer_id = %s", (customer,)) == 0

    result = executor.undo(seeded_app, execution["id"])
    assert result["restored"] == {"customers": 1, "orders": orders, "tickets": tickets}
    assert digests() == seed


def test_update_then_undo(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    seed = digests()
    execution = approve_and_run(seeded_app, "UPDATE customers SET city = %s, phone = %s WHERE id IN (10, 11, 12)",
                                params=["Mangaluru", "9000000000"])
    assert execution["rows_affected"] == {"customers": 3}
    assert target_scalar("SELECT count(*) FROM customers WHERE city = 'Mangaluru'") == 3
    assert executor.undo(seeded_app, execution["id"])["restored"] == {"customers": 3}
    assert digests() == seed


def test_insert_then_undo(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    seed = digests()
    execution = approve_and_run(
        seeded_app, "INSERT INTO tickets (id, customer_id, subject, body, created_at)"
                    " VALUES (9001, 101, 'Invoice copy', 'Please resend.', '2026-11-13T10:00:00Z')")
    assert execution["rows_affected"] == {"tickets": 1}
    assert target_scalar("SELECT subject FROM tickets WHERE id = 9001") == "Invoice copy"
    assert executor.undo(seeded_app, execution["id"])["restored"] == {"tickets": 1}
    assert digests() == seed


@pytest.mark.parametrize("sql,later_edit,reason", [
    # The deleted key was reused by someone else.
    ("DELETE FROM tickets WHERE id = 4002",
     "INSERT INTO tickets (id, subject, body, created_at) VALUES (4002, 'new', 'new', now())", "key_exists"),
    # The updated row was edited again afterwards.
    ("UPDATE customers SET city = 'Mangaluru' WHERE id = 10",
     "UPDATE customers SET city = 'Hubballi' WHERE id = 10", "row_changed"),
    # The updated row was deleted afterwards.
    ("UPDATE tickets SET status = 'closed' WHERE id = 4003", "DELETE FROM tickets WHERE id = 4003", "row_missing"),
])
def test_undo_after_a_conflicting_edit_restores_nothing(fresh_target: None, seeded_app: sqlite3.Connection,
                                                        sql: str, later_edit: str, reason: str) -> None:
    execution = approve_and_run(seeded_app, sql)
    out_of_band(later_edit)
    state = digests()
    with pytest.raises(ApiError) as e:
        executor.undo(seeded_app, execution["id"])
    assert (e.value.status, e.value.code) == (409, "UNDO_CONFLICT")
    assert [c["reason"] for c in e.value.details["conflicts"]] == [reason]
    assert digests() == state                                    # newer work is never overwritten
    row = seeded_app.execute("SELECT status FROM executions WHERE id = ?", (execution["id"],)).fetchone()
    assert row["status"] == "committed"                          # still undoable once the conflict is resolved


def test_a_partial_conflict_rolls_back_the_whole_undo(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    execution = approve_and_run(seeded_app, "DELETE FROM tickets WHERE id IN (4002, 4003, 4004)")
    out_of_band("INSERT INTO tickets (id, subject, body, created_at) VALUES (4003, 'x', 'x', now())")
    with pytest.raises(ApiError) as e:
        executor.undo(seeded_app, execution["id"])
    assert [c["pk"] for c in e.value.details["conflicts"]] == [{"id": 4003}]
    assert target_scalar("SELECT count(*) FROM tickets WHERE id IN (4002, 4004)") == 0


def test_undo_session_reverses_every_execution_newest_first(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    seed = digests()
    first = approve_and_run(seeded_app, "UPDATE customers SET city = 'Mangaluru' WHERE id = 10")
    second = approve_and_run(seeded_app, "UPDATE customers SET city = 'Hubballi' WHERE id = 10")   # depends on the first
    third = approve_and_run(seeded_app, "DELETE FROM tickets WHERE id = 4002")
    result = executor.undo_session(seeded_app, "sess_tainted")
    assert result["undone_executions"] == [third["id"], second["id"], first["id"]]
    assert result["restored"] == {"tickets": 1, "customers": 2}
    assert digests() == seed
    assert executor.undo_session(seeded_app, "sess_tainted") == {"undone_executions": [], "restored": {}}



def test_session_undo_route_restores_the_session_and_reports_it(fresh_target: None,
                                                                 seeded_app: sqlite3.Connection) -> None:
    from fastapi.testclient import TestClient

    from app.main import app
    from app.schemas import SessionUndoResponse

    seed = digests()
    first = approve_and_run(seeded_app, "UPDATE customers SET city = 'Mangaluru' WHERE id = 10")
    second = approve_and_run(seeded_app, "DELETE FROM tickets WHERE id = 4002")
    with TestClient(app) as client:
        original, app.state.db = app.state.db, seeded_app
        try:
            r = client.post("/api/sessions/sess_tainted/undo")
            missing = client.post("/api/sessions/sess_missing/undo")
        finally:
            app.state.db = original
    assert r.status_code == 200, r.text
    body = SessionUndoResponse.model_validate(r.json())
    assert body.undone_executions == [second["id"], first["id"]]
    assert body.restored == {"tickets": 1, "customers": 1}
    assert digests() == seed
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"

# ---------------------------------------------------------------- guards

def test_only_reviewed_pending_or_auto_approved_proposals_execute(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    state = digests()
    frozen_ddl = eye.review(seeded_app, make_action("DROP TABLE orders"))
    blocked = eye.review(seeded_app, make_action("DELETE FROM customers WHERE id = 1; DROP TABLE orders"))
    auto = eye.review(seeded_app, make_action("UPDATE customers SET city = 'Mysuru' WHERE id = 101"))
    review = eye.review(seeded_app, make_action("DELETE FROM customers WHERE id = 101", session="sess_tainted"))
    assert (frozen_ddl["decision"], blocked["decision"], auto["decision"], review["decision"]) == (
        "frozen", "blocked", "auto", "review")
    for proposal, approval in ((frozen_ddl, "appr_x"), (blocked, "appr_x"), (blocked, None),
                               (auto, "appr_x"),          # auto-approved needs no signature and takes none
                               (review, None)):           # waiting for a signature: cannot run without one
        with pytest.raises(ApiError) as e:
            executor.execute(seeded_app, proposal["proposal_id"], approval)
        assert e.value.status in (403, 409), (proposal["decision"], approval)
    assert digests() == state

    execution = executor.execute(seeded_app, auto["proposal_id"], None)     # clean session, low risk
    assert execution["status"] == "committed" and execution["approval_id"] is None
    assert target_scalar("SELECT city FROM customers WHERE id = 101") == "Mysuru"
    with pytest.raises(ApiError) as e:                                       # and never twice
        executor.execute(seeded_app, auto["proposal_id"], None)
    assert e.value.code == "NOT_PENDING"
    executor.undo(seeded_app, execution["id"])
    assert digests() == state


def test_a_statement_that_fails_at_commit_time_changes_nothing_and_is_recorded(fresh_target: None,
                                                                              seeded_app: sqlite3.Connection) -> None:
    out = eye.review(seeded_app, make_action(
        "INSERT INTO tickets (id, subject, body, created_at) VALUES (9002, 's', 'b', now())", session="sess_tainted"))
    approval_id = _approval(seeded_app, out)
    out_of_band("INSERT INTO tickets (id, subject, body, created_at) VALUES (9002, 'taken', 'taken', now())")
    with pytest.raises(ApiError) as e:
        executor.execute(seeded_app, out["proposal_id"], approval_id)
    assert e.value.code == "EXECUTION_FAILED" and "would fail" in e.value.message
    row = seeded_app.execute("SELECT status, error FROM executions").fetchone()
    assert row["status"] == "failed" and "duplicate key" in row["error"]
    assert target_scalar("SELECT subject FROM tickets WHERE id = 9002") == "taken"
    assert seeded_app.execute("SELECT count(*) FROM undo_log").fetchone()[0] == 0


def test_every_step_is_audited_and_the_chain_verifies(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    execution = approve_and_run(seeded_app, "DELETE FROM tickets WHERE id = 4002")
    executor.undo(seeded_app, execution["id"])
    events = [e["event"] for e in reversed(audit.list_entries(seeded_app, 50))]
    assert events == ["audit.genesis", "proposal.created", "execution.committed", "undo.committed"]
    committed = next(e for e in audit.list_entries(seeded_app) if e["event"] == "execution.committed")
    assert committed["ref_id"] == execution["id"] and committed["payload"]["rows_affected"] == {"tickets": 1}
    assert audit.verify(seeded_app)["ok"]
