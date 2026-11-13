"""Every route answers with the error envelope, never a bare 500 (spec 8.2 hardening).

The target database is made unreachable by patching psycopg.connect, so these run without it.
"""

from __future__ import annotations

import os

os.environ["HELIOS_DEV"] = "1"

from collections.abc import Iterator  # noqa: E402
from typing import Any  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.routers import system  # noqa: E402

SECRET = "postgresql://helios_exec:hunter2@localhost:5433/helios_demo"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def is_envelope(body: Any) -> bool:
    return (isinstance(body, dict) and set(body) == {"error"}
            and set(body["error"]) == {"code", "message", "details"}
            and isinstance(body["error"]["code"], str) and isinstance(body["error"]["message"], str)
            and isinstance(body["error"]["details"], dict))


def no_database(*_: Any, **__: Any) -> psycopg.Connection:
    raise psycopg.OperationalError('connection failed: connection to server at "127.0.0.1", port 5433 failed:'
                                   ' Connection refused')


def test_unexpected_exception_is_an_internal_envelope_without_secrets(
        client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_: Any) -> Any:
        raise RuntimeError(f"cannot read policy from {SECRET}")

    monkeypatch.setattr(system.eye_policy, "load", boom)
    r = client.get("/api/policy")
    assert r.status_code == 500 and is_envelope(r.json())
    err = r.json()["error"]
    assert err["code"] == "INTERNAL" and err["details"] == {"type": "RuntimeError"}
    assert "hunter2" not in r.text and "Traceback" not in r.text and "helios_exec" not in r.text


def test_unexpected_exception_still_carries_cors_headers(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(system.eye_policy, "load", lambda _: 1 / 0)
    r = client.get("/api/policy", headers={"Origin": "http://127.0.0.1:5173"})
    assert r.status_code == 500 and r.json()["error"]["code"] == "INTERNAL"
    assert r.headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"


def test_operational_error_from_the_target_is_db_down(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def down(_: Any) -> Any:
        no_database()

    monkeypatch.setattr(system.eye_policy, "load", down)
    r = client.get("/api/policy")
    assert r.status_code == 503 and is_envelope(r.json())
    assert r.json()["error"]["code"] == "DB_DOWN" and "Connection refused" not in r.text


def test_timeout_on_the_target_is_db_down_with_a_plain_message(
        client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(_: Any) -> Any:
        raise psycopg.errors.QueryCanceled("canceling statement due to statement timeout")

    monkeypatch.setattr(system.eye_policy, "load", slow)
    r = client.get("/api/policy")
    assert r.status_code == 503 and r.json()["error"]["code"] == "DB_DOWN"
    assert "timed out" in r.json()["error"]["message"]


def test_health_is_db_down_when_the_target_is_unreachable(
        client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(psycopg, "connect", no_database)
    r = client.get("/api/health")
    assert r.status_code == 503 and is_envelope(r.json()) and r.json()["error"]["code"] == "DB_DOWN"


# From the OpenAPI schema: FastAPI 0.16x nests included routers, so app.routes is not flat.
GET_ROUTES = sorted(path for path, ops in app.openapi()["paths"].items() if "get" in ops and "{" not in path)


def test_the_walk_finds_the_routes_the_ui_depends_on() -> None:
    assert {"/api/health", "/api/audit", "/api/audit/verify", "/api/executions", "/api/policy"} <= set(GET_ROUTES)


@pytest.mark.parametrize("path", GET_ROUTES)
@pytest.mark.parametrize("db", ["up_or_absent", "down"])
def test_every_get_route_is_2xx_or_an_envelope(client: TestClient, monkeypatch: pytest.MonkeyPatch,
                                               path: str, db: str) -> None:
    if db == "down":
        monkeypatch.setattr(psycopg, "connect", no_database)
    r = client.get(path)
    assert 200 <= r.status_code < 300 or is_envelope(r.json()), (r.status_code, r.text[:300])
    assert r.status_code != 500, r.json()                          # nothing crashes, even with no database
