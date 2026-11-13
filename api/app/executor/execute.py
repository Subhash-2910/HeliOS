"""Execute an approved proposal (spec 5.6, contracts/canonical.md step 8).

    BEGIN; SET LOCAL timeouts
    lock the approved rows and the rows the statement touches now (SELECT ... FOR UPDATE)
    rebuild the canonical action with the stored proposal_id and expires_at -> hash
    hash != approved hash  -> ROLLBACK, STALE_STATE with the primary keys that differ
    capture undo data: target rows, cascaded children (recursively), SET NULL children
    write execution(status=pending) + undo_log to SQLite
    COMMIT; mark committed; audit; announce

The measurement is app.eye.dryrun.measure, the same code the preview used, so the commit-time
hash can only differ if the data did.
"""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg import sql as pgsql
from ulid import ULID

from app import audit, db_target
from app.errors import ApiError
from app.eye import canonical, dryrun, fkgraph
from app.eye import policy as eye_policy
from app.eye import gate as eye_review
from app.eye.analyse import Analysis, analyse
from app.schemas import HealthCounts
from app.ws import hub

COUNT_TABLES = tuple(HealthCounts.model_fields)   # the tables whose live counts the UI shows


class StaleState(Exception):
    """The data changed between the preview that was signed and the commit."""

    def __init__(self, changed_rows: list[Any], detail: str) -> None:
        super().__init__(detail)
        self.changed_rows, self.detail = changed_rows, detail


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def live_counts() -> dict[str, int]:
    """Row counts after an operation, over the read-only role (same keys as /api/health)."""
    try:
        return db_target.table_counts(COUNT_TABLES)
    except psycopg.Error:
        return {}


def execution_from_row(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "proposal_id": row["proposal_id"], "approval_id": row["approval_id"],
            "status": row["status"], "rows_affected": json.loads(row["rows_affected"]) if row["rows_affected"] else None,
            "duration_ms": row["duration_ms"], "error": row["error"], "created_at": row["created_at"]}


def list_executions(conn: sqlite3.Connection, limit: int = 50) -> list[dict[str, Any]]:
    """Every execution, newest first (ids are ULIDs, so they break ties within one second)."""
    rows = conn.execute("SELECT * FROM executions ORDER BY created_at DESC, id DESC LIMIT ?",
                        (max(1, min(limit, 200)),))
    return [execution_from_row(r) for r in rows]


# ---------------------------------------------------------------- undo capture

class _Capture:
    """Collects UndoRecords in the order undo must replay them: parents before children."""

    def __init__(self, pg: psycopg.Connection, analysis: Analysis, limit: int) -> None:
        self.pg, self.analysis, self.limit = pg, analysis, limit
        self.records: list[dict[str, Any]] = []
        self.affected: dict[str, int] = {}

    def _add(self, table: str, op: str, pk: dict[str, Any], before: Any, after: Any) -> None:
        if len(self.records) >= self.limit:
            raise dryrun.Unsupported(f"more than {self.limit:,} rows: too large to make undoable")
        self.records.append({"table": table, "op": op, "pk": pk, "before": before, "after": after})
        self.affected[table] = self.affected.get(table, 0) + 1

    def before_write(self, m: dryrun.Measured) -> None:
        """Called by measure() once the before-images are known and nothing has changed yet."""
        if self.analysis.statement_type != "DELETE":
            return
        for img in m.before_images:
            self._add(m.table, "delete", {m.pk: img[m.pk]}, img, None)
        # Children, breadth-first. `gone` holds the images of rows that will no longer exist.
        gone: dict[str, list[canonical.RowImage]] = {m.table: m.before_images}
        for edge in m.edges:                       # reachable() yields them in depth order
            parent_values = [img[edge.parent_column] for img in gone.get(edge.parent, [])]
            if not parent_values:
                continue
            child_pk = fkgraph.primary_key(self.pg, edge.child)
            if len(child_pk) != 1:
                raise dryrun.Unsupported(f"{edge.child} has no single-column primary key: cannot be undone")
            cur = self.pg.execute(pgsql.SQL("SELECT * FROM {} WHERE {} = ANY(%s) ORDER BY {} FOR UPDATE").format(
                pgsql.Identifier(edge.child), pgsql.Identifier(edge.column), pgsql.Identifier(child_pk[0])),
                (parent_values,))
            columns = [d.name for d in cur.description or []]
            images = [canonical.row_image(columns, r) for r in cur.fetchall()]
            if edge.on_delete == "CASCADE":
                for img in images:
                    self._add(edge.child, "delete", {child_pk[0]: img[child_pk[0]]}, img, None)
                gone.setdefault(edge.child, []).extend(images)
            elif edge.on_delete in ("SET NULL", "SET DEFAULT"):
                for img in images:
                    self._add(edge.child, "update", {child_pk[0]: img[child_pk[0]]},
                              {edge.column: img[edge.column]}, {edge.column: None})

    def after_write(self, m: dryrun.Measured) -> None:
        if self.analysis.statement_type == "UPDATE":
            after = {img[m.pk]: img for img in m.after_images}
            for img in m.before_images:
                self._add(m.table, "update", {m.pk: img[m.pk]}, img, after.get(img[m.pk]))
        elif self.analysis.statement_type == "INSERT":
            for img in m.after_images:
                self._add(m.table, "insert", {m.pk: img[m.pk]}, None, img)


