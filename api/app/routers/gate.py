"""Gate routes (contracts/api.md, "Gate"). The engine lives in app.gate.service."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Query, Response

from app.gate import service
from app.schemas import (
    AgentListResponse, CustomRule, CustomRuleImportRequest, CustomRuleImportResponse, CustomRuleListResponse,
    CustomRulePatch, GateAction, GatePolicy, GateActionListResponse, GateActionStatus, GateRequest, GateResult,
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


# Custom rules and the editable gate policy. Bodies are read raw so a bad field answers
# 422 VALIDATION with details.field (contracts/api.md), not the generic validation list.

@router.get("/gate/policy")
def get_policy() -> GatePolicy:
    return service.get_policy()


@router.patch("/gate/policy")
def patch_policy(body: dict[str, Any] = Body(...)) -> GatePolicy:
    return service.patch_policy(body)


@router.get("/gate/rules")
def list_rules() -> CustomRuleListResponse:
    return CustomRuleListResponse(rules=service.list_rules())


@router.post("/gate/rules", status_code=201)
def create_rule(body: dict[str, Any] = Body(...)) -> CustomRule:
    return service.create_rule(body)


@router.post("/gate/rules/import")
def import_rules(body: CustomRuleImportRequest) -> CustomRuleImportResponse:
    return CustomRuleImportResponse(imported=service.import_rules(body))


@router.patch("/gate/rules/{rule_id}")
def patch_rule(rule_id: str, body: CustomRulePatch) -> CustomRule:
    return service.set_rule_enabled(rule_id, body.enabled)


@router.delete("/gate/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: str) -> Response:
    service.delete_rule(rule_id)
    return Response(status_code=204)
