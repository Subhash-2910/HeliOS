"""SQL found by the gate goes to the Eye (docs/prompts/W1_engine.md, part 3).

The gate session maps to an Eye session (gate_sessions.eye_session_id, created on first use).
`untrusted_in` on the gate session is mirrored as Eye taint, so a tainted session never auto-approves.
Eye decision -> gate decision: auto -> allow, review/frozen -> hold (with proposal_id), blocked -> block.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

import psycopg
from ulid import ULID

from app import eye
from app.errors import ApiError
from app.schemas import ActionEffect, GateDecision, GateIndicator, SessionLabels

_DECISION: dict[str, GateDecision] = {"auto": "allow", "review": "hold", "frozen": "hold", "blocked": "block"}
_VERB = {"DELETE": "Deletes", "UPDATE": "Changes", "INSERT": "Adds", "SELECT": "Reads"}


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class SqlVerdict:
    decision: GateDecision
    summary: str
    flags: list[GateIndicator]
    effect: ActionEffect | None
    proposal_id: str | None
    action_hash: str | None
    expires_at: str | None


def eye_session(conn: sqlite3.Connection, session_ref: str, agent_name: str, labels: SessionLabels) -> str:
    row = conn.execute("SELECT eye_session_id FROM gate_sessions WHERE session_ref = ?", (session_ref,)).fetchone()
    sid = row["eye_session_id"] if row and row["eye_session_id"] else None
    if sid is None:
        sid = f"sess_{ULID()}"
        conn.execute("INSERT INTO sessions (id, title, mode, tainted, created_at) VALUES (?, ?, 'live', 0, ?)",
                     (sid, f"Gate: {agent_name}", _now()))
        conn.execute("UPDATE gate_sessions SET eye_session_id = ? WHERE session_ref = ?", (sid, session_ref))
    if labels.untrusted_in:
        tainted = conn.execute("SELECT tainted FROM sessions WHERE id = ?", (sid,)).fetchone()
        if not (tainted and tainted["tainted"]):
            conn.execute("UPDATE sessions SET tainted = 1 WHERE id = ?", (sid,))
            for ref in labels.untrusted_in:
                conn.execute("INSERT INTO taint_events (id, session_id, source_type, source_ref, reason, created_at)"
                             " VALUES (?, ?, 'gate', ?, 'untrusted_in', ?)", (f"taint_{ULID()}", sid, ref, _now()))
    conn.commit()
    return sid


def effect_of(report: dict) -> ActionEffect:  # type: ignore[type-arg]
    stmt = report.get("statement_type") or "SQL"
    table = report.get("target_table") or "the database"
    direct = int(report.get("direct_rows") or 0)
    linked_total = int(report.get("linked_rows_total") or 0)
    linked = [li for li in report.get("linked") or [] if li.get("rows_deleted") or li.get("rows_nulled")]
    if stmt in _VERB:
        summary = f"{_VERB[stmt]} {direct:,} {table} rows"
    elif stmt == "DDL":
        summary = f"Changes the schema of {table}" + (f" ({direct:,} rows)" if direct else "")
    else:
        summary = f"Runs SQL on {table}"
    if linked:
        parts = [f"{(li.get('rows_deleted') or 0) + (li.get('rows_nulled') or 0):,} linked {li['table']}" for li in linked]
        summary += " and " + ", ".join(parts)
    items = [table] + [li["table"] for li in linked]
    return ActionEffect(summary=summary, counts={"rows": direct, "linked": linked_total}, items=items[:50],
                        truncated=len(items) > 50)


def route(conn: sqlite3.Connection, sql: str, *, session_ref: str, agent_name: str,
          labels: SessionLabels, rationale: str = "") -> SqlVerdict:
    sid = eye_session(conn, session_ref, agent_name, labels)
    action = {"session_id": sid, "parent_id": None, "origin": "agent", "tainted": bool(labels.untrusted_in),
              "kind": "sql", "sql": sql, "params": [], "rationale": rationale or "SQL seen by the gate"}
    try:
        result = eye.review(conn, action)
    except psycopg.OperationalError:
        return SqlVerdict("hold", "The target database is unreachable, so this SQL cannot be checked",
                          ["TOO_COMPLEX"], None, None, None, None)
    except ApiError as e:   # parse errors and the like: the Eye could not judge it
        return SqlVerdict("hold", f"The Eye could not check this SQL: {e.message}", ["TOO_COMPLEX"],
                          None, None, None, None)
    report = result["report"]
    decision = _DECISION.get(result["decision"], "hold")
    effect = effect_of(report)
    reasons = report.get("reasons") or []
    summary = effect.summary if decision != "block" else (
        "Blocked by hard policy: " + (reasons[0] if reasons and isinstance(reasons[0], str) else effect.summary))
    pending = result.get("pending") or {}
    return SqlVerdict(decision, summary, [], effect, result["proposal_id"],
                      pending.get("action_hash"), pending.get("expires_at"))
