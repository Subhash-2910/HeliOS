"""What a Sun Chariot workflow template reads and writes (spec 5.7).

A compiled workflow records this as its envelope: {tables_read, tables_written, max_rows_written,
allow_delete}. The envelope is stored and displayed with the workflow; it is not enforced. Every
replay still goes through the Eye, which decides on the real dry run. SQL is understood with
sqlglot only (CLAUDE.md).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

_PLACEHOLDER = re.compile(r"%\((\w+)\)s")
_WRITES = (exp.Insert, exp.Update, exp.Delete, exp.Merge)


@dataclass(frozen=True)
class Profile:
    statements: int
    kind: str                      # SELECT | INSERT | UPDATE | DELETE | MERGE | DDL | OTHER
    tables_read: frozenset[str]
    tables_written: frozenset[str]
    deletes: bool = False          # a DELETE anywhere, including inside a CTE


def _kind(stmt: exp.Expression) -> str:
    if isinstance(stmt, exp.Select | exp.Union):
        return "SELECT"
    for cls, name in ((exp.Insert, "INSERT"), (exp.Update, "UPDATE"), (exp.Delete, "DELETE"),
                      (exp.Merge, "MERGE")):
        if isinstance(stmt, cls):
            return name
    if isinstance(stmt, exp.Create | exp.Drop | exp.Alter | exp.TruncateTable):
        return "DDL"
    return "OTHER"


def _target(stmt: exp.Expression) -> str | None:
    node = stmt.this
    if isinstance(node, exp.Schema):  # INSERT INTO t (a, b) ...
        node = node.this
    return node.name if isinstance(node, exp.Table) else None


def profile(sql: str) -> Profile:
    """What a (possibly parameterised) statement reads and writes. Unparseable SQL profiles as
    OTHER with zero statements, which no envelope allows."""
    try:
        stmts = [s for s in sqlglot.parse(_PLACEHOLDER.sub("NULL", sql), read="postgres") if s is not None]
    except sqlglot.errors.ParseError:
        return Profile(0, "OTHER", frozenset(), frozenset())
    if not stmts:
        return Profile(0, "OTHER", frozenset(), frozenset())
    written: set[str] = set()
    tables: set[str] = set()
    for s in stmts:
        ctes = {c.alias for c in s.find_all(exp.CTE)}  # WITH d AS (...): d is not a table
        tables |= {t.name for t in s.find_all(exp.Table)} - ctes
        for w in ([s] if isinstance(s, _WRITES) else []) + [n for n in s.find_all(*_WRITES) if n is not s]:
            if (t := _target(w)) is not None:
                written.add(t)
    kinds = {_kind(s) for s in stmts}
    kind = kinds.pop() if len(kinds) == 1 else "OTHER"
    deletes = any(s.find(exp.Delete) is not None for s in stmts)
    return Profile(len(stmts), kind, frozenset(tables - written), frozenset(written), deletes)
