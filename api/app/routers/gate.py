"""Gate routes (contracts/api.md, "Gate"). The engine lives in app.gate.service."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.gate import service
from app.schemas import (
    AgentListResponse, GateAction, GateActionListResponse, GateActionStatus, GateRequest, GateResult,
    GateResultResponse, GateToolsRequest, GateToolsResponse, GateVerdict, SignedApproval,
)

router = APIRouter(prefix="/api", tags=["gate"])


@router.post("/gate")
def gate(body: GateRequest) -> GateVerdict:
    return service.submit(body)


@router.post("/gate/result")
def gate_result(body: GateResult) -> GateResultResponse:
    return service.post_result(body)


@router.get("/gate/actions")
def list_actions(session_ref: str | None = None, status: GateActionStatus | None = None,
                 limit: int = Query(50, ge=1, le=200)) -> GateActionListResponse:
    return GateActionListResponse(actions=service.list_actions(session_ref, status, limit))


@router.get("/gate/actions/{action_id}")
def get_action(action_id: str) -> GateAction:
    return service.get_action(action_id)


@router.post("/gate/actions/{action_id}/approve")
def approve(action_id: str, body: SignedApproval) -> GateAction:
    return service.approve(action_id, body.model_dump())


@router.post("/gate/actions/{action_id}/deny")
def deny(action_id: str) -> GateAction:
    return service.deny(action_id)


@router.post("/gate/tools")
def tools(body: GateToolsRequest) -> GateToolsResponse:
    return service.check_tools(body)


@router.get("/agents")
def agents() -> AgentListResponse:
    return AgentListResponse(agents=service.agents())
