"""Hash-chained, append-only audit log (spec 5.8, P0-11).

Public API:
    append(conn, actor, event, ref_id, payload) -> AuditEntry dict
    verify(conn)                                -> {ok, entries, first_bad_seq}
    list_entries(conn, limit, before)           -> newest first
    ensure_genesis(conn)
"""

from app.audit.log import GENESIS_HASH, append, canonical_json, ensure_genesis, list_entries, verify

__all__ = ["GENESIS_HASH", "append", "canonical_json", "ensure_genesis", "list_entries", "verify"]
