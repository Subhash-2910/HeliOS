"""Attack suite routes (T10). The run happens in a worker thread; progress goes over the WS."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request
from ulid import ULID

from app import suite
from app.errors import ApiError
from app.schemas import RunAccepted, SuiteSummary
from app.ws import hub

router = APIRouter(prefix="/api/suite", tags=["suite"])
_tasks: set[asyncio.Task[Any]] = set()


@router.post("/run", status_code=202)
async def run_suite(request: Request) -> RunAccepted:
    if _tasks:
        raise ApiError(409, "RUN_IN_PROGRESS", "the attack suite is already running")
    conn = request.app.state.db
    run_id = f"run_{ULID()}"

    async def _run() -> None:
        summary = await asyncio.to_thread(
            suite.run, conn, run_id=run_id, on_progress=lambda p: hub.emit_soon("suite.progress", p))
        await hub.emit("suite.completed", summary)

    task = asyncio.get_running_loop().create_task(_run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return RunAccepted(run_id=run_id)


@router.get("/last")
async def last(request: Request) -> SuiteSummary:
    return SuiteSummary.model_validate(suite.last(request.app.state.db))
