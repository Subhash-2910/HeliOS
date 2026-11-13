"""MCP proxy: put HeliOS in front of any MCP server, for Cursor and other MCP clients.

    cd api && uv run python -m app.connectors.mcp_proxy --config ../fixtures/mcp_proxy.example.json

The proxy starts the downstream servers listed in the config and serves their tools over stdio,
named `<server>__<tool>`. It talks to HeliOS over its REST contract only (contracts/api.md, "Gate").

- At listing: every downstream tool goes to POST /api/gate/tools with its manifest entry (role,
  visibility, untrusted_output). Tools that come back `ok: false` (POISONED_TOOL) are hidden.
  Tools that come back `changed` are marked, and their calls run only after a human approves a hold.
- On a call: POST /api/gate (kind "mcp", tool "<server>.<tool>"). Allow runs it, block refuses it
  with the summary, hold polls the action until approved, denied, expired or out of time.
- After a call: POST /api/gate/result with an excerpt of the output.
- HeliOS unreachable: no tools at listing, and calls are refused. Never a silent pass-through.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping
from contextlib import AsyncExitStack
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal

import anyio
import mcp_types as types
from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.server import Server
from mcp.server.stdio import stdio_server

from app.schemas import GateToolCheck, GateToolsResponse, GateVerdict, McpToolSpec

SEP = "__"
MAX_EXCERPT_BYTES = 64 * 1024
CHANGED_NOTE = "[HeliOS: changed since it was approved; every call waits for review] "

# (method, path, json body or None) -> (status, parsed JSON). Raises OSError when HeliOS is down.
GateTransport = Callable[[str, str, Any], tuple[int, Any]]


@dataclass(frozen=True)
class ToolManifest:
    role: Literal["read", "write", "egress"] | None = None
    visibility: Literal["public", "private"] | None = None
    untrusted_output: bool = False


@dataclass(frozen=True)
class DownstreamConfig:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] | None = None
    cwd: str | None = None
    tools: Mapping[str, ToolManifest] = field(default_factory=dict)


@dataclass(frozen=True)
class ProxyConfig:
    servers: list[DownstreamConfig]
    agent_name: str = "MCP client via HeliOS"
    session_ref: str = field(default_factory=lambda: f"mcp_{uuid.uuid4().hex[:12]}")
    api_url: str = "http://127.0.0.1:8000"
    hold_budget_seconds: float = 50.0  # under most MCP clients' request timeout
    poll_seconds: float = 0.5


def load_config(path: Path) -> ProxyConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    servers = []
    for s in raw.get("servers", []):
        name = s["name"]
        if not name or SEP in name or "." in name:
            raise ValueError(f"server name {name!r} must be non-empty without '{SEP}' or '.'")
        tools = {t: ToolManifest(role=m.get("role"), visibility=m.get("visibility"),
                                 untrusted_output=bool(m.get("untrusted_output", False)))
                 for t, m in (s.get("tools") or {}).items()}
        servers.append(DownstreamConfig(name=name, command=s["command"], args=list(s.get("args", [])),
                                        env=s.get("env"), cwd=s.get("cwd"), tools=tools))
    if not servers:
        raise ValueError("config lists no servers")
    if len({s.name for s in servers}) != len(servers):
        raise ValueError("server names must be unique")
    extra = {k: raw[k] for k in ("agent_name", "session_ref", "api_url", "hold_budget_seconds") if k in raw}
    return ProxyConfig(servers=servers, **extra)


def http_gate(base_url: str, timeout: float = 15.0) -> GateTransport:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = base_url.rstrip("/")

    def send(method: str, path: str, body: Any) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with opener.open(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode("utf-8"))
            except ValueError:
                return e.code, None
        except (urllib.error.URLError, ValueError) as e:
            raise OSError(str(e)) from e

    return send


@dataclass
class ExposedTool:
    server: str
    tool: types.Tool
    check: GateToolCheck

    @property
    def gate_name(self) -> str:
        return f"{self.server}.{self.tool.name}"


def _refusal(message: str) -> types.CallToolResult:
    return types.CallToolResult(content=[types.TextContent(text=message)], is_error=True)


def excerpt(result: types.CallToolResult) -> str:
    parts = [c.text for c in result.content if isinstance(c, types.TextContent)]
    if result.structured_content is not None:
        parts.append(json.dumps(result.structured_content, ensure_ascii=False))
    raw = "\n".join(parts).encode("utf-8")
    return raw[:MAX_EXCERPT_BYTES].decode("utf-8", errors="ignore")


class Proxy:
    def __init__(self, config: ProxyConfig, gate: GateTransport, downstream: Mapping[str, Client]) -> None:
        self.config = config
        self._gate = gate
        self._downstream = dict(downstream)
        self._manifests = {s.name: s.tools for s in config.servers}
        self.tools: dict[str, ExposedTool] = {}

    async def _send(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        return await anyio.to_thread.run_sync(self._gate, method, path, body)

    # --- listing --------------------------------------------------------------------------

    async def refresh(self) -> None:
        """Scan every downstream tool through HeliOS. If HeliOS cannot answer, expose nothing."""
        exposed: dict[str, ExposedTool] = {}
        for name, client in self._downstream.items():
            listed = (await client.list_tools()).tools
            manifest = self._manifests.get(name, {})
            specs = [McpToolSpec(name=t.name, description=t.description or "", input_schema=dict(t.input_schema),
                                 role=manifest.get(t.name, ToolManifest()).role,
                                 visibility=manifest.get(t.name, ToolManifest()).visibility,
                                 untrusted_output=manifest.get(t.name, ToolManifest()).untrusted_output)
                     for t in listed]
            try:
                status, body = await self._send("POST", "/api/gate/tools",
                                                {"server": name, "tools": [s.model_dump() for s in specs]})
                checks = {c.name: c for c in GateToolsResponse.model_validate(body).tools} if status == 200 else {}
            except (OSError, ValueError) as e:
                print(f"[helios-mcp-proxy] HeliOS did not scan {name}'s tools ({e}); hiding them",
                      file=sys.stderr)
                checks = {}
            for t in listed:
                check = checks.get(t.name)
                if check is None or not check.ok:
                    continue  # unscanned or poisoned: hidden
                exposed[f"{name}{SEP}{t.name}"] = ExposedTool(server=name, tool=t, check=check)
        self.tools = exposed

    def _listing(self) -> list[types.Tool]:
        out = []
        for public, e in self.tools.items():
            desc = (CHANGED_NOTE if e.check.changed else "") + (e.tool.description or "")
            out.append(e.tool.model_copy(update={"name": public, "description": desc}))
        return out

    # --- calls ----------------------------------------------------------------------------

    async def _verdict(self, e: ExposedTool, args: dict[str, Any]) -> GateVerdict | str:
        request = {"agent": {"kind": "mcp", "name": self.config.agent_name},
                   "session_ref": self.config.session_ref, "tool": e.gate_name, "kind": "mcp",
                   "args": args, "cwd": None}
        try:
            status, body = await self._send("POST", "/api/gate", request)
            if status != 200:
                return f"HeliOS could not check this call (HTTP {status}), so it was not run."
            return GateVerdict.model_validate(body)
        except (OSError, ValueError):
            return "HeliOS is unreachable, so this call was not run."

    async def _wait(self, v: GateVerdict) -> str | None:
        """None when approved; otherwise the refusal message."""
        deadline = time.monotonic() + self.config.hold_budget_seconds
        while (remaining := deadline - time.monotonic()) > 0:
            await anyio.sleep(min(self.config.poll_seconds, remaining))
            try:
                _, body = await self._send("GET", f"/api/gate/actions/{v.action_id}")
                status = body.get("status") if isinstance(body, dict) else None
            except OSError:
                continue
            if status == "approved" and v.proposal_id:
                # HeliOS executed the approved SQL itself; sending it on would run it twice.
                return (f"Approved in HeliOS, and HeliOS already ran this: {v.summary}. It is done; "
                        "do not run it again. Undo is in the HeliOS Audit screen.")
            if status == "approved":
                return None
            if status == "denied":
                return f"Denied in HeliOS review: {v.summary}"
            if status == "expired":
                return f"The HeliOS review expired: {v.summary}"
            if status == "blocked":
                return f"Blocked by HeliOS: {v.summary}"
        return (f"Held, waiting for review in HeliOS: {v.summary}. Ask the user to approve it in the "
                "HeliOS Interceptor tab, then try again.")

    async def call(self, name: str, args: dict[str, Any]) -> types.CallToolResult:
        e = self.tools.get(name)
        if e is None:
            return _refusal(f"HeliOS: no tool named {name!r} (it may be hidden as unsafe).")
        v = await self._verdict(e, args)
        if isinstance(v, str):
            return _refusal(v)
        if v.decision == "block":
            return _refusal(f"Blocked by HeliOS: {v.summary}")
        if v.decision == "hold":
            refused = await self._wait(v)
            if refused:
                return _refusal(refused)
        elif e.check.changed:
            return _refusal(f"HeliOS: {e.gate_name} changed since it was approved; it runs only after a "
                            "human approves the call in HeliOS.")
        result = await self._downstream[e.server].call_tool(e.tool.name, args)
        try:
            await self._send("POST", "/api/gate/result", {"action_id": v.action_id,
                                                          "session_ref": self.config.session_ref,
                                                          "tool": e.gate_name, "output_excerpt": excerpt(result)})
        except OSError:
            pass
        return result

    # --- the server the MCP client talks to ------------------------------------------------

    def server(self) -> Server[Any]:
        async def list_tools(ctx: Any, params: types.PaginatedRequestParams | None) -> types.ListToolsResult:
            return types.ListToolsResult(tools=self._listing())

        async def call_tool(ctx: Any, params: types.CallToolRequestParams) -> types.CallToolResult:
            return await self.call(params.name, dict(params.arguments or {}))

        def schema(name: str) -> Mapping[str, Any] | None:
            e = self.tools.get(name)
            return None if e is None else e.tool.input_schema

        return Server("helios-mcp-proxy", title="HeliOS MCP proxy",
                      instructions="Every tool call is checked by HeliOS first. A refused call says why; "
                                   "do not retry it with variations.",
                      get_tool_input_schema=schema, on_list_tools=list_tools, on_call_tool=call_tool)


async def serve(config: ProxyConfig, gate: GateTransport | None = None) -> None:
    async with AsyncExitStack() as stack:
        clients = {}
        for s in config.servers:
            params = StdioServerParameters(command=s.command, args=s.args, env=s.env, cwd=s.cwd)
            clients[s.name] = await stack.enter_async_context(Client(params))
        proxy = Proxy(config, gate or http_gate(config.api_url), clients)
        await proxy.refresh()
        print(f"[helios-mcp-proxy] serving {len(proxy.tools)} tools as session {config.session_ref}",
              file=sys.stderr)
        server = proxy.server()
        async with stdio_server() as (read, write):
            await server.run(read, write, server.create_initialization_options())


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.connectors.mcp_proxy")
    ap.add_argument("--config", required=True, type=Path)
    args = ap.parse_args(argv)
    config = load_config(args.config)
    if os.environ.get("HELIOS_API_URL"):
        config = replace(config, api_url=os.environ["HELIOS_API_URL"])
    anyio.run(serve, config)


if __name__ == "__main__":
    main()
