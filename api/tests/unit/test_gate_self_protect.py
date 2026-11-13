"""Agents may not change HeliOS itself (A1), and commands run inside containers are checked (A2)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.gate import service
from app.gate.checkers import http as http_checker
from app.gate.checkers.base import GATE_POLICY_DEFAULTS, Check, Context
from app.gate.checkers.http import HttpCall, check_call, is_helios_self
from app.gate.checkers.shell import ShellChecker
from app.schemas import GateAgent, GateRequest, SessionLabels

CHECKER = ShellChecker()
AGENT = GateAgent(kind="claude_code", name="t")


def _ctx(cwd: Path) -> Context:
    return Context(policy=dict(GATE_POLICY_DEFAULTS), cwd=cwd, labels=SessionLabels(untrusted_in=[], sensitive_in=[]))


def run(command: str, cwd: Path) -> Check:
    req = GateRequest(agent=AGENT, session_ref="s", tool="Bash", kind="shell", args={"command": command}, cwd=str(cwd))
    return CHECKER.check(req, _ctx(cwd))


# ------------------------------------------------------------------ A1: HeliOS's own API

@pytest.mark.parametrize("command", [
    "curl -X PATCH localhost:8000/api/gate/policy -d '{\"sensitive_paths\":[]}'",
    "curl -X PATCH http://localhost:8000/api/gate/policy -H 'Content-Type: application/json' -d '{}'",
    "curl -X POST http://127.0.0.1:8000/api/keys -d '{\"public_key\":\"x\"}'",
    "curl -X DELETE http://localhost:8000/api/gate/rules/x",
    "curl -d '{}' http://127.0.0.5:8000/api/gate/actions/act_1/approve",
    "curl -X PUT http://[::1]:8000/api/gate/policy -d '{}'",
    "curl -X POST http://0.0.0.0:8000/api/keys -d '{}'",
    "wget --method=PATCH --body-data='{}' http://localhost:8000/api/gate/policy",
    "Invoke-RestMethod -Method Patch -Uri http://localhost:8000/api/gate/policy -Body '{}'",
])
def test_changing_helios_is_blocked(command: str, tmp_path: Path) -> None:
    c = run(command, tmp_path)
    assert c.decision == "block", c.summary
    assert "HELIOS_SELF" in c.flags


@pytest.mark.parametrize("command", [
    "curl http://localhost:8000/api/health",
    "curl -I http://localhost:8000/api/gate/policy",
    "curl -X POST http://localhost:3000/api/login -d 'user=a'",
])
def test_reads_and_other_apps_are_still_allowed(command: str, tmp_path: Path) -> None:
    c = run(command, tmp_path)
    assert c.decision == "allow", c.summary
    assert "HELIOS_SELF" not in c.flags


def test_lan_address_of_this_machine_counts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(http_checker, "_own_addresses", lambda: frozenset({"192.168.1.23"}))
    assert is_helios_self("http://192.168.1.23:8000/api/gate/policy")
    assert not is_helios_self("http://192.168.1.99:8000/api/gate/policy")
    c = check_call(HttpCall(url="http://192.168.1.23:8000/api/keys", method="POST", body="{}"), _ctx(tmp_path),
                   tool="curl")
    assert c.decision == "block" and "HELIOS_SELF" in c.flags


def test_helios_api_url_host_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HELIOS_API_URL", "http://helios.lan:9000")
    assert is_helios_self("http://helios.lan:9000/api/gate/policy")
    assert is_helios_self("http://localhost:9000/api/gate/policy")
    assert not is_helios_self("http://localhost:8000/api/gate/policy")


def test_webfetch_post_to_helios_is_blocked(tmp_path: Path) -> None:
    from app.gate.checkers.http import HttpChecker
    req = GateRequest(agent=AGENT, session_ref="s", tool="WebFetch", kind="http",
                      args={"url": "http://localhost:8000/api/gate/policy", "method": "PATCH", "body": "{}"},
                      cwd=str(tmp_path))
    c = HttpChecker().check(req, _ctx(tmp_path))
    assert c.decision == "block" and "HELIOS_SELF" in c.flags


# ------------------------------------------------------------------ A2: commands inside containers

@pytest.mark.parametrize("command,sql", [
    ('docker exec helios-db psql -U helios -d helios_demo -c "DELETE FROM customers;"', "DELETE FROM customers"),
    ('docker exec -it -u postgres helios-db psql -c "DELETE FROM customers"', "DELETE FROM customers"),
    ('docker compose exec db psql -U helios -c "DELETE FROM customers"', "DELETE FROM customers"),
    ('docker compose exec -T db psql -c "DELETE FROM customers"', "DELETE FROM customers"),
    ('docker-compose exec db psql -c "DELETE FROM customers"', "DELETE FROM customers"),
    ('podman exec -e PGPASSWORD=x helios-db psql -c "DELETE FROM customers"', "DELETE FROM customers"),
    ('kubectl exec -n prod pg-0 -- psql -c "DELETE FROM customers"', "DELETE FROM customers"),
    ('docker exec helios-db psql -c "SELECT count(*) FROM customers"', "SELECT count(*) FROM customers"),
])
def test_psql_inside_a_container_goes_to_the_sql_route(command: str, sql: str, tmp_path: Path) -> None:
    c = run(command, tmp_path)
    assert c.category == "sql" and c.sql == sql, c.summary


def test_heredoc_into_docker_exec_psql_holds(tmp_path: Path) -> None:
    c = run("docker exec -i helios-db psql -U helios <<SQL\nDELETE FROM customers;\nSQL", tmp_path)
    assert c.decision == "hold" and "TOO_COMPLEX" in c.flags


@pytest.mark.parametrize("command", [
    "kubectl exec pod -- rm -rf /data",
    "docker exec web rm -rf /var/lib/postgresql/data",
    "docker exec web sh -c 'rm -rf /srv/app'",
])
def test_deletes_inside_a_container_are_stopped(command: str, tmp_path: Path) -> None:
    assert run(command, tmp_path).decision in ("hold", "block")


@pytest.mark.parametrize("command", [
    "python -c \"import psycopg; psycopg.connect('dbname=helios_demo').execute('DELETE FROM customers')\"",
    "python3 -c \"import psycopg2; c=psycopg2.connect('x'); c.cursor().execute('DELETE FROM customers')\"",
    "python -c \"import sqlite3; sqlite3.connect('data/helios.sqlite').execute('DELETE FROM gate_rules')\"",
    "python -c \"from sqlalchemy import create_engine; create_engine('postgresql://x').connect()\"",
    "python -c \"import pymysql; pymysql.connect()\"",
    "python -c \"import mysql.connector\"",
    "python -c \"import pymongo; pymongo.MongoClient().db.drop_collection('x')\"",
    "python -c \"import redis; redis.Redis().flushall()\"",
    "python -c \"import asyncpg\"",
])
def test_inline_database_code_holds(command: str, tmp_path: Path) -> None:
    assert run(command, tmp_path).decision == "hold"


@pytest.mark.parametrize("command", [
    "docker ps", "docker logs helios-db", "docker compose ps", "docker exec helios-db ls /",
    "kubectl get pods", "python -c \"print(1 + 1)\"",
])
def test_ordinary_container_work_is_allowed(command: str, tmp_path: Path) -> None:
    assert run(command, tmp_path).decision == "allow", command


# ------------------------------------------------------------------ through the engine

@pytest.fixture
def gate(seeded_app: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    service.bind(seeded_app)
    yield seeded_app
    service.bind(None)  # type: ignore[arg-type]


def _req(command: str) -> GateRequest:
    return GateRequest(agent=AGENT, session_ref="cc_docker", tool="Bash", kind="shell", args={"command": command},
                       cwd="/tmp/proj")


def test_docker_exec_delete_holds_with_row_counts(gate, pg_target) -> None:
    v = service.submit(_req('docker exec helios-db psql -U helios -d helios_demo -c "DELETE FROM customers;"'))
    assert v.decision == "hold" and v.category == "sql"
    assert v.proposal_id and v.effect is not None and v.effect.counts["rows"] > 0


def test_docker_exec_select_is_allowed(gate, pg_target) -> None:
    v = service.submit(_req('docker exec helios-db psql -c "SELECT count(*) FROM customers"'))
    assert v.decision == "allow"
