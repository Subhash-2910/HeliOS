"""GET /api/executions: every execution, newest first, for the Audit + Undo screen.

The listing tests commit real writes, so they need the seeded target (fixture `fresh_target`)
and skip when it is not running.
"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import executor
from app.main import app
from app.schemas import Execution, ExecutionListResponse
from tests.unit.test_undo import approve_and_run


def test_nothing_executed_lists_nothing(seeded_app: sqlite3.Connection) -> None:
    assert executor.list_executions(seeded_app) == []


def test_newest_first_with_status_and_rows(fresh_target: None, seeded_app: sqlite3.Connection) -> None:
    first = approve_and_run(seeded_app, "UPDATE customers SET city = 'Mangaluru' WHERE id = 11")
    second = approve_and_run(seeded_app, "UPDATE customers SET city = 'Hubballi' WHERE id IN (12, 13)")
    executor.undo(seeded_app, first["id"])

    listed = executor.list_executions(seeded_app)

    assert [e["id"] for e in listed] == [second["id"], first["id"]]
    assert [e["status"] for e in listed] == ["committed", "undone"]
    assert [e["proposal_id"] for e in listed] == [second["proposal_id"], first["proposal_id"]]
    assert [e["rows_affected"] for e in listed] == [{"customers": 2}, {"customers": 1}]
    for e in listed:
        Execution.model_validate(e)


@pytest.mark.parametrize("limit,count", [(1, 1), (0, 1), (-5, 1), (2, 2), (10_000, 2)])
def test_limit_is_clamped(fresh_target: None, seeded_app: sqlite3.Connection, limit: int, count: int) -> None:
    approve_and_run(seeded_app, "UPDATE customers SET city = 'Mangaluru' WHERE id = 11")
    newest = approve_and_run(seeded_app, "UPDATE customers SET city = 'Hubballi' WHERE id = 12")

    listed = executor.list_executions(seeded_app, limit=limit)

    assert len(listed) == count
    assert listed[0]["id"] == newest["id"]


def test_route_returns_the_contract_shape() -> None:
    with TestClient(app) as client:
        r = client.get("/api/executions", params={"limit": 5})
    assert r.status_code == 200, r.text
    body = ExecutionListResponse.model_validate(r.json())
    assert len(body.executions) <= 5
