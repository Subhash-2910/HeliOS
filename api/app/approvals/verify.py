"""Server side of a signed approval (spec 5.5, contracts/canonical.md steps 5 to 8).

    approve(proposal_id, signed):
      1. proposal exists and is waiting for approval      else 404 / 409 NOT_PENDING
      2. it was not blocked by hard policy                else 403 HARD_POLICY
      3. signed.action_hash == proposal.action_hash       else 401 BAD_SIGNATURE
      4. now < proposal.expires_at (server time only)     else 410 EXPIRED
      5. Ed25519 signature verifies under the stored key  else 401 BAD_SIGNATURE
      6. executor.execute -> commit-time recheck          409 STALE_STATE on mismatch
    every outcome is written to `approvals` and the audit log

The server holds public keys only, so neither the agent nor this backend can forge an approval.
"""

from __future__ import annotations

import base64
import binascii
import sqlite3
from datetime import UTC, datetime
from typing import Any

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey
from ulid import ULID

from app import audit, executor
from app.errors import ApiError
from app.eye import canonical
from app.eye import gate as eye_review
from app.ws import hub


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def register_key(conn: sqlite3.Connection, label: str, public_key: str) -> str:
    """Store an Ed25519 public key (base64url, 32 bytes). 409 KEY_EXISTS carries the existing id."""
    try:
        raw = _b64url_decode(public_key)
    except (binascii.Error, ValueError):
        raw = b""
    if len(raw) != 32:
        raise ApiError(422, "VALIDATION", "public_key must be 32 bytes, base64url without padding")
    existing = conn.execute("SELECT id FROM user_keys WHERE public_key = ?", (public_key,)).fetchone()
    if existing is not None:
        raise ApiError(409, "KEY_EXISTS", "this public key is already registered", {"key_id": existing["id"]})
    key_id = f"key_{ULID()}"
    conn.execute("INSERT INTO user_keys (id, label, public_key, created_at) VALUES (?, ?, ?, ?)",
                 (key_id, label, public_key, _now()))
    conn.commit()
    audit.append(conn, "user", "key.registered", key_id, {"label": label})
    return key_id


def _record(conn: sqlite3.Connection, proposal_id: str, signed: dict[str, Any], key_known: bool,
            outcome: str, detail: str | None) -> str:
    approval_id = f"appr_{ULID()}"
    conn.execute(
        "INSERT INTO approvals (id, proposal_id, action_hash, key_id, signature, outcome, detail, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (approval_id, proposal_id, signed["action_hash"], signed["key_id"] if key_known else None,
         signed["signature"], outcome, detail, _now()))
    conn.commit()
    return approval_id


def approve(conn: sqlite3.Connection, proposal_id: str, signed: dict[str, Any]) -> dict[str, Any]:
    """`signed` is a SignedApproval dict. Returns the Execution; raises ApiError otherwise."""
    row = eye_review.load_row(conn, proposal_id)
    key = conn.execute("SELECT * FROM user_keys WHERE id = ?", (signed["key_id"],)).fetchone()

    def reject(status: int, code: str, outcome: str, message: str, changed_rows: list[Any] | None = None) -> ApiError:
        approval_id = _record(conn, proposal_id, signed, key is not None, outcome, message)
        audit.append(conn, "user", "approval.rejected", proposal_id, {
            "approval_id": approval_id, "outcome": outcome, "key_id": signed["key_id"],
            "action_hash": signed["action_hash"], "changed_rows": changed_rows or []})
        hub.emit_soon("approval.rejected", {"proposal_id": proposal_id, "outcome": outcome,
                                            "changed_rows": changed_rows or []}, row["session_id"])
        details: dict[str, Any] = {"proposal_id": proposal_id}
        if changed_rows is not None:
            details["changed_rows"] = changed_rows
        return ApiError(status, code, message, details)

    if row["status"] == "blocked":
        raise reject(403, "HARD_POLICY", "hard_policy", "Blocked by hard policy: no approval can override it.")
    if row["status"] not in eye_review.PENDING_STATUSES or not row["action_hash"]:
        raise ApiError(409, "NOT_PENDING", f"proposal is {row['status']}, not waiting for approval",
                       {"status": row["status"]})
    if signed.get("proposal_id") != proposal_id or signed["action_hash"] != row["action_hash"]:
        raise reject(401, "BAD_SIGNATURE", "bad_signature",
                     "The signed hash is not this proposal's current action hash. Re-run the preview and sign again.")
    if canonical.is_expired(row["expires_at"]):
        raise reject(410, "EXPIRED", "expired", "The approval window has passed. Re-run the preview and sign again.")
    try:
        if key is None:
            raise BadSignatureError("unknown key")
        VerifyKey(_b64url_decode(key["public_key"])).verify(
            canonical.signed_message(row["action_hash"]), _b64url_decode(signed["signature"]))
    except (BadSignatureError, binascii.Error, ValueError):
        raise reject(401, "BAD_SIGNATURE", "bad_signature",
                     "The signature does not verify for this action under a registered key.") from None

    approval_id = _record(conn, proposal_id, signed, True, "accepted", None)
    try:
        execution = executor.execute(conn, proposal_id, approval_id)
    except executor.StaleState as e:
        conn.execute("UPDATE approvals SET outcome = 'stale_state', detail = ? WHERE id = ?", (e.detail, approval_id))
        conn.commit()
        audit.append(conn, "user", "approval.rejected", proposal_id, {
            "approval_id": approval_id, "outcome": "stale_state", "key_id": signed["key_id"],
            "action_hash": signed["action_hash"], "changed_rows": e.changed_rows})
        hub.emit_soon("approval.rejected", {"proposal_id": proposal_id, "outcome": "stale_state",
                                            "changed_rows": e.changed_rows}, row["session_id"])
        raise ApiError(409, "STALE_STATE", e.detail,
                       {"proposal_id": proposal_id, "changed_rows": e.changed_rows}) from None
    audit.append(conn, "user", "approval.accepted", proposal_id, {
        "approval_id": approval_id, "key_id": signed["key_id"], "action_hash": signed["action_hash"],
        "execution_id": execution["id"]})
    return execution
