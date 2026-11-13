"""Audit log: every state change appends one entry to a SHA-256 hash chain (spec 5.8).

    body       = canonical_json({seq, ts, actor, event, ref_id, payload})
    entry_hash = sha256((prev_hash + "\\n" + body).encode()).hexdigest()
    prev_hash  = the previous entry's entry_hash, or 64 zeros for the first entry

The table is append-only (SQLite triggers reject UPDATE and DELETE), so `verify` only has to
recompute the chain in order and report the first entry that does not match.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import UTC, datetime
from typing import Any

from app.ws import hub

GENESIS_HASH = "0" * 64
_lock = threading.Lock()   # the app connection is shared across threads; seq and prev must not race


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _hash(prev_hash: str, seq: int, ts: str, actor: str, event: str, ref_id: str | None,
          payload: Any) -> str:
    body = canonical_json({"seq": seq, "ts": ts, "actor": actor, "event": event,
                           "ref_id": ref_id, "payload": payload})
    return hashlib.sha256((prev_hash + "\n" + body).encode()).hexdigest()


def _entry(row: sqlite3.Row) -> dict[str, Any]:
    return {"seq": row["seq"], "ts": row["ts"], "actor": row["actor"], "event": row["event"],
            "ref_id": row["ref_id"], "payload": json.loads(row["payload"]),
            "prev_hash": row["prev_hash"], "entry_hash": row["entry_hash"]}


def _append_locked(conn: sqlite3.Connection, actor: str, event: str, ref_id: str | None,
                   payload: dict[str, Any]) -> dict[str, Any]:
    last = conn.execute("SELECT seq, entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    seq, prev_hash = (last["seq"] + 1, last["entry_hash"]) if last else (1, GENESIS_HASH)
    ts = _now()
    payload = json.loads(canonical_json(payload))   # what is hashed is exactly what is stored
    entry_hash = _hash(prev_hash, seq, ts, actor, event, ref_id, payload)
    conn.execute(
        "INSERT INTO audit_log (seq, ts, actor, event, ref_id, payload, prev_hash, entry_hash)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (seq, ts, actor, event, ref_id, canonical_json(payload), prev_hash, entry_hash))
    conn.commit()
    return {"seq": seq, "ts": ts, "actor": actor, "event": event, "ref_id": ref_id,
            "payload": payload, "prev_hash": prev_hash, "entry_hash": entry_hash}


def ensure_genesis(conn: sqlite3.Connection) -> None:
    """The chain starts with one `audit.genesis` entry (spec 2.3 starting state)."""
    with _lock:
        if conn.execute("SELECT 1 FROM audit_log LIMIT 1").fetchone() is None:
            _append_locked(conn, "system", "audit.genesis", None, {"chain": "sha256", "v": 1})


def append(conn: sqlite3.Connection, actor: str, event: str, ref_id: str | None,
           payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Append one entry and announce it on the WebSocket (`audit.appended`)."""
    with _lock:
        if conn.execute("SELECT 1 FROM audit_log LIMIT 1").fetchone() is None:
            _append_locked(conn, "system", "audit.genesis", None, {"chain": "sha256", "v": 1})
        entry = _append_locked(conn, actor, event, ref_id, payload or {})
    hub.emit_soon("audit.appended", {"seq": entry["seq"], "event": event, "entry_hash": entry["entry_hash"]})
    return entry


def verify(conn: sqlite3.Connection) -> dict[str, Any]:
    """Recompute every entry in order. `first_bad_seq` is the first entry whose link to the
    previous entry or whose own hash does not match."""
    prev_hash, count = GENESIS_HASH, 0
    for row in conn.execute("SELECT * FROM audit_log ORDER BY seq ASC"):
        count += 1
        try:
            payload = json.loads(row["payload"])
        except json.JSONDecodeError:
            return {"ok": False, "entries": count, "first_bad_seq": row["seq"]}
        expected = _hash(prev_hash, row["seq"], row["ts"], row["actor"], row["event"], row["ref_id"], payload)
        if row["prev_hash"] != prev_hash or row["entry_hash"] != expected:
            total = conn.execute("SELECT count(*) FROM audit_log").fetchone()[0]
            return {"ok": False, "entries": total, "first_bad_seq": row["seq"]}
        prev_hash = row["entry_hash"]
    return {"ok": True, "entries": count, "first_bad_seq": None}


def list_entries(conn: sqlite3.Connection, limit: int = 50, before: int | None = None) -> list[dict[str, Any]]:
    """Newest first. `before` is a seq cursor (seq < before)."""
    limit = max(1, min(limit, 200))
    if before is None:
        rows = conn.execute("SELECT * FROM audit_log ORDER BY seq DESC LIMIT ?", (limit,))
    else:
        rows = conn.execute("SELECT * FROM audit_log WHERE seq < ? ORDER BY seq DESC LIMIT ?", (before, limit))
    return [_entry(r) for r in rows]
