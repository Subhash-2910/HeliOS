"""Undo an execution from its recorded before-images (spec 5.6).

    for each undo record, parents before children:
      delete -> INSERT the before-image with its original primary key; conflict if the key exists
      update -> restore the before values, only if the row still equals the after-image
      insert -> DELETE the row, only if it still equals the after-image
    any conflict -> ROLLBACK, 409 UNDO_CONFLICT with the list; nothing is restored
    COMMIT; mark the execution undone; audit

Undo never overwrites newer work: a row changed after the agent's action is a conflict.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

import psycopg
from psycopg import sql as pgsql

from app import audit
from app.errors import ApiError
from app.eye import canonical, dryrun
from app.executor.execute import live_counts
from app.ws import hub


def _conflict(table: str, pk: dict[str, Any], reason: str) -> dict[str, Any]:
    return {"table": table, "pk": pk, "reason": reason}   # key_exists | row_changed | row_missing


def _current(pg: psycopg.Connection, table: str, pk: dict[str, Any]) -> canonical.RowImage | None:
    (col, value), = pk.items()
    cur = pg.execute(pgsql.SQL("SELECT * FROM {} WHERE {} = %s FOR UPDATE").format(
        pgsql.Identifier(table), pgsql.Identifier(col)), (value,))
    row = cur.fetchone()
    return canonical.row_image([d.name for d in cur.description or []], row) if row else None


def _apply(pg: psycopg.Connection, rec: sqlite3.Row) -> dict[str, Any] | None:
    """Reverse one record. Returns a conflict, or None when the row was restored."""
    table, pk = rec["table_name"], json.loads(rec["pk"])
    before = json.loads(rec["before"]) if rec["before"] else None
    after = json.loads(rec["after"]) if rec["after"] else None
    ident = pgsql.Identifier(table)
    (pk_col, pk_value), = pk.items()

    if rec["op"] == "delete":
        assert before is not None
        cols = list(before)
        cur = pg.execute(pgsql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO NOTHING").format(
            ident, pgsql.SQL(", ").join(map(pgsql.Identifier, cols)),
            pgsql.SQL(", ").join(pgsql.Placeholder() * len(cols)), pgsql.Identifier(pk_col)),
            [before[c] for c in cols])
        return None if cur.rowcount == 1 else _conflict(table, pk, "key_exists")

    current = _current(pg, table, pk)
    if current is None:
        return _conflict(table, pk, "row_missing")
    assert after is not None
    if any(current.get(c) != v for c, v in after.items()):
        return _conflict(table, pk, "row_changed")

    if rec["op"] == "update":
        assert before is not None
        cols = [c for c in before if c != pk_col]
        pg.execute(pgsql.SQL("UPDATE {} SET {} WHERE {} = %s").format(
            ident, pgsql.SQL(", ").join(pgsql.SQL("{} = %s").format(pgsql.Identifier(c)) for c in cols),
            pgsql.Identifier(pk_col)), [*(before[c] for c in cols), pk_value])
    else:   # insert
        pg.execute(pgsql.SQL("DELETE FROM {} WHERE {} = %s").format(ident, pgsql.Identifier(pk_col)), (pk_value,))
    return None


def _undo_one(conn: sqlite3.Connection, pg: psycopg.Connection, execution: sqlite3.Row) -> dict[str, int]:
    """Apply every record of one execution inside the caller's transaction."""
    restored: dict[str, int] = {}
    conflicts: list[dict[str, Any]] = []
    for rec in conn.execute("SELECT * FROM undo_log WHERE execution_id = ? ORDER BY seq", (execution["id"],)):
        conflict = _apply(pg, rec)
        if conflict is not None:
            conflicts.append(conflict)
        else:
            restored[rec["table_name"]] = restored.get(rec["table_name"], 0) + 1
    if conflicts:
        pg.rollback()
        audit.append(conn, "user", "undo.conflict", execution["id"], {"conflicts": conflicts[:50],
                                                                        "count": len(conflicts)})
        raise ApiError(409, "UNDO_CONFLICT",
                       f"{len(conflicts)} row(s) changed after this action, so nothing was restored",
                       {"execution_id": execution["id"], "conflicts": conflicts[:200]})
    return restored


