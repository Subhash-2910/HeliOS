"""Read-only access to the target Postgres (helios_ro role only). Never writes."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Sequence

import psycopg
from psycopg import sql as pgsql

from app.config import settings

# Every transaction on the target is bounded (spec 5.4, 10.3 "Dry run hangs on a lock"). The dry
# run and the executor use the same values (app.eye.dryrun re-exports them).
STATEMENT_TIMEOUT_MS = 3000
LOCK_TIMEOUT_MS = 500


def _json_value(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if v is None or isinstance(v, (int, float, str, bool)):
        return v
    return str(v)


def connect() -> psycopg.Connection:
    return psycopg.connect(settings.pg_ro_dsn, connect_timeout=2)


def set_timeouts(pg: psycopg.Connection, statement_ms: int | None = None, lock_ms: int | None = None) -> None:
    """SET LOCAL statement_timeout and lock_timeout: they last until the transaction ends, so the
    connection is never left with them. Opens the transaction if none is open yet."""
    statement_ms = STATEMENT_TIMEOUT_MS if statement_ms is None else statement_ms
    lock_ms = LOCK_TIMEOUT_MS if lock_ms is None else lock_ms
    pg.execute(pgsql.SQL("SET LOCAL statement_timeout = {}").format(pgsql.Literal(f"{statement_ms}ms")))
    pg.execute(pgsql.SQL("SET LOCAL lock_timeout = {}").format(pgsql.Literal(f"{lock_ms}ms")))


def schema_columns(tables: list[str]) -> dict[str, list[tuple[str, str]]]:
    """table -> [(column, data_type)] in ordinal order, from information_schema."""
    out: dict[str, list[tuple[str, str]]] = {t: [] for t in tables}
    with connect() as pg:
        set_timeouts(pg)
        for t, col, typ in pg.execute(
                "SELECT table_name, column_name, data_type FROM information_schema.columns"
                " WHERE table_schema = 'public' AND table_name = ANY(%s)"
                " ORDER BY table_name, ordinal_position", (tables,)):
            out[t].append((col, typ))
    return out


def table_counts(tables: Sequence[str]) -> dict[str, int]:
    """Exact row count of each table (the live numbers in the top bar and /api/health)."""
    with connect() as pg:
        pg.execute("SET TRANSACTION READ ONLY")
        set_timeouts(pg)
        out: dict[str, int] = {}
        for t in tables:
            row = pg.execute(pgsql.SQL("SELECT count(*) FROM {}").format(pgsql.Identifier(t))).fetchone()
            out[t] = int(row[0]) if row else 0
        return out


def run_select(sql: str, params: dict[str, Any]) -> tuple[list[str], list[list[Any]]]:
    with connect() as pg:
        pg.execute("SET TRANSACTION READ ONLY")
        set_timeouts(pg)
        cur = pg.execute(sql, params)
        columns = [d.name for d in cur.description or []]
        return columns, [[_json_value(v) for v in row] for row in cur.fetchall()]
