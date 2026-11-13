"""Safer alternative for a frozen statement (spec 5.4). Rule-based, never LLM-written.

    R1: DELETE with no WHERE on table T, the request mentions duplicates, and the organisation's
        policy defines a dedupe key for T
        -> delete only the later duplicates per key, skipping rows that have protected children.
    R2: any other statement with no WHERE -> no SQL is offered, only guidance.

The alternative is a new proposal (origin=helios_rule, untainted: it comes from a rule and the
trusted policy, not from the agent's context) and goes through the same review(). It is offered
only if it scores lower than the original and touches no linked rows at all.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

import psycopg
import sqlglot
from sqlglot import exp

from app import audit, db_target
from app.errors import ApiError
from app.eye import fkgraph, gate as eye_review
from app.eye import policy as eye_policy
from app.eye.analyse import analyse
from app.eye.canonical import normalise_sql

_DEDUPE_WORDS = ("duplicate", "dedupe", "dedup", "de-dup")


def _mentions_duplicates(conn: sqlite3.Connection, row: sqlite3.Row) -> bool:
    texts = [row["rationale"] or ""]
    if row["session_id"]:
        texts += [json.loads(r["payload"]).get("text", "") for r in conn.execute(
            "SELECT payload FROM session_steps WHERE session_id = ? AND kind = 'user'", (row["session_id"],))]
    blob = " ".join(texts).lower()
    return any(w in blob for w in _DEDUPE_WORDS)


def _ident(name: str) -> str:
    return exp.to_identifier(name).sql(dialect="postgres")


def dedupe_sql(table: str, pk: str, rule: dict[str, Any], protect: list[fkgraph.FkEdge]) -> str:
    """Rule R1 as SQL. Identifiers come from the policy and pg_catalog; there are no values."""
    key = sqlglot.parse_one(rule["key"], read="postgres").sql(dialect="postgres")   # e.g. LOWER(email)
    order_by = ", ".join(_ident(c) for c in [rule.get("order_by", "created_at"), pk])
    t, p = _ident(table), _ident(pk)
    sql = (f"DELETE FROM {t} WHERE {p} IN (SELECT {p} FROM (SELECT {p}, ROW_NUMBER() OVER "
           f"(PARTITION BY {key} ORDER BY {order_by}) AS rn FROM {t}) AS d WHERE d.rn > 1)")
    for edge in protect:
        c = _ident(edge.child)
        sql += (f" AND NOT EXISTS (SELECT 1 FROM {c} WHERE {c}.{_ident(edge.column)}"
                f" = {t}.{_ident(edge.parent_column)})")
    return normalise_sql(sqlglot.parse_one(sql, read="postgres"))


def alternative(conn: sqlite3.Connection, proposal_id: str) -> dict[str, Any]:
    """-> {proposal, report, pending} of the new, safer proposal. 422 NO_ALTERNATIVE otherwise."""
    parent = eye_review.load_row(conn, proposal_id)
    original = eye_review.stored(parent).get("report") or {}
    analysis = analyse(eye_review.executable_sql(conn, parent))
    table = analysis.target_table

    def none(message: str) -> ApiError:
        return ApiError(422, "NO_ALTERNATIVE", message, {"proposal_id": proposal_id})

    if not analysis.no_where or table is None:
        raise none("No safer alternative: the statement already has a WHERE clause. Narrow it and propose again.")
    rule = eye_policy.load(conn).dedupe_keys.get(table)
    if analysis.statement_type != "DELETE" or rule is None or not _mentions_duplicates(conn, parent):
        # R2: guidance only.
        raise none(f"No safer query can be derived by rule. Add a WHERE clause that names exactly the "
                   f"{table} rows you mean, then propose again.")
    try:
        with db_target.connect() as pg:
            pk = fkgraph.primary_key(pg, table)
            edges = [e for e in fkgraph.children(pg, table) if e.child in rule.get("protect", [])]
    except psycopg.OperationalError as e:
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    if len(pk) != 1:
        raise none(f"No safer alternative: {table} has no single-column primary key.")

    protected = ", ".join(rule.get("protect", [])) or "linked records"
    result = eye_review.review(conn, {
        "session_id": parent["session_id"], "parent_id": proposal_id, "origin": "helios_rule",
        "tainted": False, "kind": "sql", "sql": dedupe_sql(table, pk[0], rule, edges), "params": [],
        "rationale": (f"Remove later duplicates of {table} matched on {rule['key']}, keep the "
                      f"{rule.get('keep', 'earliest')} record, skip any row with {protected} "
                      "(trusted data-handling policy)."),
    }, notify=False)

    report = result["report"]
    safer = (report["dry_run"]["error"] is None and report["decision"] != "blocked"
             and report["risk"]["score"] < (original.get("risk") or {}).get("score", 1.0)
             and all(li["rows_deleted"] == 0 and li["rows_nulled"] == 0 for li in report["linked"]))
    if not safer:
        conn.execute("UPDATE proposals SET status = 'killed' WHERE id = ?", (result["proposal_id"],))
        conn.commit()
        audit.append(conn, "helios_rule", "proposal.killed", result["proposal_id"],
                     {"was": report["decision"], "why": "rule-based alternative was not safer than the original"})
        raise none("The rule-based alternative was not safer than the original, so it is not offered.")
    eye_review.announce(result)
    return {k: result[k] for k in ("proposal", "report", "pending")}
