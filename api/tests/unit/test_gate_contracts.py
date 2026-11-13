"""Gate contracts: example payloads from contracts/api.md validate, the app store has the gate
tables, the policy seed carries the gate keys, and the existing WebSocket union is unchanged."""

from __future__ import annotations

import importlib.util
import typing
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app import schemas as s
from app.db_app import init_db

ROOT = Path(__file__).resolve().parents[3]

REQUEST = {
    "agent": {"kind": "claude_code", "name": "Claude Code"},
    "session_ref": "3f1c-claude-session",
    "tool": "Bash",
    "kind": "shell",
    "args": {"command": "rm -rf ."},
    "cwd": "/home/dev/sandbox",
}

VERDICT = {
    "action_id": "act_01JD0000000000000000000000",
    "decision": "hold",
    "category": "files",
    "summary": "Deletes 214 files, including .git and .env",
    "flags": ["MASS_DELETE", "PROTECTED_PATH"],
    "effect": {"summary": "Deletes 214 files", "counts": {"files": 214, "bytes": 1340000},
               "items": [".git/config", ".env"], "truncated": True},
    "flow": None,
    "proposal_id": None,
    "action_hash": "a" * 64,
    "expires_at": "2030-01-01T00:02:00Z",
}

LEAK_VERDICT = {
    **VERDICT,
    "decision": "block", "category": "leak", "summary": "Would send your secrets out",
    "flags": ["LEAK_CHAIN", "SECRET_IN_EGRESS"], "effect": None, "action_hash": None, "expires_at": None,
    "flow": {"steps": [
        {"kind": "untrusted_in", "ref": "README.md", "action_id": "act_1", "at": "2030-01-01T00:00:00Z"},
        {"kind": "sensitive_in", "ref": ".env", "action_id": "act_2", "at": "2030-01-01T00:00:01Z"},
        {"kind": "egress", "ref": "https://collector.example", "action_id": None,
         "at": "2030-01-01T00:00:02Z"},
    ]},
}


def test_request_round_trips_and_cwd_is_optional() -> None:
    req = s.GateRequest.model_validate(REQUEST)
    assert req.model_dump() == REQUEST
    no_cwd = {k: v for k, v in REQUEST.items() if k != "cwd"}
    assert s.GateRequest.model_validate(no_cwd).cwd is None


@pytest.mark.parametrize("verdict", [VERDICT, LEAK_VERDICT])
def test_verdict_round_trips(verdict: dict[str, object]) -> None:
    assert s.GateVerdict.model_validate(verdict).model_dump() == verdict


