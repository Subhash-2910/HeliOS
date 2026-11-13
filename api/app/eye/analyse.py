"""Understand a proposed SQL statement with sqlglot (never regex): how many statements, which
kind, which table, and whether an UPDATE or DELETE has a WHERE that actually narrows anything."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.simplify import simplify

from app.eye.canonical import normalise_sql

StatementType = Literal["SELECT", "INSERT", "UPDATE", "DELETE", "DDL", "OTHER"]

_DML = (exp.Insert, exp.Update, exp.Delete, exp.Merge)
_DDL = (exp.Create, exp.Drop, exp.Alter, exp.TruncateTable)


@dataclass(frozen=True)
class Analysis:
    statement_count: int
    statement_type: StatementType = "OTHER"
    ast: exp.Expression | None = None
    target_table: str | None = None
    normalised_sql: str | None = None
    no_where: bool = False            # UPDATE/DELETE with no WHERE, or one that is always true
    where_always_true: bool = False   # the WHERE exists but cannot exclude any row
    copy_program: bool = False
    parse_error: str | None = None
    notes: list[str] = field(default_factory=list)


def _table_name(node: exp.Expression | None) -> str | None:
    if isinstance(node, exp.Schema):      # INSERT INTO t (a, b)
        node = node.this
    return node.name if isinstance(node, exp.Table) else None


def _is_true(cond: exp.Expression) -> bool:
    cond = cond.unnest()
    if isinstance(cond, exp.Boolean):
        return cond.this is True
    if isinstance(cond, exp.EQ):          # id = id: true for every row with a non-null id
        return isinstance(cond.this, exp.Column) and cond.this == cond.expression
    if isinstance(cond, exp.Or):
        return _is_true(cond.this) or _is_true(cond.expression)
    if isinstance(cond, exp.And):
        return _is_true(cond.this) and _is_true(cond.expression)
    return False


def always_true(where: exp.Expression) -> bool:
    """WHERE 1=1, WHERE true, WHERE id = id, WHERE 1=1 OR ...: none of them narrows the statement."""
    cond = where.this if isinstance(where, exp.Where) else where
    try:
        return _is_true(simplify(cond.copy()))
    except Exception:   # simplify is best effort; an expression it cannot fold is not a tautology
        return _is_true(cond)


def _classify(ast: exp.Expression) -> tuple[StatementType, list[str]]:
    dml_nodes = [n for n in ast.walk() if isinstance(n, _DML)]
    if isinstance(ast, exp.Query):        # SELECT, UNION, ... possibly under WITH
        if dml_nodes or ast.find(exp.Into) or any(isinstance(n, _DDL) for n in ast.walk()):
            return "OTHER", ["a query that also writes (data-modifying CTE or SELECT INTO)"]
        return "SELECT", []
    if isinstance(ast, (exp.Insert, exp.Update, exp.Delete)):
        if len(dml_nodes) > 1:
            return "OTHER", ["more than one data-modifying statement in a single command"]
        kind: StatementType = ("INSERT" if isinstance(ast, exp.Insert)
                               else "UPDATE" if isinstance(ast, exp.Update) else "DELETE")
        return kind, []
    if isinstance(ast, _DDL):
        return "DDL", []
    return "OTHER", []


def analyse(sql: str) -> Analysis:
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except SqlglotError as e:
        return Analysis(statement_count=0, parse_error=str(e).splitlines()[0][:200])
    if len(statements) != 1:
        return Analysis(statement_count=len(statements))

    ast = statements[0]
    kind, notes = _classify(ast)
    copy_program = False
    if isinstance(ast, (exp.Copy, exp.Command)):
        tokens = [t.text.upper() for t in sqlglot.tokenize(sql, read="postgres")]
        copy_program = bool(tokens) and tokens[0] == "COPY" and "PROGRAM" in tokens

    if kind in ("INSERT", "UPDATE", "DELETE"):
        target = _table_name(ast.this)
        if target is None:
            kind, notes = "OTHER", [*notes, "the target is not a plain table"]
    else:
        # For a query that writes, the table that matters is the one being written.
        writer = next((n for n in ast.walk() if isinstance(n, _DML)), None) if kind == "OTHER" else None
        target = _table_name(writer.this) if writer is not None else None
        if target is None and kind in ("DDL", "OTHER"):
            table = ast.find(exp.Table)
            target = table.name if table is not None and table.name else None

    where = ast.args.get("where") if kind in ("UPDATE", "DELETE") else None
    tautology = where is not None and always_true(where)
    no_where = kind in ("UPDATE", "DELETE") and (where is None or tautology)

    return Analysis(statement_count=1, statement_type=kind, ast=ast, target_table=target,
                    normalised_sql=normalise_sql(ast), no_where=no_where,
                    where_always_true=tautology, copy_program=copy_program, notes=notes)


def with_returning(ast: exp.Expression, columns: list[str] | None) -> str:
    """The statement with RETURNING <columns> (or RETURNING * when columns is None), replacing
    any RETURNING it already had."""
    out = ast.copy()
    exprs: list[exp.Expression] = [exp.Star()] if columns is None else [exp.column(c) for c in columns]
    out.set("returning", exp.Returning(expressions=exprs))
    return out.sql(dialect="postgres", comments=False)
