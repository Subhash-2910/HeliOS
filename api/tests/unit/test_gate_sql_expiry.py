"""Finding 3 (docs/review/state_machines.md): SQL holds expire with their review window."""

import json
import sqlite3
from collections.abc import Iterator

import pytest

from app.gate import service
from app.schemas import GateAgent, GateRequest

AGENT = GateAgent(kind="claude_code", name="Claude Code")


@pytest.fixture
def gate(seeded_app: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    service.bind(seeded_app)
    yield seeded_app
    service.bind(None)  # type: ignore[arg-type]


def req(session: str, tool: str, kind: str = "shell", **args: object) -> GateRequest:
    return GateRequest(agent=AGENT, session_ref=session, tool=tool, kind=kind, args=args,  # type: ignore[arg-type]
                       cwd="/tmp/proj")


def _sql_hold(gate: sqlite3.Connection, n: str, gate_exp: str, prop_exp: str, pstatus: str = "review") -> str:
    gate.execute("INSERT INTO proposals (id, origin, kind, sql, status, expires_at, created_at)"
                 " VALUES (?, 'agent', 'sql', 'DELETE FROM t', ?, ?, '2026-01-01T00:00:00Z')",
                 (f"prop_{n}", pstatus, prop_exp))
    gate.execute("INSERT INTO gate_actions (id, session_ref, request, verdict, status, action_hash, expires_at,"
                 " created_at) VALUES (?, ?, ?, ?, 'held', 'h', ?, '2026-01-01T00:00:00Z')",
                 (f"gact_{n}", f"cc_{n}",
                  req(f"cc_{n}", "Bash", command="psql -c 'DELETE FROM t'").model_dump_json(),
json.dumps({"action_id": f"gact_{n}", "decision": "hold", "category": "sql", "summary": "s",
                             "flags": [], "effect": None, "flow": None, "proposal_id": f"prop_{n}",
                             "action_hash": "h", "expires_at": gate_exp}), gate_exp))
    gate.commit()
    return f"gact_{n}"


def test_sql_hold_past_expiry_expires_and_leaves_the_held_list(gate):
    aid = _sql_hold(gate, "e1", "2000-01-01T00:00:00Z", "2000-01-01T00:00:00Z")
    assert aid not in [a.verdict.action_id for a in service.list_actions(None, "held", 100)]
    assert service.get_action(aid).status == "expired"
    assert aid in [a.verdict.action_id for a in service.list_actions(None, "expired", 100)]
    ev = gate.execute("SELECT event FROM audit_log WHERE ref_id = ?", (aid,)).fetchall()
    assert [e["event"] for e in ev] == ["gate.expired"]


def test_rearmed_sql_hold_copies_the_new_expiry_and_stays_held(gate):
    aid = _sql_hold(gate, "e2", "2000-01-01T00:00:00Z", "2999-01-01T00:00:00Z")
    held = service.list_actions(None, "held", 100)
    assert [a.verdict.expires_at for a in held if a.verdict.action_id == aid] == ["2999-01-01T00:00:00Z"]


def test_approved_sql_proposal_past_expiry_still_syncs_as_approved(gate):
    aid = _sql_hold(gate, "e3", "2000-01-01T00:00:00Z", "2000-01-01T00:00:00Z", "approved")
    assert service.get_action(aid).status == "approved"
