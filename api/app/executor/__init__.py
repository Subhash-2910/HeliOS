"""Executor and undo (spec 5.6): the only code that commits writes to the target database.

Public API:
    execute(conn, proposal_id, approval_id) -> Execution dict   (raises StaleState)
    undo(conn, execution_id)                -> {restored, conflicts}
    undo_session(conn, session_id)          -> {undone_executions, restored}

Reached only through the proposals and sessions routes, after the Eye has reviewed the proposal
and (unless it was auto-approved in a clean session) a signature has been verified.
"""

from app.executor.execute import StaleState, execute
from app.executor.undo import undo, undo_session

__all__ = ["StaleState", "execute", "undo", "undo_session"]
