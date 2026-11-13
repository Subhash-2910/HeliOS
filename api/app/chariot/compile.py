"""Compile an approved report into a WorkflowDefinition (spec 5.7).

Report proposals (a single SELECT) whose WHERE bounds one calendar month with two
date literals, e.g. `invoice_date >= '2026-10-01' AND invoice_date < '2026-11-01'`. Those
literals become the `month` parameter (rendered as %(month_start)s / %(month_end)s).

Also `INSERT INTO t (...) SELECT ...` of the same shape (e.g. saving the month's summary
into monthly_reports). The month-start literal may also appear in the select list. A write
workflow needs an explicit `max_rows_written`; its envelope comes from what the SQL touches.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Callable
from datetime import date
from typing import Any

import sqlglot
from sqlglot import exp

from app.chariot.envelope import profile
from app.schemas import WorkflowDefinition, WorkflowEnvelope, WorkflowFirstRun

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# table -> [(column, data_type), ...] from information_schema, in ordinal order.
SchemaColumnsFn = Callable[[list[str]], dict[str, list[tuple[str, str]]]]


class CompileError(ValueError):
    pass


def next_month(d: date) -> date:
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def month_bounds(month: str) -> tuple[date, date]:
    """'2026-10' -> (2026-10-01, 2026-11-01). Raises ValueError on a bad month."""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise ValueError(f"month must be YYYY-MM, got {month!r}")
    start = date(int(month[:4]), int(month[5:]), 1)
    return start, next_month(start)


def _parse(sql: str) -> tuple[exp.Expression, exp.Select]:
    """-> (statement, the SELECT that holds the month WHERE)."""
    try:
        stmts = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise CompileError(f"cannot parse: {e}") from None
    if len(stmts) == 1 and isinstance(stmts[0], exp.Select):
        return stmts[0], stmts[0]
    if (len(stmts) == 1 and isinstance(stmts[0], exp.Insert)
            and isinstance(stmts[0].expression, exp.Select)):
        return stmts[0], stmts[0].expression
    raise CompileError("only a single SELECT report or INSERT ... SELECT can be compiled")


def tables_of(ast: exp.Expression) -> list[str]:
    return sorted({t.name for t in ast.find_all(exp.Table)})


def templatise(sql: str) -> tuple[str, dict[str, dict[str, Any]], list[str], str]:
    """-> (template_sql, param_schema, tables_read, month the literals described)."""
    ast, select = _parse(sql)
    where = select.args.get("where")
    lits = [lit for lit in (where.find_all(exp.Literal) if where else [])
            if lit.is_string and DATE_RE.match(lit.this)]
    if len(lits) != 2:
        raise CompileError(f"expected exactly two date literals in WHERE, found {len(lits)}")
    lo, hi = sorted(lits, key=lambda lit: lit.this)
    start, end = date.fromisoformat(lo.this), date.fromisoformat(hi.this)
    if start.day != 1 or end != next_month(start):
        raise CompileError(f"{start}..{end} is not one calendar month")
    lo.replace(exp.Literal.string("__HELIOS_P_month_start__"))
    hi.replace(exp.Literal.string("__HELIOS_P_month_end__"))
    if ast is not select:  # INSERT ... SELECT '2026-10-01' AS month, ...: same parameter
        for item in select.expressions:
            for lit in list(item.find_all(exp.Literal)):
                if lit.is_string and lit.this == start.isoformat():
                    lit.replace(exp.Literal.string("__HELIOS_P_month_start__"))
    template = ast.sql(dialect="postgres")
    template = (template.replace("'__HELIOS_P_month_start__'", "%(month_start)s")
                        .replace("'__HELIOS_P_month_end__'", "%(month_end)s"))
    return template, {"month": {"type": "month", "required": True}}, tables_of(ast), start.strftime("%Y-%m")


def schema_hash(columns: dict[str, list[tuple[str, str]]]) -> str:
    """sha256 of the column lists of the tables the template touches. Any added, dropped,
    renamed or retyped column changes it and forces re-approval (409 SCHEMA_DRIFT)."""
    canonical = json.dumps({t: [list(c) for c in cols] for t, cols in sorted(columns.items())},
                           sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def first_run_from_session(conn: sqlite3.Connection, session_id: str | None) -> WorkflowFirstRun | None:
    """Sum the LLM calls of the approved LIVE session that produced the report."""
    if not session_id:
        return None
    row = conn.execute(
        "SELECT count(*), coalesce(sum(cost_inr), 0), coalesce(sum(duration_ms), 0), max(model),"
        " max(created_at) FROM llm_calls WHERE session_id = ?", (session_id,)).fetchone()
    if not row or row[0] == 0:
        return None
    return WorkflowFirstRun(llm_calls=row[0], cost_inr=round(row[1], 2), duration_ms=row[2],
                            model=row[3] or "unknown", recorded_at=row[4])


def compile_workflow(conn: sqlite3.Connection, *, sql: str, name: str, intent_key: str,
                     schema_columns: SchemaColumnsFn, first_run: WorkflowFirstRun,
                     source_proposal_id: str | None = None, created_at: str,
                     max_rows_written: int = 0) -> WorkflowDefinition:
    """Compile and save (insert, or bump the version of an existing intent_key)."""
    template, params, tables, _ = templatise(sql)
    cols = schema_columns(tables)
    missing = [t for t in tables if not cols.get(t)]
    if missing:
        raise CompileError(f"tables not found in the target database: {missing}")
    touched = profile(template)
    if touched.tables_written and max_rows_written <= 0:
        raise CompileError("a write workflow needs max_rows_written > 0 (its approved impact)")
    envelope = WorkflowEnvelope(tables_read=sorted(touched.tables_read),
                                tables_written=sorted(touched.tables_written),
                                max_rows_written=max_rows_written if touched.tables_written else 0,
                                allow_delete=False)
    prev = conn.execute("SELECT id, version FROM workflows WHERE intent_key = ?", (intent_key,)).fetchone()
    wf = WorkflowDefinition(
        id=prev[0] if prev else f"wf_{intent_key}", name=name, intent_key=intent_key,
        version=(prev[1] + 1) if prev else 1, template_sql=template, param_schema=params,
        envelope=envelope, schema_hash=schema_hash(cols), first_run=first_run)
    conn.execute(
        "INSERT INTO workflows (id, name, intent_key, version, template_sql, param_schema, envelope,"
        " schema_hash, source_proposal_id, first_run, enabled, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)"
        " ON CONFLICT(intent_key) DO UPDATE SET name=excluded.name, version=excluded.version,"
        " template_sql=excluded.template_sql, param_schema=excluded.param_schema,"
        " envelope=excluded.envelope, schema_hash=excluded.schema_hash,"
        " source_proposal_id=excluded.source_proposal_id, first_run=excluded.first_run",
        (wf.id, wf.name, wf.intent_key, wf.version, wf.template_sql,
         json.dumps({k: v.model_dump() for k, v in wf.param_schema.items()}),
         wf.envelope.model_dump_json(), wf.schema_hash, source_proposal_id,
         wf.first_run.model_dump_json(), created_at))
    conn.commit()
    return wf
