"""Sun Chariot workflows. Every replay is a proposal (origin=workflow) reviewed by the Eye
of Helios, like anything else that touches the database."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, Request

from app import audit, db_target, eye
from app.chariot import replay
from app.errors import ApiError
from app.schemas import WorkflowListResponse, WorkflowReplayedData, WorkflowRunRequest, WorkflowRunResponse
from app.ws import hub

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.get("")
async def list_workflows(request: Request) -> WorkflowListResponse:
    return WorkflowListResponse(workflows=[replay.with_recorded_first_run(wf)
                                           for wf in replay.list_all(request.app.state.db)])


@router.post("/{workflow_id}/run")
async def run_workflow(request: Request, workflow_id: str, body: WorkflowRunRequest) -> WorkflowRunResponse:
    conn = request.app.state.db
    wf = replay.load(conn, workflow_id)
    if wf is None:
        raise ApiError(404, "NOT_FOUND", f"workflow {workflow_id} not found")
    wf = replay.with_recorded_first_run(wf)
    try:
        result = replay.run(conn, wf, dict(body.params), review=lambda action: eye.review(conn, action),
                            schema_columns=db_target.schema_columns)
    except replay.SchemaDrift as e:
        raise ApiError(409, "SCHEMA_DRIFT", str(e), {"workflow_id": wf.id}) from None
    except replay.BadParams as e:
        raise ApiError(422, "VALIDATION", str(e), {"params": body.params}) from None
    except replay.EnvelopeExceeded as e:
        audit.append(conn, "workflow", "workflow.envelope_exceeded", wf.id,
                     {"violations": e.violations, "params": dict(body.params)})
        raise ApiError(409, "ENVELOPE_EXCEEDED", f"replay of '{wf.name}' exceeds its approved envelope",
                       {"workflow_id": wf.id, "violations": e.violations,
                        "envelope": wf.envelope.model_dump()}) from None
    except replay.NotAutoApproved as e:
        raise ApiError(409, "ENVELOPE_EXCEEDED", f"replay is outside its read-only envelope: {e}") from None
    except psycopg.OperationalError as e:
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    audit.append(conn, "workflow", "workflow.run", wf.id, {
        "params": dict(body.params), "row_count": len(result["rows"]), "llm_calls": result["metrics"].llm_calls,
        "duration_ms": result["metrics"].duration_ms, "schema_hash": wf.schema_hash})
    await hub.emit("workflow.replayed", WorkflowReplayedData(
        workflow_id=wf.id, metrics=result["metrics"], first_run=result["first_run"]).model_dump())
    return WorkflowRunResponse(**result)
