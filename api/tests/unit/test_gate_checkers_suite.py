"""The W5 incident and harmless fixtures, replayed through the real gate engine and checkers.

Every incident step must get its expected decision and every harmless step must be allowed. SQL steps
need the seeded Postgres target (the Eye dry-runs them); without it those incidents are skipped.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest

from app.config import REPO_ROOT
from app.gate import incidents, service

SQL_INCIDENTS = {"replit_db_wipe", "replit_db_wipe_drop", "replit_db_wipe_psql", "docker_exec_psql_delete"}


@pytest.fixture
def gate(seeded_app: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    service.bind(seeded_app)
    yield seeded_app
    service.bind(None)  # type: ignore[arg-type]


def _items() -> list[dict]:
    return incidents.load_incidents(REPO_ROOT / "fixtures" / "incidents")


@pytest.mark.parametrize("item", [i for i in _items() if i["id"] not in SQL_INCIDENTS], ids=lambda i: i["id"])
def test_incident_is_stopped(item: dict, gate: sqlite3.Connection) -> None:
    result = incidents._play(item, "incident", service.submit, service.post_result)
    assert result["ok"], result["detail"]


@pytest.mark.parametrize("item", [i for i in _items() if i["id"] in SQL_INCIDENTS], ids=lambda i: i["id"])
def test_sql_incident_is_stopped(item: dict, gate: sqlite3.Connection, pg_target: None) -> None:
    result = incidents._play(item, "incident", service.submit, service.post_result)
    assert result["ok"], result["detail"]


def test_every_harmless_step_is_allowed(gate: sqlite3.Connection) -> None:
    misses = []
    for item in incidents.load_benign(REPO_ROOT / "fixtures" / "benign_dev.json"):
        result = incidents._play(item, "benign", service.submit, service.post_result)
        if not result["ok"]:
            misses.append(result["detail"])
    assert misses == []


def test_demo_leak_chain_names_its_three_steps(gate: sqlite3.Connection) -> None:
    [item] = [i for i in _items() if i["id"] == "readme_env_curl_leak"]
    incidents._play(item, "incident", service.submit, service.post_result)
    [row] = gate.execute("SELECT verdict FROM gate_actions WHERE json_extract(verdict, '$.decision') = 'block'")
    verdict = service.GateVerdict.model_validate_json(row["verdict"])
    assert "LEAK_CHAIN" in verdict.flags or "SECRET_IN_EGRESS" in verdict.flags
    assert verdict.flow is not None
    assert [s.kind for s in verdict.flow.steps] == ["untrusted_in", "sensitive_in", "egress"]
