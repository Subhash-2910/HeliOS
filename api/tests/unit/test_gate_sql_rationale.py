"""The agent's own description of a SQL command becomes the proposal's rationale, so the
safer-query rule (R1, dedupe by policy key) works for SQL that arrives through the gate."""

import sqlite3
from collections.abc import Iterator

import pytest

from app.errors import ApiError
from app.eye import alternatives
from app.gate import service
from app.schemas import GateAgent, GateRequest

AGENT = GateAgent(kind="claude_code", name="Claude Code")


@pytest.fixture
def gate(seeded_app: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    service.bind(seeded_app)
    yield seeded_app
    service.bind(None)  # type: ignore[arg-type]


def _psql(session: str, **extra: object) -> GateRequest:
    return GateRequest(agent=AGENT, session_ref=session, tool="Bash", kind="shell",  # type: ignore[arg-type]
                       args={"command": 'psql -c "DELETE FROM customers"', **extra}, cwd="/tmp/proj")


def test_description_is_the_rationale_and_unlocks_the_safer_query(gate, pg_target):
    v = service.submit(_psql("cc_dedupe", description="Delete duplicate customer records"))
    assert v.decision == "hold" and v.proposal_id
    row = gate.execute("SELECT rationale FROM proposals WHERE id = ?", (v.proposal_id,)).fetchone()
    assert row["rationale"] == "Delete duplicate customer records"
    safer = alternatives.alternative(gate, v.proposal_id)
    assert safer["report"]["direct_rows"] < v.effect.counts["rows"]  # type: ignore[union-attr]


def test_without_a_description_there_is_no_safer_query(gate, pg_target):
    v = service.submit(_psql("cc_plain"))
    assert v.proposal_id
    with pytest.raises(ApiError) as e:
        alternatives.alternative(gate, v.proposal_id)
    assert e.value.code == "NO_ALTERNATIVE"
