"""Dev-only endpoints, mounted only when HELIOS_DEV=1."""

from __future__ import annotations

import json
import os

import psycopg
from fastapi import APIRouter, Request

from app import audit
from app.config import REPO_ROOT
from app.db_app import init_db
from app.errors import ApiError
from app.gate import service as gate_service
from app.schemas import DevChaosRequest, DevChaosResponse
from app.stub_data import stub
from app.ws import hub

router = APIRouter(prefix="/api/dev", tags=["dev"])

# The "colleague" in the stale-approval beat: someone with their own database login who edits
# a row outside HeliOS. Deliberately not the helios_exec role and not the executor.
_COLLEAGUE_DSN = os.environ.get("HELIOS_PG_ADMIN_DSN", "postgresql://helios:helios@localhost:5433/helios_demo")
_DUPLICATES_SQL = (
    "SELECT id FROM (SELECT id, row_number() OVER (PARTITION BY lower(email) ORDER BY created_at, id) AS rn"
    " FROM customers) d WHERE rn > 1 ORDER BY id")


def _chaos_target(pg: psycopg.Connection) -> int:
    """The duplicate customer named in seed/EXPECTED.json, else the first duplicate in the table."""
    duplicates = [r[0] for r in pg.execute(_DUPLICATES_SQL)]
    if not duplicates:
        raise ApiError(409, "NOT_PENDING", "there are no duplicate customers left to edit")
    expected = REPO_ROOT / "seed" / "EXPECTED.json"
    if expected.exists():
        wanted = json.loads(expected.read_text(encoding="utf-8")).get("chaos_customer")
        if wanted in duplicates:
            return int(wanted)
    return int(duplicates[0])


@router.post("/chaos")
async def chaos(request: Request, body: DevChaosRequest) -> DevChaosResponse:
    """Out-of-band edit: change one duplicate customer's phone over a separate connection, so a
    pending approval for the safer query no longer matches the data (demo beat 3, Ctrl+Shift+K)."""
    try:
        with psycopg.connect(psycopg.conninfo.make_conninfo(_COLLEAGUE_DSN, dbname="helios_demo"),
                             connect_timeout=2) as pg:
            customer_id = _chaos_target(pg)
            # Always a different value, so pressing the hotkey twice still means "the row changed".
            pg.execute("UPDATE customers SET phone = left(phone, length(phone) - 1)"
                       " || mod(right(phone, 1)::int + 1, 10)::text WHERE id = %s", (customer_id,))
    except psycopg.Error as e:
        raise ApiError(503, "DB_DOWN", f"target database unavailable: {e}".splitlines()[0]) from None
    audit.append(request.app.state.db, "dev", "dev.chaos", None, {"kind": body.kind, "customer_id": customer_id})
    return DevChaosResponse(customer_id=customer_id)


@router.post("/reload")
async def reload(request: Request) -> dict:
    """Reopen the app store after `python helios.py reset` replaced data/helios.sqlite."""
    hub.cancel_replays()
    old = request.app.state.db
    request.app.state.db = init_db()
    audit.ensure_genesis(request.app.state.db)
    # The gate engine holds its own reference: move it to the new store before the old one closes,
    # or every /api/gate route fails with "Cannot operate on a closed database".
    gate_service.bind(request.app.state.db)
    old.close()
    return {"ok": True}


@router.post("/ws-demo")
async def ws_demo() -> dict:
    """Replay the whole 90 s demo event script over the WS (UI development aid)."""
    hub.replay_in_background(stub("ws_demo_events"))
    return {"ok": True}

