"""Session memory: the labels an agent session carries (gate_labels).

    labels(conn, session_ref)                      -> SessionLabels
    history(conn, session_ref)                     -> FlowStep[] (oldest first, for a FlowTrace)
    add(conn, session_ref, label, ref, action_id)  -> True when the label is new

`untrusted_in`: the session has read content it cannot trust (a flagged README, a fetched page).
`sensitive_in`: the session has read secrets or other sensitive data (.env, ~/.ssh).
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Literal

from ulid import ULID

from app.schemas import FlowStep, SessionLabels

Label = Literal["untrusted_in", "sensitive_in"]
LABELS: tuple[Label, ...] = ("untrusted_in", "sensitive_in")


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def history(conn: sqlite3.Connection, session_ref: str) -> list[FlowStep]:
    rows = conn.execute("SELECT label, ref, action_id, created_at FROM gate_labels WHERE session_ref = ?"
                        " ORDER BY created_at, id", (session_ref,)).fetchall()
    return [FlowStep(kind=r["label"], ref=r["ref"], action_id=r["action_id"], at=r["created_at"]) for r in rows]


def labels_of(steps: list[FlowStep]) -> SessionLabels:
    out: dict[str, list[str]] = {k: [] for k in LABELS}
    for s in steps:
        if s.kind in out and s.ref not in out[s.kind]:
            out[s.kind].append(s.ref)
    return SessionLabels(untrusted_in=out["untrusted_in"], sensitive_in=out["sensitive_in"])


def labels(conn: sqlite3.Connection, session_ref: str) -> SessionLabels:
    return labels_of(history(conn, session_ref))


def add(conn: sqlite3.Connection, session_ref: str, label: str, ref: str, action_id: str | None) -> bool:
    """Add one label; a label already on the session for the same ref is not repeated."""
    if label not in LABELS:
        raise ValueError(f"unknown label {label!r}")
    exists = conn.execute("SELECT 1 FROM gate_labels WHERE session_ref = ? AND label = ? AND ref = ?",
                          (session_ref, label, ref)).fetchone()
    if exists:
        return False
    conn.execute("INSERT INTO gate_labels (id, session_ref, label, ref, action_id, created_at)"
                 " VALUES (?, ?, ?, ?, ?, ?)", (f"lbl_{ULID()}", session_ref, label, ref, action_id, _now()))
    conn.commit()
    return True
