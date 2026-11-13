"""Eye of Helios: reviews every proposal before anything can reach the database (spec 5.4).

Public API:
    review(conn, action)            -> {proposal_id, decision, report, pending, columns, rows, proposal}
    preview(conn, proposal_id)      -> {proposal, report, pending} with a fresh hash and expiry
    get_bundle(conn, proposal_id)   -> {proposal, report, pending}
    kill(conn, proposal_id)         -> {"status": "killed"}
    alternative(conn, proposal_id)  -> safer rule-based proposal, reviewed like any other

The Eye never writes to the target database. Only app/executor commits.
"""

from app.eye.gate import get_bundle, kill, preview, review

__all__ = ["get_bundle", "kill", "preview", "review"]
