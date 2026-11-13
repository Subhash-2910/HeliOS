"""Audit log routes (T8): list newest first, and verify the hash chain."""

from fastapi import APIRouter, Request

from app import audit
from app.schemas import AuditListResponse, AuditVerifyResponse

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def list_audit(request: Request, limit: int = 50, before: int | None = None) -> AuditListResponse:
    return AuditListResponse(entries=audit.list_entries(request.app.state.db, limit, before))


@router.get("/verify")
async def verify(request: Request) -> AuditVerifyResponse:
    return AuditVerifyResponse(**audit.verify(request.app.state.db))
