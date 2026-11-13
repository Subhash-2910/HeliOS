"""Health, keys, policy, LLM calls."""

import json

import psycopg
from fastapi import APIRouter, Request

from app import approvals, audit, db_target
from app.config import settings
from app.errors import ApiError
from app.eye import policy as eye_policy
from app.schemas import (
    CreateKeyRequest, CreateKeyResponse, HealthCounts, HealthResponse, LlmCallsResponse, LlmCallSummary,
    PolicyResponse, UpdatePolicyRequest,
)

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health(request: Request) -> HealthResponse:
    """Live row counts from the target database (the top bar reads these) and the audit chain state."""
    try:
        counts = db_target.table_counts(tuple(HealthCounts.model_fields))
    except psycopg.Error as e:
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    return HealthResponse(ok=True, mode=settings.agent_mode, counts=HealthCounts(**counts),
                          audit_ok=audit.verify(request.app.state.db)["ok"])


@router.post("/keys", status_code=201)
async def register_key(request: Request, body: CreateKeyRequest) -> CreateKeyResponse:
    return CreateKeyResponse(key_id=approvals.register_key(request.app.state.db, body.label, body.public_key))


@router.get("/policy")
async def get_policy(request: Request) -> PolicyResponse:
    """The organisation policy the Eye scores with (weights, thresholds, sensitivities, dedupe keys)."""
    return PolicyResponse.model_validate(eye_policy.load(request.app.state.db).as_dict())


@router.put("/policy")
async def put_policy(request: Request, body: UpdatePolicyRequest) -> PolicyResponse:
    """Edit the risk weights and table sensitivities. The Eye reads the policy table on every
    review, so the next review uses the new values. A user action: session taint does not apply."""
    conn = request.app.state.db
    policy, changed = eye_policy.update(conn, body)
    if changed:
        audit.append(conn, "user", "policy.updated", None, {"changed": changed})
    return PolicyResponse.model_validate(policy.as_dict())


@router.get("/llm-calls")
async def llm_calls(request: Request, session_id: str | None = None, limit: int = 50) -> LlmCallsResponse:
    """Outbound inspector: every LLM call with the exact redacted payload that left the
    machine and the vault tokens in it. Newest first."""
    conn = request.app.state.db
    where, args = ("WHERE session_id = ?", [session_id]) if session_id else ("", [])
    rows = conn.execute(f"SELECT * FROM llm_calls {where} ORDER BY created_at DESC LIMIT ?",
                        [*args, max(1, min(limit, 200))]).fetchall()
    return LlmCallsResponse(calls=[LlmCallSummary(
        id=r["id"], provider=r["provider"], model=r["model"], input_tokens=r["input_tokens"] or 0,
        output_tokens=r["output_tokens"] or 0, cost_inr=r["cost_inr"] or 0.0,
        duration_ms=r["duration_ms"] or 0, session_id=r["session_id"],
        payload_redacted=json.loads(r["payload_redacted"]) if r["payload_redacted"] else None,
        tokens_used=json.loads(r["tokens_used"]) if r["tokens_used"] else [],
        created_at=r["created_at"]) for r in rows])
