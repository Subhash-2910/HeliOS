"""Blast-radius envelope for Sun Chariot replays (spec 5.7).

An approved workflow carries the impact it was approved with:
    {tables_read, tables_written, max_rows_written, allow_delete}
A replay may never exceed it, even if the stored template is edited, the data grows or the
schema of the source changes in a way the hash does not see. Two checks:

  check_static(wf)          before any database work: what the SQL itself reads and writes
  check_impact(wf, report)  after the Eye's dry run: how many rows it would really touch

Either one returns a list of violations; the router answers 409 ENVELOPE_EXCEEDED and nothing
is executed. SQL is understood with sqlglot only (CLAUDE.md).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import sqlglot
from sqlglot import exp

from app.schemas import WorkflowDefinition

_PLACEHOLDER = re.compile(r"%\((\w+)\)s")
_WRITES = (exp.Insert, exp.Update, exp.Delete, exp.Merge)


class EnvelopeExceeded(RuntimeError):
    def __init__(self, violations: list[str]) -> None:
        super().__init__("; ".join(violations))
        self.violations = violations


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


def check_static(wf: WorkflowDefinition) -> list[str]:
    env, p = wf.envelope, profile(wf.template_sql)
    out: list[str] = []
    if p.statements != 1:
        out.append("template is not exactly one SQL statement")
    if p.kind in ("DDL", "OTHER", "MERGE"):
        out.append(f"{p.kind} is never allowed in a workflow")
    if p.deletes and not env.allow_delete:
        out.append("template deletes rows but the envelope does not allow DELETE")
    if extra := sorted(p.tables_written - set(env.tables_written)):
        out.append(f"writes {extra}, outside approved {sorted(env.tables_written)}")
    if extra := sorted(p.tables_read - set(env.tables_read) - set(env.tables_written)):
        out.append(f"reads {extra}, outside approved {sorted(env.tables_read)}")
    return out


def check_impact(wf: WorkflowDefinition, report: dict[str, Any] | None) -> list[str]:
    """Compare the Eye's BlastRadiusReport (dict) with the envelope. No report, nothing to check
    (the interim reviewer has none); a report-only workflow must write zero rows."""
    if not report:
        return []
    env, out = wf.envelope, []
    direct = int(report.get("direct_rows") or 0)
    linked = int(report.get("linked_rows_total") or 0)
    if report.get("statement_type") not in (None, "SELECT") and direct > env.max_rows_written:
        out.append(f"would write {direct} rows, envelope allows {env.max_rows_written}")
    if linked > 0:
        out.append(f"would change {linked} linked rows; workflows may not cascade")
    return out
