"""Signed approvals, server side (spec 5.5): the six checks, in order, and their audit trail.

The rejection paths need no target database: the proposal row is written directly. The accepted
path runs the executor and needs the seeded target (skips otherwise).
"""

from __future__ import annotations

import base64
import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from nacl.signing import SigningKey

from app import approvals, audit, eye
from app.db_app import init_db
from app.errors import ApiError
from app.eye import canonical
from tests.conftest import make_action, table_digest, target_scalar


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


@pytest.fixture
def conn(tmp_path: Path) -> sqlite3.Connection:
    return init_db(tmp_path / "app.sqlite")


@pytest.fixture
def signer(conn: sqlite3.Connection) -> dict[str, Any]:
    sk = SigningKey.generate()
    return {"sk": sk, "key_id": approvals.register_key(conn, "test", b64url(bytes(sk.verify_key)))}


def pending_proposal(conn: sqlite3.Connection, *, status: str = "review", ttl: int = 300) -> dict[str, Any]:
    """A proposal waiting for approval, as the Eye stores it (no dry run needed for these tests)."""
    proposal_id = f"prop_{len(conn.execute('SELECT id FROM proposals').fetchall()):026d}"
    expires_at = canonical.expiry(ttl)
    text = canonical.canonical_action(db="helios_demo", table="customers", proposal_id=proposal_id,
                                      sql="DELETE FROM customers WHERE id = 1", params=[], row_ids=[1],
                                      digest=canonical.rows_digest([{"id": 1}]), linked={}, expires_at=expires_at)
    action_hash = canonical.action_hash(text)
    conn.execute(
        "INSERT INTO proposals (id, session_id, origin, tainted, kind, sql, params, status, report, action_hash,"
        " expires_at, created_at) VALUES (?, NULL, 'agent', 0, 'sql', 'DELETE FROM customers WHERE id = 1', '[]',"
        " ?, ?, ?, ?, '2026-11-10T00:00:00Z')",
        (proposal_id, status, json.dumps({"canonical": text, "row_ids": [1], "row_hashes": {}}), action_hash, expires_at))
    conn.commit()
    return {"proposal_id": proposal_id, "action_hash": action_hash}


def sign(signer: dict[str, Any], p: dict[str, Any], *, action_hash: str | None = None) -> dict[str, str]:
    signature = signer["sk"].sign(canonical.signed_message(action_hash or p["action_hash"])).signature
    return {"proposal_id": p["proposal_id"], "action_hash": p["action_hash"], "key_id": signer["key_id"],
            "signature": b64url(signature)}


def outcomes(conn: sqlite3.Connection) -> list[str]:
    return [r["outcome"] for r in conn.execute("SELECT outcome FROM approvals ORDER BY rowid")]


def rejection(conn: sqlite3.Connection, proposal_id: str, signed: dict[str, str]) -> ApiError:
    with pytest.raises(ApiError) as e:
        approvals.approve(conn, proposal_id, signed)
    return e.value


# ---------------------------------------------------------------- keys

def test_register_key_and_duplicate_returns_the_existing_id(conn: sqlite3.Connection) -> None:
    public = b64url(bytes(SigningKey.generate().verify_key))
    key_id = approvals.register_key(conn, "demo browser", public)
    assert key_id.startswith("key_") and len(key_id) == 30
    with pytest.raises(ApiError) as e:
        approvals.register_key(conn, "again", public)
    assert (e.value.status, e.value.code, e.value.details) == (409, "KEY_EXISTS", {"key_id": key_id})


@pytest.mark.parametrize("bad", ["", "AAAA", "not base64 !!", "A" * 44])
def test_register_key_rejects_anything_but_32_bytes(conn: sqlite3.Connection, bad: str) -> None:
    with pytest.raises(ApiError) as e:
        approvals.register_key(conn, "x", bad)
    assert e.value.status == 422


# ---------------------------------------------------------------- rejections (no target database)