def _changed_rows(approved: dict[str, str], m: dryrun.Measured) -> list[Any]:
    """Primary keys added, removed, or whose content differs from what was signed, ascending."""
    current = {str(img[m.pk]): canonical.row_hash(img) for img in m.before_images}
    typed = {str(v): v for v in m.row_ids}
    changed = [typed.get(k, int(k) if k.lstrip("-").isdigit() else k)
               for k in approved.keys() | current.keys() if approved.get(k) != current.get(k)]
    return sorted(changed, key=lambda v: (isinstance(v, str), v))


# ---------------------------------------------------------------- execute

def execute(conn: sqlite3.Connection, proposal_id: str, approval_id: str | None) -> dict[str, Any]:
    """Run the proposal's statement for real. With `approval_id` the proposal must be waiting for
    approval and its approved hash is re-checked inside the transaction; without one it must have
    been auto-approved by the Eye. Returns the Execution. Raises StaleState or ApiError."""
    row = eye_review.load_row(conn, proposal_id)
    allowed = eye_review.PENDING_STATUSES if approval_id else ("auto_approved",)
    if row["status"] not in allowed:
        raise ApiError(409, "NOT_PENDING", f"proposal is {row['status']} and cannot be executed",
                       {"status": row["status"]})
    extra = eye_review.stored(row)
    params = json.loads(row["params"])
    analysis = analyse(eye_review.executable_sql(conn, row))
    if analysis.statement_type not in ("INSERT", "UPDATE", "DELETE") or analysis.statement_count != 1:
        raise ApiError(403, "HARD_POLICY", "only a single reviewed INSERT, UPDATE or DELETE can be executed")
    policy = eye_policy.load(conn)

    execution_id = f"exec_{ULID()}"
    t0 = time.perf_counter()

    def fail(error: str) -> None:
        conn.rollback()
        conn.execute("DELETE FROM undo_log WHERE execution_id = ?", (execution_id,))
        conn.execute("DELETE FROM executions WHERE id = ?", (execution_id,))
        conn.execute(
            "INSERT INTO executions (id, proposal_id, approval_id, status, rows_affected, duration_ms,"
            " error, created_at) VALUES (?, ?, ?, 'failed', NULL, ?, ?, ?)",
            (execution_id, proposal_id, approval_id, round((time.perf_counter() - t0) * 1000), error, _now()))
        conn.execute("UPDATE proposals SET status = 'failed' WHERE id = ?", (proposal_id,))
        conn.commit()
        audit.append(conn, "executor", "execution.failed", execution_id, {"proposal_id": proposal_id, "error": error})

    try:
        pg = dryrun.connect()
    except psycopg.Error as e:
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    try:
        dryrun.set_timeouts(pg)
        capture = _Capture(pg, analysis, policy.max_undo_rows)
        m = dryrun.measure(pg, analysis, params, lock=True, lock_ids=extra.get("row_ids") or [],
                           before_write=capture.before_write)
        if approval_id:
            now = eye_review.canonical_for(proposal_id, analysis, params, m, row["expires_at"])
            if canonical.action_hash(now) != row["action_hash"]:
                pg.rollback()
                changed = _changed_rows(extra.get("row_hashes") or {}, m) if analysis.statement_type != "INSERT" else []
                raise StaleState(changed, "Rows changed since preview. Re-run the preview and sign again."
                                 if changed else "Linked records changed since preview. Re-run the preview and sign again.")
        capture.after_write(m)

        duration_ms = max(1, round((time.perf_counter() - t0) * 1000))
        conn.execute(
            "INSERT INTO executions (id, proposal_id, approval_id, status, rows_affected, duration_ms, error,"
            " created_at) VALUES (?, ?, ?, 'pending', ?, ?, NULL, ?)",
            (execution_id, proposal_id, approval_id, json.dumps(capture.affected), duration_ms, _now()))
        conn.executemany(
            "INSERT INTO undo_log (execution_id, seq, table_name, op, pk, before, after) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(execution_id, seq, r["table"], r["op"], json.dumps(r["pk"]),
              json.dumps(r["before"]) if r["before"] is not None else None,
              json.dumps(r["after"]) if r["after"] is not None else None)
             for seq, r in enumerate(capture.records, start=1)])
        conn.commit()
        pg.commit()        # the one place a write reaches the target database
    except StaleState:
        raise
    except (psycopg.Error, dryrun.Unsupported) as e:
        try:
            pg.rollback()
        except psycopg.Error:
            pass
        error = dryrun.describe_error(e)
        fail(error)
        raise ApiError(409, "EXECUTION_FAILED", f"nothing was changed: {error}",
                       {"execution_id": execution_id}) from None
    finally:
        pg.close()

    conn.execute("UPDATE executions SET status = 'committed' WHERE id = ?", (execution_id,))
    conn.execute("UPDATE proposals SET status = 'executed' WHERE id = ?", (proposal_id,))
    conn.commit()
    execution = execution_from_row(conn.execute("SELECT * FROM executions WHERE id = ?", (execution_id,)).fetchone())
    audit.append(conn, "executor", "execution.committed", execution_id, {
        "proposal_id": proposal_id, "approval_id": approval_id, "action_hash": row["action_hash"],
        "rows_affected": capture.affected, "undo_records": len(capture.records), "duration_ms": duration_ms})
    hub.emit_soon("execution.completed", {"execution": execution, "counts": live_counts()}, row["session_id"])
    return execution
