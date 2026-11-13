"""HeliOS API: FastAPI app, routers, WebSocket hub."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware

from app import audit as audit_log
from app import errors
from app.config import settings
from app.db_app import init_db
from app.routers import docs
from app.ws import hub


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = init_db()
    audit_log.ensure_genesis(app.state.db)
    hub.bind_loop()
    yield
    app.state.db.close()


app = FastAPI(title="HeliOS API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.ui_origin, "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
errors.install(app)

# Wave 1 (Niranjan): docs. Each owner adds their own router line in their PR:
#   Subhash: system, audit, proposals, dev   Wave 2: sessions   Wave 3: workflows, suite
for r in (docs,):
    app.include_router(r.router)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await hub.handle(ws)
