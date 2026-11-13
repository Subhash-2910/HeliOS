"""Proposals, approvals, executions.

Every route here goes through the Eye of Helios (app.eye). This router is the only caller of
app.executor, and only after a review and either a verified signature or an auto-approval in a
clean session.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Request

from app import approvals, executor, eye
from app.errors import ApiError
from app.eye.alternatives import alternative as safer_alternative
from app.schemas import (
    ApproveResponse, ExecutionListResponse, InterceptorSubmitRequest, KillResponse, ProposalBundle,
    SessionUndoResponse, SignedApproval, UndoResponse,
)

router = APIRouter(prefix="/api", tags=["proposals"])
_WRITES = ("INSERT", "UPDATE", "DELETE")


def submit_action(conn: sqlite3.Connection, action: dict[str, Any]) -> dict[str, Any]:
    """What the agent's propose_* tools call: review, and run the statement only when the Eye
    auto-approved it (low risk, clean session). Anything else waits for a signature."""
    result = eye.review(conn, action)
    if (result["decision"] == "auto" and action.get("origin") == "agent"
            and result["report"]["statement_type"] in _WRITES):
        try:
            result["execution"] = executor.execute(conn, result["proposal_id"], None)
        except ApiError as e:
            result["execution_error"] = e.message
    return result


@router.get("/proposals/{proposal_id}")
async def get_proposal(request: Request, proposal_id: str) -> ProposalBundle:
    return ProposalBundle.model_validate(eye.get_bundle(request.app.state.db, proposal_id))


@router.post("/proposals/{proposal_id}/alternative", status_code=201)
async def alternative(request: Request, proposal_id: str) -> ProposalBundle:
    return ProposalBundle.model_validate(safer_alternative(request.app.state.db, proposal_id))


@router.post("/proposals/{proposal_id}/preview")
async def preview(request: Request, proposal_id: str) -> ProposalBundle:
    return ProposalBundle.model_validate(eye.preview(request.app.state.db, proposal_id))


@router.post("/proposals/{proposal_id}/approve")
async def approve(request: Request, proposal_id: str, body: SignedApproval) -> ApproveResponse:
    return ApproveResponse(execution=approvals.approve(request.app.state.db, proposal_id, body.model_dump()))


@router.post("/proposals/{proposal_id}/kill")
async def kill(request: Request, proposal_id: str) -> KillResponse:
    return KillResponse.model_validate(eye.kill(request.app.state.db, proposal_id))


@router.get("/executions")
async def list_executions(request: Request, limit: int = 50) -> ExecutionListResponse:
    """Audit + Undo screen: every execution, newest first, with its status and rows affected."""
    return ExecutionListResponse.model_validate({"executions": executor.list_executions(request.app.state.db, limit)})


@router.post("/executions/{execution_id}/undo")
async def undo(request: Request, execution_id: str) -> UndoResponse:
    return UndoResponse.model_validate(executor.undo(request.app.state.db, execution_id))


@router.post("/sessions/{session_id}/undo")
async def undo_session(request: Request, session_id: str) -> SessionUndoResponse:
    """Undo every committed execution of a session, newest first, all or nothing.
    Lives here, not in the sessions router, because only this router may call the executor."""
    conn = request.app.state.db
    if conn.execute("SELECT 1 FROM sessions WHERE id = ?", (session_id,)).fetchone() is None:
        raise ApiError(404, "NOT_FOUND", f"session {session_id} not found")
    return SessionUndoResponse.model_validate(executor.undo_session(conn, session_id))


@router.post("/interceptor/submit", status_code=201)
async def interceptor_submit(request: Request, body: InterceptorSubmitRequest) -> ProposalBundle:
    """Judge console and MCP bridge: any SQL, reviewed like an agent proposal.
    It is never executed from here; a write waits for a signed approval in the UI."""
    result = eye.review(request.app.state.db, {
        "session_id": None, "parent_id": None, "origin": "user", "tainted": False, "kind": "sql",
        "sql": body.sql, "params": [], "rationale": "submitted directly to the interceptor"})
    return ProposalBundle.model_validate({k: result[k] for k in ("proposal", "report", "pending")})
