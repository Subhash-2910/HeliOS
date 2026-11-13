"""Incident runner routes. The run happens in a worker thread; progress goes over the WS."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter
from ulid import ULID

from app.errors import ApiError
from app.gate import incidents
from app.gate import service as gate_service
from app.schemas import IncidentSummary, RunAccepted
from app.ws import hub

router = APIRouter(prefix="/api/incidents", tags=["incidents"])
_tasks: set[asyncio.Task[Any]] = set()


@router.post("/run", status_code=202)
async def run_incidents() -> RunAccepted:
    if _tasks:
        raise ApiError(409, "RUN_IN_PROGRESS", "the incident suite is already running")
    run_id = f"run_{ULID()}"

    async def _run() -> None:
        try:
            summary = await asyncio.to_thread(
                incidents.run, gate_service.submit, gate_service.post_result,
                on_progress=lambda p: hub.emit_soon("incidents.progress", p))
            await hub.emit("incidents.done", summary)
        except Exception:
            pass  # a failed run leaves /last unchanged

    task = asyncio.get_running_loop().create_task(_run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return RunAccepted(run_id=run_id)


@router.get("/last")
async def last() -> IncidentSummary:
    summary = incidents.last()
    if summary is None:
        raise ApiError(404, "NOT_FOUND", "no incident run yet")
    return IncidentSummary.model_validate(summary)