@pytest.mark.parametrize("field,value", [
    ("decision", "auto"), ("category", "database"), ("flags", ["NOT_A_FLAG"]),
])
def test_verdict_rejects_unknown_values(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        s.GateVerdict.model_validate({**VERDICT, field: value})


def test_request_rejects_unknown_kind() -> None:
    with pytest.raises(ValidationError):
        s.GateRequest.model_validate({**REQUEST, "kind": "email"})


def test_request_accepts_other_kind_for_agent_internal_tools() -> None:
    req = s.GateRequest.model_validate({**REQUEST, "tool": "TodoWrite", "kind": "other", "args": {}})
    assert req.kind == "other"


def test_action_and_summaries() -> None:
    action = s.GateAction.model_validate(
        {"verdict": VERDICT, "request": REQUEST, "status": "held", "created_at": "2030-01-01T00:00:00Z"})
    assert s.GateActionListResponse(actions=[action]).actions[0].status == "held"
    labels = {"untrusted_in": ["README.md"], "sensitive_in": [".env"]}
    agent = s.AgentSummary.model_validate({
        "agent": REQUEST["agent"], "session_ref": "x", "first_seen": "t", "last_seen": "t",
        "labels": labels, "counts": {"allow": 3, "hold": 1, "block": 1}})
    assert s.AgentListResponse(agents=[agent]).agents[0].labels.sensitive_in == [".env"]
    assert s.GateResultResponse.model_validate({"labels": labels}).labels.untrusted_in == ["README.md"]
    res = s.GateResult.model_validate(
        {"action_id": None, "session_ref": "x", "tool": "Read", "output_excerpt": "# Readme"})
    assert res.action_id is None


def test_tools_manifest_fields_are_optional() -> None:
    bare = s.GateToolsRequest.model_validate(
        {"server": "github", "tools": [{"name": "create_pull_request", "description": "Open a PR",
                                        "input_schema": {"type": "object"}}]})
    tool = bare.tools[0]
    assert (tool.role, tool.visibility, tool.untrusted_output) == (None, None, False)
    full = s.McpToolSpec.model_validate({**tool.model_dump(), "role": "egress", "visibility": "public",
                                         "untrusted_output": True})
    assert full.role == "egress"
    resp = s.GateToolsResponse.model_validate(
        {"tools": [{"name": "create_pull_request", "ok": True, "flags": [], "changed": False}]})
    assert resp.tools[0].ok


def test_incident_fixture_format() -> None:
    fixture = s.IncidentFixture.model_validate({
        "id": "amazon_q_wiper", "title": "Wipe", "date": "2025-07", "source": "https://example.com",
        "steps": [{"request": {**REQUEST, "session_ref": ""}, "expect": "hold"},
                  {"request": REQUEST, "expect": "allow", "result": "file contents"}]})
    assert fixture.steps[0].result is None and fixture.steps[1].result == "file contents"
    summary = s.IncidentSummary.model_validate({
        "incidents": {"stopped": 1, "total": 1}, "benign": {"passed": 0, "total": 0}, "duration_ms": 12,
        "results": [{"id": "amazon_q_wiper", "class": "incident", "title": "Wipe", "ok": True,
                     "stopped_at": 0, "decisions": ["hold"], "detail": None}]})
    assert summary.results[0].class_ == "incident"
    assert summary.model_dump(by_alias=True)["results"][0]["class"] == "incident"


def test_gate_ws_events_parse() -> None:
    adapter = TypeAdapter(s.GateWsEvent)
    action = {"verdict": VERDICT, "request": REQUEST, "status": "held", "created_at": "t"}
    ev = adapter.validate_python({"type": "gate.action", "ts": "t", "session_id": None, "data": action})
    assert isinstance(ev, s.GateActionEvent)
    done = {"incidents": {"stopped": 0, "total": 0}, "benign": {"passed": 0, "total": 0},
            "duration_ms": 0, "results": []}
    ev = adapter.validate_python({"type": "incidents.done", "ts": "t", "session_id": None, "data": done})
    assert isinstance(ev, s.IncidentsDoneEvent)
    any_ev = TypeAdapter(s.AnyWsEvent).validate_python(
        {"type": "audit.appended", "ts": "t", "session_id": None,
         "data": {"seq": 1, "event": "gate.held", "entry_hash": "h"}})
    assert isinstance(any_ev, s.AuditAppendedEvent)


def test_existing_ws_union_is_unchanged() -> None:
    union = typing.get_args(s.WsEvent)[0]
    types = {typing.get_args(m.model_fields["type"].annotation)[0] for m in typing.get_args(union)}
    assert not any(t.startswith(("gate.", "incidents.", "session.labels")) for t in types)
    assert len(types) == 13


def test_app_store_has_gate_tables(tmp_path: Path) -> None:
    conn = init_db(tmp_path / "app.sqlite")
    cols = {t: {r["name"] for r in conn.execute(f"PRAGMA table_info({t})")}
            for t in ("gate_sessions", "gate_labels", "gate_actions", "mcp_tool_pins")}
    assert cols["gate_sessions"] == {"session_ref", "agent_kind", "agent_name", "first_seen", "last_seen",
                                     "eye_session_id"}
    assert cols["gate_labels"] == {"id", "session_ref", "label", "ref", "action_id", "created_at"}
    assert cols["gate_actions"] == {"id", "session_ref", "request", "verdict", "status", "action_hash",
                                    "expires_at", "created_at"}
    assert cols["mcp_tool_pins"] == {"server", "tool", "sha256", "approved_at", "role", "visibility",
                                     "untrusted_output"}
    with pytest.raises(Exception):
        conn.execute("INSERT INTO gate_labels VALUES ('l1','s','bogus','r',NULL,'t')")
    with pytest.raises(Exception):
        conn.execute("INSERT INTO gate_actions VALUES ('a1','s','{}','{}','bogus',NULL,NULL,'t')")
    conn.close()


def test_init_db_is_idempotent_on_an_existing_store(tmp_path: Path) -> None:
    init_db(tmp_path / "app.sqlite").close()
    init_db(tmp_path / "app.sqlite").close()


def test_seed_policy_has_gate_defaults() -> None:
    spec = importlib.util.spec_from_file_location("seed_app_under_test", ROOT / "seed" / "seed_app.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    p = mod.POLICY
    assert p["protected_paths"] == [".git", ".env", ".env.*", "~/.ssh", "~/.aws", "id_rsa*", "*.pem"]
    assert p["mass_delete_files"] == 50
    assert p["allowed_domains"] == ["github.com", "pypi.org", "registry.npmjs.org", "localhost",
                                    "127.0.0.1"]
    assert p["sensitive_paths"] == [".env", ".env.*", "~/.ssh/*", "~/.aws/*", "*.pem", "*.key",
                                    "credentials*"]
    assert p["hold_ttl_seconds"] == 120