def test_one_flipped_bit_is_rejected(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    p = pending_proposal(conn)
    signed = sign(signer, p)
    raw = bytearray(base64.urlsafe_b64decode(signed["signature"] + "=="))
    raw[10] ^= 0x01
    err = rejection(conn, p["proposal_id"], {**signed, "signature": b64url(bytes(raw))})
    assert (err.status, err.code) == (401, "BAD_SIGNATURE")
    assert outcomes(conn) == ["bad_signature"]


def test_signature_over_a_different_hash_is_rejected(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    p = pending_proposal(conn)
    err = rejection(conn, p["proposal_id"], sign(signer, p, action_hash="f" * 64))
    assert (err.status, err.code) == (401, "BAD_SIGNATURE")


def test_claiming_a_different_action_hash_is_rejected_before_the_signature_is_looked_at(
        conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    p = pending_proposal(conn)
    stale = {**p, "action_hash": "0" * 64}
    err = rejection(conn, p["proposal_id"], sign(signer, stale))     # a valid signature, over an old hash
    assert (err.status, err.code) == (401, "BAD_SIGNATURE")


def test_approval_for_another_proposal_cannot_be_replayed(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    a, b = pending_proposal(conn), pending_proposal(conn)
    err = rejection(conn, b["proposal_id"], sign(signer, a))
    assert (err.status, err.code) == (401, "BAD_SIGNATURE")


def test_unknown_or_foreign_key_is_rejected(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    p = pending_proposal(conn)
    err = rejection(conn, p["proposal_id"], {**sign(signer, p), "key_id": "key_unknown"})
    assert (err.status, err.code) == (401, "BAD_SIGNATURE")
    other = {"sk": SigningKey.generate(), "key_id": signer["key_id"]}   # right key id, wrong private key
    assert rejection(conn, p["proposal_id"], sign(other, p)).code == "BAD_SIGNATURE"
    assert outcomes(conn) == ["bad_signature", "bad_signature"]


def test_expired_approval_is_rejected_by_server_time(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    p = pending_proposal(conn, ttl=-1)                                # expired one second ago
    err = rejection(conn, p["proposal_id"], sign(signer, p))
    assert (err.status, err.code) == (410, "EXPIRED")
    assert outcomes(conn) == ["expired"]
    assert canonical.is_expired(canonical.expiry(0, datetime.now(UTC) - timedelta(seconds=1)))


def test_blocked_proposal_can_never_be_approved(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    out = eye.review(conn, make_action("DELETE FROM customers WHERE id = 1; DROP TABLE orders"))
    assert out["decision"] == "blocked"
    forged = {"proposal_id": out["proposal_id"], "action_hash": "0" * 64}
    err = rejection(conn, out["proposal_id"], sign(signer, forged))
    assert (err.status, err.code) == (403, "HARD_POLICY")
    assert outcomes(conn) == ["hard_policy"]


@pytest.mark.parametrize("status", ["executed", "killed", "auto_approved", "failed"])
def test_proposals_that_are_not_waiting_return_not_pending(conn: sqlite3.Connection, signer: dict[str, Any],
                                                          status: str) -> None:
    p = pending_proposal(conn, status=status)
    err = rejection(conn, p["proposal_id"], sign(signer, p))
    assert (err.status, err.code) == (409, "NOT_PENDING")


def test_unknown_proposal_is_404(conn: sqlite3.Connection, signer: dict[str, Any]) -> None:
    err = rejection(conn, "prop_missing", sign(signer, {"proposal_id": "prop_missing", "action_hash": "0" * 64}))
    assert err.status == 404


def test_every_rejection_is_in_the_approvals_table_and_the_audit_log(conn: sqlite3.Connection,
                                                                    signer: dict[str, Any]) -> None:
    p = pending_proposal(conn)
    rejection(conn, p["proposal_id"], sign(signer, p, action_hash="f" * 64))
    expired = pending_proposal(conn, ttl=-1)
    rejection(conn, expired["proposal_id"], sign(signer, expired))
    assert outcomes(conn) == ["bad_signature", "expired"]
    rejected = [e for e in audit.list_entries(conn) if e["event"] == "approval.rejected"]
    assert sorted(e["payload"]["outcome"] for e in rejected) == ["bad_signature", "expired"]
    assert {e["ref_id"] for e in rejected} == {p["proposal_id"], expired["proposal_id"]}
    assert audit.verify(conn)["ok"]


# ---------------------------------------------------------------- accepted (needs the target)

def test_valid_signature_is_accepted_and_executes(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    sk = SigningKey.generate()
    signer = {"sk": sk, "key_id": approvals.register_key(seeded_app, "test", b64url(bytes(sk.verify_key)))}
    out = eye.review(seeded_app, make_action("DELETE FROM tickets WHERE id = 4002", session="sess_tainted"))
    p = {"proposal_id": out["proposal_id"], "action_hash": out["pending"]["action_hash"]}

    execution = approvals.approve(seeded_app, p["proposal_id"], sign(signer, p))
    assert execution["status"] == "committed" and execution["rows_affected"] == {"tickets": 1}
    assert target_scalar("SELECT count(*) FROM tickets WHERE id = 4002") == 0
    approval = seeded_app.execute("SELECT * FROM approvals").fetchone()
    assert approval["outcome"] == "accepted" and approval["id"] == execution["approval_id"]
    assert approval["key_id"] == signer["key_id"]
    events = [e["event"] for e in audit.list_entries(seeded_app)]
    assert "approval.accepted" in events and "execution.committed" in events

    # Double click: the second approval finds nothing waiting.
    err = rejection(seeded_app, p["proposal_id"], sign(signer, p))
    assert (err.status, err.code) == (409, "NOT_PENDING")


def test_stale_state_is_reported_with_the_changed_rows_and_recorded(fresh_target: None,
                                                                    seeded_app: sqlite3.Connection) -> None:
    import psycopg

    from tests.conftest import ADMIN_DSN

    sk = SigningKey.generate()
    signer = {"sk": sk, "key_id": approvals.register_key(seeded_app, "test", b64url(bytes(sk.verify_key)))}
    out = eye.review(seeded_app, make_action("DELETE FROM tickets WHERE id IN (4002, 4003)", session="sess_tainted"))
    p = {"proposal_id": out["proposal_id"], "action_hash": out["pending"]["action_hash"]}
    with psycopg.connect(psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname="helios_demo")) as pg:
        pg.execute("UPDATE tickets SET status = 'escalated' WHERE id = 4003")
    state = table_digest("tickets")

    err = rejection(seeded_app, p["proposal_id"], sign(signer, p))
    assert (err.status, err.code) == (409, "STALE_STATE")
    assert err.details["changed_rows"] == [4003]
    assert table_digest("tickets") == state
    assert outcomes(seeded_app) == ["stale_state"]
    rejected = next(e for e in audit.list_entries(seeded_app) if e["event"] == "approval.rejected")
    assert rejected["payload"]["outcome"] == "stale_state" and rejected["payload"]["changed_rows"] == [4003]
