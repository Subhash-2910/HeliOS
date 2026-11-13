"""HeliOS API: FastAPI app, routers, WebSocket hub."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from app import audit as audit_log
from app import errors
from app.config import settings
from app.db_app import init_db
from app.gate import service as gate_service
from app.routers import audit, dev, docs, gate, incidents, proposals, sessions, suite, system, workflows
from app.ui_static import mount_ui
from app.ws import hub


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = init_db()
    audit_log.ensure_genesis(app.state.db)
    gate_service.bind(app.state.db)
    hub.bind_loop()
    yield
    app.state.db.close()


app = FastAPI(title="HeliOS API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ui_origin, "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
errors.install(app)

# Routers that exist so far. Each feature adds its own router here when it lands
# (workflows later).
for r in (system, docs, proposals, sessions, audit, suite, workflows, gate, incidents):
    app.include_router(r.router)
if settings.dev:
    app.include_router(dev.router)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await hub.handle(ws)


# The stage runs one process: when ui/dist exists (python helios.py up --stage), serve it.
# Registered last so every API route and /ws win over the catch-all.
mount_ui(app, Path(__file__).resolve().parents[2] / "ui" / "dist")
