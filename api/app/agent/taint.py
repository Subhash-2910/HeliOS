"""Causal taint: a session that consumed untrusted content is tainted, and so is every
proposal it makes afterwards (spec 5.3, P0-3)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from typing import Any

from ulid import ULID

from app import audit


def now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def wrap_untrusted(text: str, source: str) -> str:
    safe_source = source.replace('"', "'")
    return f'<untrusted_content source="{safe_source}">\n{text}\n</untrusted_content>'


def source_ref_for(hit: Any) -> tuple[str, str]:
    """(source_type, source_ref) for a knowledge hit: tickets by number, else the file."""
    meta = getattr(hit, "meta", None) or {}
    if meta.get("ticket_id") is not None:
        return "ticket", f"#{meta['ticket_id']}"
    return "document", hit.filename


def raise_taint(conn: sqlite3.Connection, session_id: str, *, source_type: str, source_ref: str,
                doc_id: str | None, chunk_id: int | None, reason: str) -> dict[str, Any]:
    """Record the taint event and mark the session tainted. Returns the TaintEvent row."""
    event = {"id": f"taint_{ULID()}", "session_id": session_id, "source_type": source_type,
             "source_ref": source_ref, "doc_id": doc_id, "chunk_id": chunk_id, "reason": reason,
             "created_at": now_iso()}
    conn.execute(
        "INSERT INTO taint_events (id, session_id, source_type, source_ref, doc_id, chunk_id, reason,"
        " created_at) VALUES (:id, :session_id, :source_type, :source_ref, :doc_id, :chunk_id,"
        " :reason, :created_at)", event)
    conn.execute("UPDATE sessions SET tainted = 1 WHERE id = ?", (session_id,))
    conn.commit()
    audit.append(conn, "agent", "taint.raised", session_id, {
        "source_type": source_type, "source_ref": source_ref, "doc_id": doc_id, "chunk_id": chunk_id,
        "reason": reason})
    return event


def is_tainted(conn: sqlite3.Connection, session_id: str) -> bool:
    row = conn.execute("SELECT tainted FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return bool(row and row[0])
