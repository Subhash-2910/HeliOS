"""Audit hash chain (spec 5.8): appends link, verify passes, tampering is located."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from app import audit
from app.db_app import init_db
from app.schemas import AuditEntry


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return init_db(tmp_path / "app.sqlite")


def test_empty_log_verifies(conn: sqlite3.Connection) -> None:
    assert audit.verify(conn) == {"ok": True, "entries": 0, "first_bad_seq": None}


def test_genesis_is_written_once(conn: sqlite3.Connection) -> None:
    audit.ensure_genesis(conn)
    audit.ensure_genesis(conn)
    (entry,) = audit.list_entries(conn)
    assert entry["event"] == "audit.genesis" and entry["prev_hash"] == audit.GENESIS_HASH == "0" * 64


def test_append_links_to_the_previous_entry_and_matches_the_spec_formula(conn: sqlite3.Connection) -> None:
    first = audit.append(conn, "agent", "proposal.created", "prop_1", {"sql": "SELECT 1", "naïve": "ü"})
    second = audit.append(conn, "user", "approval.accepted", "prop_1", {"key_id": "key_1"})
    AuditEntry.model_validate(first)
    assert second["prev_hash"] == first["entry_hash"] and second["seq"] == first["seq"] + 1
    body = audit.canonical_json({k: second[k] for k in ("seq", "ts", "actor", "event", "ref_id", "payload")})
    assert second["entry_hash"] == hashlib.sha256((second["prev_hash"] + "\n" + body).encode()).hexdigest()
    assert audit.verify(conn) == {"ok": True, "entries": 3, "first_bad_seq": None}   # genesis + 2


def test_list_is_newest_first_with_a_seq_cursor(conn: sqlite3.Connection) -> None:
    for i in range(5):
        audit.append(conn, "system", "suite.run", None, {"i": i})
    seqs = [e["seq"] for e in audit.list_entries(conn, limit=3)]
    assert seqs == [6, 5, 4]
    assert [e["seq"] for e in audit.list_entries(conn, limit=10, before=4)] == [3, 2, 1]


def test_the_table_is_append_only(conn: sqlite3.Connection) -> None:
    audit.append(conn, "system", "suite.run", None, {})
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        conn.execute("UPDATE audit_log SET payload = '{}' WHERE seq = 1")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        conn.execute("DELETE FROM audit_log")


@pytest.mark.parametrize("column,value", [
    ("payload", '{"rows":1}'), ("actor", "mallory"), ("event", "undo.committed"), ("ts", "2020-01-01T00:00:00Z")])
def test_tampering_fails_verify_at_that_seq(conn: sqlite3.Connection, column: str, value: str) -> None:
    for rows in (37, 38, 39, 40):
        audit.append(conn, "executor", "execution.committed", "exec_1", {"rows": rows})
    conn.execute("DROP TRIGGER audit_no_update")   # what an attacker with file access would do
    conn.execute(f"UPDATE audit_log SET {column} = ? WHERE seq = 3", (value,))
    conn.commit()
    assert audit.verify(conn) == {"ok": False, "entries": 5, "first_bad_seq": 3}


def test_a_removed_entry_breaks_the_chain(conn: sqlite3.Connection) -> None:
    for i in range(4):
        audit.append(conn, "system", "suite.run", None, {"i": i})
    conn.execute("DROP TRIGGER audit_no_delete")
    conn.execute("DELETE FROM audit_log WHERE seq = 2")
    conn.commit()
    assert audit.verify(conn)["first_bad_seq"] == 3


def test_rehashing_one_entry_is_still_caught_by_the_next_link(conn: sqlite3.Connection) -> None:
    for i in range(3):
        audit.append(conn, "system", "suite.run", None, {"i": i})
    conn.execute("DROP TRIGGER audit_no_update")
    row = conn.execute("SELECT * FROM audit_log WHERE seq = 2").fetchone()
    body = audit.canonical_json({"seq": 2, "ts": row["ts"], "actor": row["actor"], "event": row["event"],
                                 "ref_id": row["ref_id"], "payload": {"i": 99}})
    forged = hashlib.sha256((row["prev_hash"] + "\n" + body).encode()).hexdigest()
    conn.execute("UPDATE audit_log SET payload = ?, entry_hash = ? WHERE seq = 2", ('{"i":99}', forged))
    conn.commit()
    assert audit.verify(conn) == {"ok": False, "entries": 4, "first_bad_seq": 3}
