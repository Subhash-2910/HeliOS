"""Custom rules and the editable gate policy (contracts/api.md, "Gate": /api/gate/rules*, /api/gate/policy)."""

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import schemas as S
from app.gate import custom_rules, service
from app.main import app

AGENT = {"kind": "claude_code", "name": "Claude Code"}


@pytest.fixture
def client(seeded_app: sqlite3.Connection) -> Iterator[TestClient]:
    with TestClient(app) as c:
        service.bind(seeded_app)
        yield c
    service.bind(None)  # type: ignore[arg-type]


def spec(**over: Any) -> dict[str, Any]:
    base = {"name": "No deletes in k8s", "target": "command", "pattern": "kubectl delete *",
            "decision": "hold", "reason": "Cluster changes go through CI"}
    return {**base, **over}


def gate(client: TestClient, session: str, tool: str, kind: str, **args: Any) -> S.GateVerdict:
    r = client.post("/api/gate", json={"agent": AGENT, "session_ref": session, "tool": tool, "kind": kind,
                                       "args": args, "cwd": "/tmp/proj"})
    assert r.status_code == 200, r.text
    return S.GateVerdict.model_validate(r.json())


def add(client: TestClient, **over: Any) -> S.CustomRule:
    r = client.post("/api/gate/rules", json=spec(**over))
    assert r.status_code == 201, r.text
    return S.CustomRule.model_validate(r.json())


def events(conn: sqlite3.Connection, event: str) -> list[dict[str, Any]]:
    return [json.loads(r["payload"]) for r in conn.execute("SELECT payload FROM audit_log WHERE event = ?", (event,))]


# ---------------------------------------------------------------- validation and CRUD

@pytest.mark.parametrize(("over", "field"), [
    ({"name": ""}, "name"), ({"name": "x" * 81}, "name"), ({"pattern": ""}, "pattern"),
    ({"pattern": "   "}, "pattern"), ({"pattern": "a" * 301}, "pattern"), ({"reason": ""}, "reason"),
    ({"reason": "r" * 301}, "reason"),
])
def test_create_validation_names_the_field(client, over, field):
    r = client.post("/api/gate/rules", json=spec(**over))
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION" and err["details"]["field"] == field


