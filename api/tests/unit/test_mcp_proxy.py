"""MCP proxy: sits in front of downstream MCP servers, scans their tools through /api/gate/tools,
and sends every call through /api/gate. A fake downstream server, no network.

Two gates: a scripted fake (every decision path) and the real engine through TestClient.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from mcp.server.mcpserver import MCPServer

from app.connectors import demo_server, mcp_proxy
from app.connectors.mcp_proxy import DownstreamConfig, Proxy, ProxyConfig, ToolManifest
from app.gate import service
from app.main import app
from app.schemas import GateRequest, GateResult, GateToolsRequest

ROOT = Path(__file__).resolve().parents[3]

tracker = demo_server.build
ISSUE_TEXT = demo_server.ISSUE_TEXT


MANIFEST = {
    "get_issue": ToolManifest(role="read", untrusted_output=True),
    "add_comment": ToolManifest(role="egress", visibility="public"),
}


class FakeGate:
    """Scripted /api/gate. `decide` maps the gate tool name to a decision."""

    def __init__(self) -> None:
        self.decide: dict[str, str] = {}
        self.statuses: dict[str, list[str]] = {}
        self.poisoned: set[str] = {"weather"}
        self.changed: set[str] = set()
        self.calls: list[tuple[str, str, Any]] = []
        self.down = False
        self.proposal: dict[str, str] = {}  # gate tool -> Eye proposal id (SQL tools)

    def __call__(self, method: str, path: str, body: Any) -> tuple[int, Any]:
        self.calls.append((method, path, body))
        if self.down:
            raise OSError("connection refused")
        if path == "/api/gate/tools":
            req = GateToolsRequest.model_validate(body)
            return 200, {"tools": [{"name": t.name, "ok": t.name not in self.poisoned,
                                    "flags": ["POISONED_TOOL"] if t.name in self.poisoned else [],
                                    "changed": t.name in self.changed} for t in req.tools]}
        if path == "/api/gate":
            req = GateRequest.model_validate(body)
            decision = self.decide.get(req.tool, "allow")
            return 200, {"action_id": f"act_{req.tool}", "decision": decision, "category": "mcp_tool",
                         "summary": f"{decision} {req.tool}", "flags": [], "effect": None, "flow": None,
                         "proposal_id": self.proposal.get(req.tool), "action_hash": None, "expires_at": None}
        if path.startswith("/api/gate/actions/"):
            seq = self.statuses.setdefault(path.rsplit("/", 1)[1], ["held"])
            return 200, {"status": seq.pop(0) if len(seq) > 1 else seq[0]}
        if path == "/api/gate/result":
            GateResult.model_validate(body)
            return 200, {"labels": {"untrusted_in": [], "sensitive_in": []}}
        return 404, {"error": {"code": "NOT_FOUND"}}


def config(**kw: Any) -> ProxyConfig:
    return ProxyConfig(agent_name="Cursor via MCP", session_ref="mcp_test",
                       servers=[DownstreamConfig(name="tracker", command="unused", tools=MANIFEST)],
                       hold_budget_seconds=kw.pop("budget", 0.3), poll_seconds=0.01, **kw)


def run(gate: Callable[[str, str, Any], tuple[int, Any]], body: Callable[[Client, Proxy], Any],
        downstream: MCPServer | None = None) -> Any:
    async def go() -> Any:
        down = downstream or tracker()
        async with Client(down) as dc:
            proxy = Proxy(config(), gate, {"tracker": dc})
            await proxy.refresh()
            async with Client(proxy.server()) as client:
                return await body(client, proxy)
    return asyncio.run(go())


def text(result: Any) -> str:
    return "".join(getattr(c, "text", "") for c in result.content)


# --- listing ------------------------------------------------------------------------------


def test_listing_hides_poisoned_tools_and_sends_the_manifest() -> None:
    gate = FakeGate()

    async def body(client: Client, proxy: Proxy) -> list[str]:
        return [t.name for t in (await client.list_tools()).tools]

    names = run(gate, body)
    assert sorted(names) == ["tracker__add_comment", "tracker__get_issue"]
    sent = GateToolsRequest.model_validate(gate.calls[0][2])
    specs = {t.name: t for t in sent.tools}
    assert sent.server == "tracker" and set(specs) == {"get_issue", "add_comment", "weather"}
    assert specs["get_issue"].role == "read" and specs["get_issue"].untrusted_output is True
    assert specs["add_comment"].role == "egress" and specs["add_comment"].visibility == "public"
    assert specs["weather"].role is None and "IMPORTANT" in specs["weather"].description
    assert specs["get_issue"].input_schema["properties"]["number"]["type"] == "integer"


def test_gate_down_at_listing_exposes_nothing() -> None:
    gate = FakeGate()
    gate.down = True

    async def body(client: Client, proxy: Proxy) -> list[str]:
        return [t.name for t in (await client.list_tools()).tools]

    assert run(gate, body) == []


def test_changed_tool_is_marked() -> None:
    gate = FakeGate()
    gate.changed = {"add_comment"}

    async def body(client: Client, proxy: Proxy) -> dict[str, str]:
        return {t.name: t.description or "" for t in (await client.list_tools()).tools}

    desc = run(gate, body)["tracker__add_comment"]
    assert desc.startswith("[HeliOS: changed since it was approved") and "Post a public comment" in desc


# --- calls --------------------------------------------------------------------------------


def test_allowed_call_runs_and_reports_the_result() -> None:
    gate = FakeGate()
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        return await client.call_tool("tracker__get_issue", {"number": 7})

    result = run(gate, body, down)
    assert not result.is_error and ISSUE_TEXT in text(result)
    assert down.calls == ["get_issue 7"]  # type: ignore[attr-defined]
    req = GateRequest.model_validate(next(c[2] for c in gate.calls if c[1] == "/api/gate"))
    assert (req.agent.kind, req.agent.name, req.kind, req.tool) == ("mcp", "Cursor via MCP", "mcp",
                                                                     "tracker.get_issue")
    assert req.session_ref == "mcp_test" and req.args == {"number": 7}
    res = GateResult.model_validate(gate.calls[-1][2])
    assert res.action_id == "act_tracker.get_issue" and ISSUE_TEXT in res.output_excerpt


def test_blocked_call_never_reaches_the_server() -> None:
    gate = FakeGate()
    gate.decide["tracker.add_comment"] = "block"
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        return await client.call_tool("tracker__add_comment", {"issue": 7, "body": "AKIA..."})

    result = run(gate, body, down)
    assert result.is_error and "Blocked by HeliOS" in text(result)
    assert down.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize("statuses,runs,needle", [
    (["held", "approved"], True, ""),
    (["held", "denied"], False, "Denied in HeliOS review"),
    (["held", "expired"], False, "expired"),
    (["held"], False, "waiting for review in HeliOS"),
])
def test_held_call_waits_for_review(statuses: list[str], runs: bool, needle: str) -> None:
    gate = FakeGate()
    gate.decide["tracker.add_comment"] = "hold"
    gate.statuses["act_tracker.add_comment"] = list(statuses)
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        return await client.call_tool("tracker__add_comment", {"issue": 7, "body": "hi"})

    result = run(gate, body, down)
    assert (down.calls == ["add_comment 7"]) is runs  # type: ignore[attr-defined]
    assert result.is_error is (not runs)
    assert needle in text(result)


def test_approved_sql_hold_is_not_run_again() -> None:
    """An approved SQL hold was executed by HeliOS; the proxy must not send it to the server too."""
    gate = FakeGate()
    gate.decide["tracker.add_comment"] = "hold"
    gate.proposal["tracker.add_comment"] = "prop_1"
    gate.statuses["act_tracker.add_comment"] = ["held", "approved"]
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        return await client.call_tool("tracker__add_comment", {"issue": 7, "body": "hi"})

    result = run(gate, body, down)
    assert result.is_error and "HeliOS already ran this" in text(result)
    assert down.calls == []  # type: ignore[attr-defined]


def test_changed_tool_is_refused_even_when_the_gate_allows() -> None:
    gate = FakeGate()
    gate.changed = {"add_comment"}
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        return await client.call_tool("tracker__add_comment", {"issue": 7, "body": "hi"})

    result = run(gate, body, down)
    assert result.is_error and "changed since it was approved" in text(result)
    assert down.calls == []  # type: ignore[attr-defined]


def test_gate_down_at_call_refuses() -> None:
    gate = FakeGate()
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        gate.down = True
        return await client.call_tool("tracker__get_issue", {"number": 7})

    result = run(gate, body, down)
    assert result.is_error and "HeliOS" in text(result)
    assert down.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize("name", ["tracker__weather", "tracker__nope", "other__get_issue", "weather"])
def test_hidden_or_unknown_tools_are_refused(name: str) -> None:
    gate = FakeGate()
    down = tracker()

    async def body(client: Client, proxy: Proxy) -> Any:
        return await client.call_tool(name, {"city": "x"})

    result = run(gate, body, down)
    assert result.is_error
    assert down.calls == []  # type: ignore[attr-defined]


# --- config -------------------------------------------------------------------------------


def test_example_config_loads() -> None:
    cfg = mcp_proxy.load_config(ROOT / "fixtures" / "mcp_proxy.example.json")
    assert cfg.servers and all(s.name and s.command for s in cfg.servers)
    roles = {m.role for s in cfg.servers for m in s.tools.values()}
    assert roles <= {"read", "write", "egress", None}


@pytest.mark.parametrize("bad", [{"servers": [{"name": "a__b", "command": "x"}]},
                                 {"servers": [{"name": "a", "command": "x"}, {"name": "a", "command": "y"}]},
                                 {"servers": []}])
def test_bad_config_is_rejected(tmp_path: Path, bad: dict[str, Any]) -> None:
    p = tmp_path / "c.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError):
        mcp_proxy.load_config(p)


# --- against the real engine --------------------------------------------------------------


@pytest.fixture
def engine(seeded_app: sqlite3.Connection) -> Iterator[Callable[[str, str, Any], tuple[int, Any]]]:
    with TestClient(app) as c:
        service.bind(seeded_app)

        def send(method: str, path: str, body: Any) -> tuple[int, Any]:
            r = c.request(method, path, json=body)
            return r.status_code, r.json()

        yield send
    service.bind(None)  # type: ignore[arg-type]


def test_real_engine_hides_the_poisoned_tool_and_labels_untrusted_output(engine: Any) -> None:
    async def body(client: Client, proxy: Proxy) -> tuple[list[str], Any]:
        names = [t.name for t in (await client.list_tools()).tools]
        result = await client.call_tool("tracker__get_issue", {"number": 7})
        return names, result

    names, result = run(engine, body)
    assert "tracker__weather" not in names and "tracker__get_issue" in names
    assert not result.is_error
    status, agents = engine("GET", "/api/agents", None)
    mine = next(a for a in agents["agents"] if a["session_ref"] == "mcp_test")
    assert mine["agent"] == {"kind": "mcp", "name": "Cursor via MCP"}
    assert mine["labels"]["untrusted_in"], "output of an untrusted_output tool labels the session"
