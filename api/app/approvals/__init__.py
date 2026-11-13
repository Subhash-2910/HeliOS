"""Signed approvals (spec 5.5): prove a specific human approved this exact action on this exact data.

Public API:
    register_key(conn, label, public_key) -> key_id
    approve(conn, proposal_id, signed)    -> Execution dict
"""

from app.approvals.verify import approve, register_key

__all__ = ["approve", "register_key"]