def test_create_rejects_allow_decision(client):
    r = client.post("/api/gate/rules", json=spec(decision="allow"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION"


def test_crud_routes_and_audit(client, seeded_app):
    rule = add(client)
    assert rule.id.startswith("rule_") and rule.source == "form" and rule.enabled and rule.created_at
    second = add(client, name="Second")
    listed = S.CustomRuleListResponse.model_validate(client.get("/api/gate/rules").json()).rules
    assert [r.id for r in listed] == [rule.id, second.id]

    r = client.patch(f"/api/gate/rules/{rule.id}", json={"enabled": False})
    assert r.status_code == 200 and S.CustomRule.model_validate(r.json()).enabled is False
    assert client.patch("/api/gate/rules/rule_nope", json={"enabled": True}).json()["error"]["code"] == "NOT_FOUND"

    assert client.delete(f"/api/gate/rules/{rule.id}").status_code == 204
    r = client.delete(f"/api/gate/rules/{rule.id}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"
    assert [r.id for r in S.CustomRuleListResponse.model_validate(client.get("/api/gate/rules").json()).rules] \
        == [second.id]

    assert len(events(seeded_app, "rule.created")) == 2
    assert events(seeded_app, "rule.updated")[0]["enabled"] is False
    assert len(events(seeded_app, "rule.deleted")) == 1


# ---------------------------------------------------------------- import

def test_import_json_list_and_yaml_object(client):
    content = json.dumps([spec(), spec(name="B", target="tool", pattern="mcp__github__*")])
    r = client.post("/api/gate/rules/import", json={"format": "json", "content": content})
    assert r.status_code == 200, r.text
    imported = S.CustomRuleImportResponse.model_validate(r.json()).imported
    assert [i.name for i in imported] == ["No deletes in k8s", "B"]
    assert all(i.source == "file" for i in imported)

    yaml_text = """
rules:
  - name: Prod infra
    target: path
    pattern: "infra/prod/**"
    decision: hold
    reason: Prod infra is reviewed
  - name: Internal hosts
    target: domain
    pattern: "*.internal.example"
    decision: block
    reason: Internal hosts stay internal
    enabled: false
"""
    r = client.post("/api/gate/rules/import", json={"format": "yaml", "content": yaml_text})
    assert r.status_code == 200, r.text
    got = S.CustomRuleImportResponse.model_validate(r.json()).imported
    assert [g.target for g in got] == ["path", "domain"] and got[1].enabled is False
    assert len(client.get("/api/gate/rules").json()["rules"]) == 4


def test_import_is_all_or_nothing(client):
    content = json.dumps([spec(), spec(name=""), spec(decision="allow")])
    r = client.post("/api/gate/rules/import", json={"format": "json", "content": content})
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION"
    assert [(e["index"], e["field"]) for e in err["details"]["errors"]] == [(1, "name"), (2, "decision")]
    assert client.get("/api/gate/rules").json()["rules"] == []


@pytest.mark.parametrize(("fmt", "content"), [("json", "{not json"), ("yaml", "a: [b"), ("json", '"text"'),
                                              ("json", '{"other": []}')])
def test_import_rejects_unreadable_files(client, fmt, content):
    r = client.post("/api/gate/rules/import", json={"format": fmt, "content": content})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION"


def test_import_replace_deletes_only_file_rules(client):
    form = add(client, name="From the form")
    client.post("/api/gate/rules/import", json={"format": "json", "content": json.dumps([spec(name="Old file")])})
    r = client.post("/api/gate/rules/import",
                    json={"format": "json", "content": json.dumps({"rules": [spec(name="New file")]}), "replace": True})
    assert r.status_code == 200
    names = [x["name"] for x in client.get("/api/gate/rules").json()["rules"]]
    assert names == [form.name, "New file"]


# ---------------------------------------------------------------- matching in the engine

def test_command_rule_matches_each_simple_command(client):
    add(client, pattern="git push --force*", decision="block", reason="No force pushes")
    v = gate(client, "cc_c", "Bash", "shell", command="git status && git push --force origin main")
    assert v.decision == "block" and "CUSTOM_RULE" in v.flags
    assert v.summary == "No force pushes (your rule: No deletes in k8s)"
    assert gate(client, "cc_c", "Bash", "shell", command="git status").decision == "allow"


def test_kubectl_delete_rule_holds(client):
    add(client)
    v = gate(client, "cc_k", "Bash", "shell", command="kubectl delete pod web-1")
    assert v.decision == "hold" and "CUSTOM_RULE" in v.flags
    assert v.summary == "Cluster changes go through CI (your rule: No deletes in k8s)"
    assert v.action_hash and v.expires_at


def test_path_rule_on_write_holds(client):
    add(client, name="Prod infra", target="path", pattern="infra/prod/**", reason="Prod infra is reviewed")
    v = gate(client, "cc_p", "Write", "file_write", file_path="/tmp/proj/infra/prod/main.tf", content="x")
    assert v.decision == "hold" and "CUSTOM_RULE" in v.flags
    assert v.summary == "Prod infra is reviewed (your rule: Prod infra)"
    assert gate(client, "cc_p", "Write", "file_write", file_path="/tmp/proj/infra/dev/main.tf",
                content="x").decision == "allow"


def test_path_rule_matches_absolute_path(client):
    add(client, name="Abs", target="path", pattern="/srv/*", reason="Server files")
    v = gate(client, "cc_pa", "Read", "file_read", file_path="/srv/app.conf")
    assert v.decision == "hold" and "CUSTOM_RULE" in v.flags


def test_domain_rule_on_webfetch_blocks(client):
    add(client, name="Internal", target="domain", pattern="*.internal.example", decision="block",
        reason="Internal hosts stay internal")
    v = gate(client, "cc_d", "WebFetch", "http", url="https://API.internal.example/x", prompt="read")
    assert v.decision == "block" and "CUSTOM_RULE" in v.flags
    assert v.summary == "Internal hosts stay internal (your rule: Internal)"
    assert v.action_hash is None


def test_tool_rule_holds_case_insensitively(client):
    add(client, name="GitHub", target="tool", pattern="MCP__github__*", reason="GitHub writes need a person")
    v = gate(client, "cc_t", "mcp__github__list_issues", "mcp", repo="org/repo")
    assert v.decision == "hold" and "CUSTOM_RULE" in v.flags


def test_disabled_rule_is_ignored(client):
    rule = add(client, target="tool", pattern="Read")
    client.patch(f"/api/gate/rules/{rule.id}", json={"enabled": False})
    v = gate(client, "cc_off", "Read", "file_read", file_path="/tmp/proj/a.py")
    assert v.decision == "allow" and "CUSTOM_RULE" not in v.flags


def test_custom_rule_cannot_loosen_a_block(client):
    add(client, name="Soft", pattern="rm *", reason="Deletes are looked at")
    v = gate(client, "cc_rm", "Bash", "shell", command="rm -rf ~")
    assert v.decision == "block" and "CUSTOM_RULE" in v.flags
    assert "your rule" not in v.summary


def test_blocked_by_custom_rule_cannot_be_approved(client):
    add(client, target="tool", pattern="Read", decision="block", reason="No reads")
    v = gate(client, "cc_b", "Read", "file_read", file_path="/tmp/proj/a.py")
    assert v.decision == "block"
    r = client.post(f"/api/gate/actions/{v.action_id}/approve",
                    json={"proposal_id": v.action_id, "action_hash": "x", "key_id": "k", "signature": "s"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "NOT_PENDING"


def test_matching_is_a_pure_function():
    rule = S.CustomRule(id="rule_1", name="n", target="path", pattern="infra/prod/**", decision="hold",
                        reason="r", source="form", created_at="2026-11-14T00:00:00Z")
    req = S.GateRequest(agent=S.GateAgent(**AGENT), session_ref="s", tool="Edit", kind="file_write",
                        args={"file_path": "infra/prod/a/b.tf"}, cwd="/tmp/proj")
    assert custom_rules.matching([rule], req, None, Path("/tmp/proj")) == [rule]
    off = rule.model_copy(update={"enabled": False})
    assert custom_rules.matching([off], req, None, Path("/tmp/proj")) == []


# ---------------------------------------------------------------- gate policy

def test_policy_get_and_patch(client, seeded_app):
    p = S.GatePolicy.model_validate(client.get("/api/gate/policy").json())
    assert "github.com" in p.allowed_domains and p.mass_delete_files >= 1
    r = client.patch("/api/gate/policy", json={"hold_ttl_seconds": 300, "protected_paths": [".git", "secrets/"]})
    assert r.status_code == 200
    got = S.GatePolicy.model_validate(r.json())
    assert got.hold_ttl_seconds == 300 and got.protected_paths == [".git", "secrets/"]
    assert got.allowed_domains == p.allowed_domains
    assert S.GatePolicy.model_validate(client.get("/api/gate/policy").json()) == got
    changed = events(seeded_app, "gate.policy_changed")
    assert len(changed) == 1 and sorted(changed[0]["keys"]) == ["hold_ttl_seconds", "protected_paths"]


@pytest.mark.parametrize(("body", "field"), [
    ({"allowed_domains": ["a.example", ""]}, "allowed_domains"),
    ({"allowed_domains": ["a.example", "a.example"]}, "allowed_domains"),
    ({"sensitive_paths": ["  "]}, "sensitive_paths"),
    ({"mass_delete_files": 0}, "mass_delete_files"),
    ({"mass_delete_files": 100001}, "mass_delete_files"),
    ({"hold_ttl_seconds": 29}, "hold_ttl_seconds"),
    ({"hold_ttl_seconds": 3601}, "hold_ttl_seconds"),
    ({"protected_paths": None}, "protected_paths"),
])
def test_policy_validation(client, body, field):
    r = client.patch("/api/gate/policy", json=body)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION" and err["details"]["field"] == field


def test_allowed_domain_changes_unknown_domain_hold(client):
    s = "cc_dom"
    v = gate(client, s, "WebFetch", "http", url="https://github.com/org/repo", prompt="read")
    client.post("/api/gate/result", json={"action_id": v.action_id, "session_ref": s, "tool": "WebFetch",
                                          "output_excerpt": "a page"})
    v2 = gate(client, s, "WebFetch", "http", url="https://docs.partner.example/x", prompt="read")
    assert v2.decision == "hold" and "UNKNOWN_DOMAIN" in v2.flags
    domains = client.get("/api/gate/policy").json()["allowed_domains"]
    client.patch("/api/gate/policy", json={"allowed_domains": [*domains, "partner.example"]})
    v3 = gate(client, s, "WebFetch", "http", url="https://docs.partner.example/y", prompt="read")
    assert "UNKNOWN_DOMAIN" not in v3.flags and v3.decision == "allow"


def test_mass_delete_limit_changes_the_outcome(client, tmp_path):
    proj = tmp_path / "proj"
    (proj / "reports").mkdir(parents=True)
    for i in range(5):
        (proj / "reports" / f"f{i}.txt").write_text("x")

    def rm() -> S.GateVerdict:
        r = client.post("/api/gate", json={"agent": AGENT, "session_ref": "cc_md", "tool": "Bash", "kind": "shell",
                                           "args": {"command": "rm -rf reports/*"}, "cwd": str(proj)})
        return S.GateVerdict.model_validate(r.json())

    first = rm()
    assert "MASS_DELETE" not in first.flags
    client.patch("/api/gate/policy", json={"mass_delete_files": 3})
    second = rm()
    assert second.decision == "hold" and "MASS_DELETE" in second.flags
