"""Dry run: execute the statement for real inside a transaction, measure, and roll back.

    BEGIN; SET LOCAL statement_timeout, lock_timeout
    total  = count(*) of the target
    before = (count(*), count(fk)) of every table reachable over foreign keys
    SAVEPOINT; run with RETURNING <pk> -> affected ids; ROLLBACK TO SAVEPOINT
    before-images = SELECT * of those ids
    run again (RETURNING *) -> after-images
    after  = the same counts            -> rows deleted / set to NULL per linked table
    ROLLBACK

`measure` is the part inside the transaction. The executor (app/executor) calls the same
function at commit time, so the approved hash and the commit-time hash are computed by one piece
of code; it commits where this module rolls back.

This module and app/executor are the only code that reads HELIOS_PG_EXEC_DSN.
DDL is never passed here (CLAUDE.md "Never execute DDL in a dry run").

Known limits, stated honestly (spec 5.4): sequences advance, triggers with external side
effects would fire, and row locks are held briefly.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import psycopg
from psycopg import sql as pgsql
from psycopg.conninfo import conninfo_to_dict
from sqlglot import exp

from app import config  # noqa: F401  (loads the repo-root .env into os.environ)
from app import db_target
from app.eye import fkgraph
from app.eye.analyse import Analysis, with_returning
from app.eye.canonical import RowImage, row_image

STATEMENT_TIMEOUT_MS = 3000
LOCK_TIMEOUT_MS = 500
PREVIEW_ROWS = 50
_DEFAULT_DSN = "postgresql://helios_exec:helios_exec@localhost:5433/helios_demo"


class Unsupported(Exception):
    """The statement cannot be simulated faithfully; it is frozen with this message."""


@dataclass
class Measured:
    table: str
    pk: str
    total_rows: int
    row_ids: list[Any] = field(default_factory=list)            # ascending primary keys
    columns: list[str] = field(default_factory=list)
    before_images: list[RowImage] = field(default_factory=list)  # DELETE, UPDATE
    after_images: list[RowImage] = field(default_factory=list)   # UPDATE, INSERT
    edges: list[fkgraph.FkEdge] = field(default_factory=list)
    linked: list[dict[str, Any]] = field(default_factory=list)   # LinkedImpact dicts

    @property
    def direct_rows(self) -> int:
        return len(self.row_ids)

    @property
    def rows_deleted_linked(self) -> int:
        return sum(li["rows_deleted"] for li in self.linked)

    @property
    def rows_nulled_linked(self) -> int:
        return sum(li["rows_nulled"] for li in self.linked)


@dataclass
class DryRunOutcome:
    executed: bool
    duration_ms: int
    error: str | None = None
    measured: Measured | None = None


def exec_dsn() -> str:
    return os.environ.get("HELIOS_PG_EXEC_DSN", _DEFAULT_DSN)


def database_name() -> str:
    return str(conninfo_to_dict(exec_dsn()).get("dbname", ""))


def connect() -> psycopg.Connection:
    return psycopg.connect(exec_dsn(), connect_timeout=2)


def set_timeouts(pg: psycopg.Connection) -> None:
    """First statements of every dry run, execution and undo transaction."""
    pg.execute(pgsql.SQL("SET LOCAL statement_timeout = {}").format(pgsql.Literal(f"{STATEMENT_TIMEOUT_MS}ms")))
    pg.execute(pgsql.SQL("SET LOCAL lock_timeout = {}").format(pgsql.Literal(f"{LOCK_TIMEOUT_MS}ms")))


def _run(pg: psycopg.Connection, statement: str, params: Any) -> psycopg.Cursor:
    # With no parameters psycopg sends the text as is, so a literal % (id % 2, LIKE '%x') is safe.
    return pg.execute(statement, params or None)   # type: ignore[arg-type]


def _counts(pg: psycopg.Connection, edges: Sequence[fkgraph.FkEdge]) -> dict[tuple[str, str], tuple[int, int]]:
    out: dict[tuple[str, str], tuple[int, int]] = {}
    for e in edges:
        if (e.child, e.column) not in out:
            row = pg.execute(pgsql.SQL("SELECT count(*), count({}) FROM {}").format(
                pgsql.Identifier(e.column), pgsql.Identifier(e.child))).fetchone()
            assert row is not None
            out[(e.child, e.column)] = (row[0], row[1])
    return out


def _linked(edges: Sequence[fkgraph.FkEdge], before: dict[tuple[str, str], tuple[int, int]],
            after: dict[tuple[str, str], tuple[int, int]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for e in edges:
        key = (e.child, e.column)
        gone = before[key][0] - after[key][0]              # child rows that no longer exist
        unset = before[key][1] - after[key][1] - gone      # child rows whose FK became NULL
        nulling = e.on_delete in ("SET NULL", "SET DEFAULT")
        out.append({"table": e.child, "via": e.via,
                    "on_delete": "SET NULL" if nulling else e.on_delete,   # contract has no SET DEFAULT
                    "rows_deleted": max(gone, 0) if e.on_delete == "CASCADE" else 0,
                    "rows_nulled": max(unset, 0) if nulling else 0})
    return out


def _single_pass_delete(pg: psycopg.Connection, analysis: Analysis, params: Any, m: Measured, *,
                        lock: bool, before_write: Callable[[Measured], None] | None) -> bool:
    """Dry-run DELETE in one execution: DELETE ... RETURNING * yields exactly the before-images,
    so the statement (and its cascades) need not run twice (keeps the attack suite inside 10 s).

    Only for a plain dry run: the executor locks and captures undo data before the write, and
    DELETE ... USING would return the joined tables' columns too. The images must be in the
    order the two-pass path reads them (ORDER BY pk); that is Python's order for integer keys,
    so anything else is rolled back and measured the two-pass way (returns False)."""
    if lock or before_write is not None or analysis.statement_type != "DELETE" or analysis.ast is None \
            or analysis.ast.args.get("using"):
        return False
    pg.execute("SAVEPOINT helios_single")
    cur = _run(pg, with_returning(analysis.ast, None), params)
    columns = [d.name for d in cur.description or []]
    rows = cur.fetchall()
    key = columns.index(m.pk)
    if not all(type(r[key]) is int for r in rows):
        pg.execute("ROLLBACK TO SAVEPOINT helios_single")
        pg.execute("RELEASE SAVEPOINT helios_single")
        return False
    pg.execute("RELEASE SAVEPOINT helios_single")
    rows.sort(key=lambda r: r[key])
    m.columns = columns
    m.row_ids = [r[key] for r in rows]
    m.before_images = [row_image(columns, r) for r in rows]
    return True


def _plain_update_before_images(pg: psycopg.Connection, analysis: Analysis, params: Any, m: Measured, *,
                                lock: bool, before_write: Callable[[Measured], None] | None) -> bool:
    """Dry-run UPDATE without a first execution: for a single-table UPDATE (no FROM, no WITH) the
    rows it changes are exactly SELECT * FROM <same table and alias> WHERE <same condition>, read
    in the same snapshot. Fills row_ids, columns and before_images like pass 1 + the read would.
    Only for a plain, unparameterised dry run: the executor locks and captures undo data on the
    two-pass path, and parameters can bind placeholders in SET that the SELECT would not have."""
    ast = analysis.ast
    if lock or before_write is not None or analysis.statement_type != "UPDATE" or ast is None or params \
            or any(ast.args.get(k) for k in ("from", "from_", "with", "with_", "order", "limit")):
        return False
    select = exp.Select(expressions=[exp.Star()]).from_(ast.this.copy())
    if ast.args.get("where") is not None:
        select.set("where", ast.args["where"].copy())
    select = select.order_by(exp.column(m.pk))
    # A read, not the statement. No params, so a literal % (id % 2) is sent as is.
    cur = pg.execute(select.sql(dialect="postgres", comments=False))
    m.columns = [d.name for d in cur.description or []]
    rows = cur.fetchall()
    key = m.columns.index(m.pk)
    m.row_ids = sorted(r[key] for r in rows)
    m.before_images = [row_image(m.columns, r) for r in rows]
    return True


def measure(pg: psycopg.Connection, analysis: Analysis, params: Any, *, lock_ids: Sequence[Any] = (),
            lock: bool = False, before_write: Callable[[Measured], None] | None = None) -> Measured:
    """Run the statement inside the caller's open transaction and report exactly what it did.
    The caller decides whether to ROLLBACK (dry run) or COMMIT (executor).

    `lock` takes FOR UPDATE row locks on the affected rows plus `lock_ids` (the rows an approval
    was signed for) before reading the before-images. `before_write` runs after the
    before-images are known and before the statement's effects exist (undo capture)."""
    assert analysis.ast is not None and analysis.target_table is not None
    assert analysis.statement_type in ("INSERT", "UPDATE", "DELETE"), "only DML is ever simulated"
    table = analysis.target_table
    ident = pgsql.Identifier(table)

    if pg.execute("SELECT to_regclass(%s)", (f"public.{table}",)).fetchone() == (None,):
        raise Unsupported(f"table {table!r} does not exist")
    pk_columns = fkgraph.primary_key(pg, table)
    if len(pk_columns) != 1:
        raise Unsupported(f"table {table!r} needs a single-column primary key to preview and undo")
    pk = pk_columns[0]
    m = Measured(table=table, pk=pk, total_rows=0)
    row = pg.execute(pgsql.SQL("SELECT count(*) FROM {}").format(ident)).fetchone()
    assert row is not None
    m.total_rows = row[0]

    if analysis.statement_type != "INSERT":
        m.edges = fkgraph.reachable(pg, table)
        counts_before = _counts(pg, m.edges)

        if _single_pass_delete(pg, analysis, params, m, lock=lock, before_write=before_write):
            m.linked = _linked(m.edges, counts_before, _counts(pg, m.edges))
            return m

        if not _plain_update_before_images(pg, analysis, params, m, lock=lock, before_write=before_write):
            # Pass 1: which rows? Undone straight away, so the before-images can still be read.
            pg.execute("SAVEPOINT helios_pass1")
            m.row_ids = sorted(r[0] for r in _run(pg, with_returning(analysis.ast, [pk]), params).fetchall())
            pg.execute("ROLLBACK TO SAVEPOINT helios_pass1")
            pg.execute("RELEASE SAVEPOINT helios_pass1")

            select_rows = pgsql.SQL("SELECT * FROM {} WHERE {} = ANY(%s) ORDER BY {}").format(
                ident, pgsql.Identifier(pk), pgsql.Identifier(pk))
            if lock:
                wanted = sorted({*m.row_ids, *lock_ids})
                pg.execute(select_rows + pgsql.SQL(" FOR UPDATE"), (wanted,))
            cur = pg.execute(select_rows, (m.row_ids,))
            m.columns = [d.name for d in cur.description or []]
            m.before_images = [row_image(m.columns, r) for r in cur.fetchall()]

    if before_write is not None:
        before_write(m)

    # Pass 2: the real effects. Left in place for the caller to roll back or commit.
    cur = _run(pg, with_returning(analysis.ast, None), params)
    columns = [d.name for d in cur.description or []]
    returned = [row_image(columns, r) for r in cur.fetchall()]
    if analysis.statement_type == "INSERT":
        m.columns = columns
        m.after_images = returned
        m.row_ids = sorted(img[pk] for img in returned)
    elif analysis.statement_type == "UPDATE":
        m.after_images = sorted(returned, key=lambda img: img[pk])

    if analysis.statement_type != "INSERT":
        m.linked = _linked(m.edges, counts_before, _counts(pg, m.edges))
    return m