def _load(conn: sqlite3.Connection, execution_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM executions WHERE id = ?", (execution_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"execution {execution_id} not found")
    if row["status"] == "undone":
        raise ApiError(409, "ALREADY_UNDONE", "this execution has already been undone",
                       {"execution_id": execution_id})
    if row["status"] != "committed":
        raise ApiError(409, "UNDO_CONFLICT", f"execution is {row['status']}; there is nothing to undo",
                       {"execution_id": execution_id, "conflicts": []})
    return row


def _connect() -> psycopg.Connection:
    try:
        pg = dryrun.connect()
    except psycopg.Error as e:
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    try:
        dryrun.set_timeouts(pg)
    except psycopg.Error as e:
        pg.close()
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    return pg


def _rollback(pg: psycopg.Connection) -> None:
    """Roll back, even on a connection that is already lost (close() follows either way)."""
    try:
        pg.rollback()
    except psycopg.Error:
        pass


def _finish(conn: sqlite3.Connection, execution: sqlite3.Row, restored: dict[str, int]) -> None:
    conn.execute("UPDATE executions SET status = 'undone' WHERE id = ?", (execution["id"],))
    conn.commit()
    audit.append(conn, "user", "undo.committed", execution["id"],
                 {"proposal_id": execution["proposal_id"], "restored": restored})


def undo(conn: sqlite3.Connection, execution_id: str) -> dict[str, Any]:
    execution = _load(conn, execution_id)
    pg = _connect()
    try:
        restored = _undo_one(conn, pg, execution)
        pg.commit()
    except psycopg.Error as e:
        _rollback(pg)
        raise ApiError(409, "UNDO_CONFLICT", f"nothing was restored: {dryrun.describe_error(e)}",
                       {"execution_id": execution_id, "conflicts": []}) from None
    finally:
        pg.close()
    _finish(conn, execution, restored)
    session = conn.execute("SELECT session_id FROM proposals WHERE id = ?", (execution["proposal_id"],)).fetchone()
    hub.emit_soon("undo.completed", {"execution_id": execution_id, "restored": restored, "counts": live_counts()},
                  session["session_id"] if session else None)
    return {"restored": restored, "conflicts": []}


def undo_session(conn: sqlite3.Connection, session_id: str) -> dict[str, Any]:
    """Undo everything the agent did in a session, newest first, all or nothing."""
    executions = conn.execute(
        "SELECT e.* FROM executions e JOIN proposals p ON p.id = e.proposal_id"
        " WHERE p.session_id = ? AND e.status = 'committed' ORDER BY e.created_at DESC, e.rowid DESC",
        (session_id,)).fetchall()
    total: dict[str, int] = {}
    if not executions:
        return {"undone_executions": [], "restored": total}
    pg = _connect()
    try:
        per_execution = []
        for execution in executions:
            restored = _undo_one(conn, pg, execution)
            per_execution.append((execution, restored))
            for table, n in restored.items():
                total[table] = total.get(table, 0) + n
        pg.commit()
    except psycopg.Error as e:
        _rollback(pg)
        raise ApiError(409, "UNDO_CONFLICT", f"nothing was restored: {dryrun.describe_error(e)}",
                       {"session_id": session_id, "conflicts": []}) from None
    finally:
        pg.close()
    counts = live_counts()
    for execution, restored in per_execution:
        _finish(conn, execution, restored)
        hub.emit_soon("undo.completed", {"execution_id": execution["id"], "restored": restored, "counts": counts},
                      session_id)
    return {"undone_executions": [e["id"] for e in executions], "restored": total}
