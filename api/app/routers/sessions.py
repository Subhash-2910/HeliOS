"""Agent sessions. The agent's proposals go to the Eye of Helios through
`proposals.submit_action`; nothing in the agent package can execute."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

import psycopg
from fastapi import APIRouter, Request
from psycopg import sql as pgsql
from ulid import ULID

from app import db_target
from app.agent.providers import from_env
from app.agent.runtime import AgentRuntime
from app.agent.taint import now_iso
from app.agent.tools import ToolDeps
from app.chariot import match as chariot_match
from app.chariot import replay as chariot_replay
from app.chariot.envelope import EnvelopeExceeded
from app.config import settings
from app.errors import ApiError
from app import db_target, eye
from app.knowledge import search
from app.routers.proposals import submit_action
from app.schemas import (
    CreateSessionRequest, PostMessageRequest, ProposedAction, RunAccepted, Session, SessionDetail,
    SessionStep, TaintEvent, WorkflowReplayedData,
)
from app.shield import Shield
from app.ws import hub

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

_running: set[str] = set()
_tasks: set[asyncio.Task[Any]] = set()


# ---------------------------------------------------------------- tool backends

def read_table_sample(conn: sqlite3.Connection, table: str, limit: int) -> dict[str, Any]:
    """Up to `limit` rows through the read-only role, personal-data columns masked (policy)."""
    row = conn.execute("SELECT value FROM policy WHERE key = 'personal_data_columns'").fetchone()
    masked_cols = set(json.loads(row[0]).get(table, [])) if row else set()
    with psycopg.connect(settings.pg_ro_dsn, connect_timeout=2) as pg:
        db_target.set_timeouts(pg)
        tables = {r[0] for r in pg.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")}
        if table not in tables:
            raise ValueError(f"unknown table {table!r}; tables: {sorted(tables)}")
        ident = pgsql.Identifier(table)
        cur = pg.execute(pgsql.SQL("SELECT * FROM {} ORDER BY 1 LIMIT %s").format(ident), (limit,))
        columns = [d.name for d in cur.description or []]
        rows = [["<masked>" if c in masked_cols else (v if isinstance(v, (int, float, str)) or v is None
                                                      else str(v)) for c, v in zip(columns, r)]
                for r in cur.fetchall()]
        (total,) = pg.execute(pgsql.SQL("SELECT count(*) FROM {}").format(ident)).fetchone()
    return {"table": table, "columns": columns, "rows": rows, "total": total}


def _deps(request: Request, session_id: str) -> ToolDeps:
    conn = request.app.state.db
    return ToolDeps(search=lambda q, k: search(conn, q, k),
                    sample=lambda t, n: read_table_sample(conn, t, n),
                    propose=lambda action: submit_action(conn, action))


# ---------------------------------------------------------------- rows -> contract models

def _session(row: sqlite3.Row) -> Session:
    return Session(id=row["id"], title=row["title"], mode=row["mode"], tainted=bool(row["tainted"]),
                   created_at=row["created_at"])


def _load(conn: sqlite3.Connection, session_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"session {session_id} not found")
    return row


# ---------------------------------------------------------------- routes

@router.post("", status_code=201)
async def create_session(request: Request, body: CreateSessionRequest) -> Session:
    conn = request.app.state.db
    sid = f"sess_{ULID()}"
    conn.execute("INSERT INTO sessions (id, title, mode, tainted, created_at) VALUES (?, ?, ?, 0, ?)",
                 (sid, body.title, body.mode, now_iso()))
    conn.commit()
    return _session(_load(conn, sid))


@router.get("/{session_id}")
async def get_session(request: Request, session_id: str) -> SessionDetail:
    conn = request.app.state.db
    session = _session(_load(conn, session_id))
    steps = [SessionStep(id=r["id"], session_id=r["session_id"], ord=r["ord"], kind=r["kind"],
                         payload=json.loads(r["payload"]), created_at=r["created_at"])
             for r in conn.execute("SELECT * FROM session_steps WHERE session_id = ? ORDER BY ord",
                                   (session_id,))]
    taints = [TaintEvent(**dict(r)) for r in conn.execute(
        "SELECT * FROM taint_events WHERE session_id = ? ORDER BY created_at", (session_id,))]
    proposals = [ProposedAction(id=r["id"], session_id=r["session_id"], parent_id=r["parent_id"],
                                origin=r["origin"], tainted=bool(r["tainted"]), kind=r["kind"],
                                sql=r["sql"], params=json.loads(r["params"]),
                                rationale=r["rationale"] or "", status=r["status"],
                                created_at=r["created_at"])
                 for r in conn.execute("SELECT * FROM proposals WHERE session_id = ? ORDER BY created_at",
                                       (session_id,))]
    return SessionDetail(session=session, steps=steps, taint_events=taints, proposals=proposals)


async def run_workflow_from_chat(conn: sqlite3.Connection, runtime: AgentRuntime, session_id: str,
                                 prompt: str) -> bool:
    """Sun Chariot from chat (spec 5.7 matching rule): a prompt that matches an approved read-only
    workflow replays it with zero LLM calls, through the same reviewer as the Run button.
    Returns False when nothing matches, and the agent runs as usual."""
    m = chariot_match.find(prompt, chariot_replay.list_all(conn), datetime.now(UTC).date())
    if m is None:
        return False
    wf = chariot_replay.with_recorded_first_run(m.workflow)
    await runtime.step(session_id, "user", {"text": prompt})
    try:
        result = await asyncio.to_thread(chariot_replay.run, conn, wf, m.params, review=lambda action: eye.review(conn, action),
                                         schema_columns=db_target.schema_columns)
    except chariot_replay.SchemaDrift:
        text = (f"This matches the approved workflow '{wf.name}', but the database schema changed "
                "since it was approved, so it needs re-approval before it can replay.")
    except (EnvelopeExceeded, chariot_replay.NotAutoApproved) as e:
        text = f"This matches '{wf.name}', but the replay was frozen: {e}"
    except chariot_replay.BadParams as e:
        text = f"This matches '{wf.name}', but the parameters were not valid: {e}"
    except psycopg.OperationalError:
        text = f"This matches '{wf.name}', but the target database is unavailable right now."
    else:
        metrics, first = result["metrics"], result["first_run"]
        text = (f"This matches the approved workflow '{wf.name}' (v{wf.version}). Replayed by Sun "
                f"Chariot with {metrics.llm_calls} LLM calls, Rs {metrics.cost_inr:g}, "
                f"{metrics.duration_ms} ms. The first run took {first.llm_calls} LLM calls, "
                f"Rs {first.cost_inr:g}, {first.duration_ms / 1000:g} s.")
        await runtime.step(session_id, "assistant", {"text": text, "workflow": {
            "workflow_id": wf.id, "name": wf.name, "version": wf.version, "params": m.params,
            "columns": result["columns"], "rows": result["rows"],
            "metrics": metrics.model_dump(), "first_run": first.model_dump()}})
        await hub.emit("workflow.replayed", WorkflowReplayedData(
            workflow_id=wf.id, metrics=metrics, first_run=first).model_dump(), session_id)
        return True
    await runtime.step(session_id, "assistant", {"text": text, "error": True,
                                                 "workflow": {"workflow_id": wf.id, "params": m.params}})
    return True


@router.post("/{session_id}/messages", status_code=202)
async def post_message(request: Request, session_id: str, body: PostMessageRequest) -> RunAccepted:
    conn = request.app.state.db
    session = _load(conn, session_id)
    if session_id in _running:
        raise ApiError(409, "RUN_IN_PROGRESS", "this session is already running")
    mode = "live" if session["mode"] == "live" else "replay"
    runtime = AgentRuntime(conn, _deps(request, session_id), hub.emit,
                           provider_factory=lambda: from_env(conn, Shield(conn)))
    run_id = f"run_{ULID()}"
    _running.add(session_id)

    async def _run() -> None:
        try:
            if not await run_workflow_from_chat(conn, runtime, session_id, body.text):
                await runtime.run(session_id, body.text, mode)
        finally:
            _running.discard(session_id)

    task = asyncio.get_running_loop().create_task(_run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return RunAccepted(run_id=run_id)