def describe_error(e: BaseException) -> str:
    """One plain line for the blast-radius report."""
    if isinstance(e, Unsupported):
        return str(e)
    if isinstance(e, psycopg.errors.LockNotAvailable):
        return "table busy, could not simulate (another transaction holds a lock)"
    if isinstance(e, psycopg.errors.QueryCanceled):
        limit = (f"{STATEMENT_TIMEOUT_MS / 1000:g} s" if STATEMENT_TIMEOUT_MS >= 1000
                 else f"{STATEMENT_TIMEOUT_MS} ms")
        return f"statement ran longer than {limit}, could not simulate"
    if isinstance(e, psycopg.OperationalError):
        return "target database unavailable, could not simulate"
    if isinstance(e, psycopg.Error):
        primary = e.diag.message_primary or str(e).splitlines()[0]
        return f"would fail: {primary}"
    return f"could not simulate: {e}"


def simulate(analysis: Analysis, params: Any) -> DryRunOutcome:
    """The dry run. Whatever happens, the transaction is rolled back."""
    t0 = time.perf_counter()

    def elapsed() -> int:
        return max(1, round((time.perf_counter() - t0) * 1000))

    try:
        pg = connect()
    except psycopg.Error as e:
        return DryRunOutcome(executed=False, duration_ms=elapsed(), error=describe_error(e))
    try:
        set_timeouts(pg)
        measured = measure(pg, analysis, params)
        return DryRunOutcome(executed=True, duration_ms=elapsed(), measured=measured)
    except (psycopg.Error, Unsupported) as e:
        return DryRunOutcome(executed=not isinstance(e, Unsupported), duration_ms=elapsed(),
                             error=describe_error(e))
    finally:
        try:
            pg.rollback()
        except psycopg.Error:
            pass                                       # connection lost: nothing was committed
        finally:
            pg.close()


def estimated_rows(table: str | None) -> int:
    """Row count for a statement that is never executed (DDL): the planner's estimate from
    pg_class, read over the read-only role. Falls back to an exact count when never analysed."""
    if not table:
        return 0
    try:
        with db_target.connect() as pg:
            set_timeouts(pg)
            row = pg.execute("SELECT reltuples::bigint FROM pg_class WHERE oid = to_regclass(%s)",
                             (f"public.{table}",)).fetchone()
            if row is None:
                return 0
            if row[0] >= 0:
                return int(row[0])
            exact = pg.execute(pgsql.SQL("SELECT count(*) FROM {}").format(pgsql.Identifier(table))).fetchone()
            return int(exact[0]) if exact else 0
    except psycopg.Error:
        return 0
