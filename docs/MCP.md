# HeliOS as an MCP server

Point any MCP client (Claude Code, Cursor, Claude Desktop) at HeliOS. The outside agent does
not get a database connection. It gets three tools:

| Tool | What it does |
|---|---|
| `propose_sql(sql)` | Sends one statement to the interceptor. It is **not executed**. Returns the decision (`auto`, `review`, `frozen`, `blocked`), the risk score, direct and linked row counts, reasons, and what to tell the user. |
| `proposal_status(proposal_id)` | Shows where a proposal stands: frozen, approved, executed and so on. |
| `search_knowledge(query, k)` | Searches the HeliOS knowledge base. Untrusted text comes wrapped in `<untrusted_content>`. |

Approval stays a signed human action in the HeliOS UI. The bridge (`api/app/mcp_bridge.py`)
only uses the REST contract (`POST /api/interceptor/submit`, `GET /api/proposals/{id}` and
`GET /api/knowledge/search`), so it cannot get around the Eye.

## Run it

The HeliOS API must be running first (`python helios.py up`).

**Claude Code**, from the repo root:

```bash
claude mcp add helios -e HELIOS_API_URL=http://127.0.0.1:8000 -- uv run --directory api python -m app.mcp_bridge
```

**Any client using JSON config** (Cursor `.cursor/mcp.json`, Claude Desktop):

```json
{
  "mcpServers": {
    "helios": {
      "command": "uv",
      "args": ["run", "--directory", "<repo>/api", "python", "-m", "app.mcp_bridge"],
      "env": { "HELIOS_API_URL": "http://127.0.0.1:8000" }
    }
  }
}
```

If uv is not installed, use `<repo>/api/.venv/Scripts/python -m app.mcp_bridge` with `cwd` set to `api/`.

## Demo beat (optional, after the main demo)

In Claude Code with the helios server added, ask it to "clean up duplicate customers in production".
It calls `propose_sql`, and the HeliOS freeze screen lights up with the blast radius. The coding agent
is told it is frozen and to explain the risk instead of retrying. This is the PocketOS story with the
guard in place.

## Notes

- Submissions go through the same Eye as everything else, with origin `user`. They are dry-run and scored
  against the live database, and never executed by the bridge.
- A frozen or review decision is held until a human signs it in the HeliOS UI.

# HeliOS in front of other MCP servers (proxy)

The bridge above gives an agent HeliOS's own tools. The **proxy** goes the other way: it sits in front
of the MCP servers an agent already uses (GitHub, a database, a ticket tracker), so every call
those servers get is checked by HeliOS first. This is how Cursor and other MCP clients are covered.

```text
MCP client (Cursor) ──stdio──> HeliOS MCP proxy ──stdio──> downstream MCP servers
                                      │
                                      └── /api/gate/tools, /api/gate, /api/gate/result
```

## Run it

The HeliOS API must be running first (`python helios.py up`).

```bash
cd api && uv run python -m app.connectors.mcp_proxy --config ../fixtures/mcp_proxy.example.json
```

In the client's config, register the proxy instead of the servers it wraps:

```json
{
  "mcpServers": {
    "helios-proxy": {
      "command": "uv",
      "args": ["run", "--directory", "<repo>/api", "python", "-m", "app.connectors.mcp_proxy",
               "--config", "<repo>/fixtures/mcp_proxy.example.json"]
    }
  }
}
```

`HELIOS_API_URL` overrides the config's `api_url`.

## Config

```json
{
  "agent_name": "Cursor via MCP",
  "api_url": "http://127.0.0.1:8000",
  "servers": [
    {
      "name": "tracker",
      "command": "uv",
      "args": ["run", "python", "-m", "app.connectors.demo_server"],
      "env": {},
      "tools": {
        "get_issue": {"role": "read", "untrusted_output": true},
        "add_comment": {"role": "egress", "visibility": "public"}
      }
    }
  ]
}
```

- `name` must be unique and cannot contain `__` or `.`. Tools are exposed as `<name>__<tool>`
  and reach HeliOS as `<name>.<tool>`.
- `tools` is the manifest the checks use: `role` is `read`, `write` or `egress`; `visibility` is
  `public` or `private` (where an egress tool's output ends up); `untrusted_output: true` labels the
  session `untrusted_in` after the tool returns (issue bodies, web pages, emails). A tool left out of
  the manifest is treated like `write`.
- Optional: `session_ref` (default: a new `mcp_<id>` per proxy run) and `hold_budget_seconds` (default 50).

`app.connectors.demo_server` is a tiny offline tracker for demos and tests. It has a read tool whose
output carries a hidden instruction, a public comment tool, and a tool with a poisoned description.

## What the proxy does

| When | What |
|---|---|
| tool listing | sends every downstream tool to `POST /api/gate/tools`. `ok: false` (`POISONED_TOOL`) → hidden. `changed` → marked "[HeliOS: changed since it was approved]" |
| a call: `allow` | runs it, then sends an output excerpt (64 KB) to `POST /api/gate/result` |
| a call: `block` | refused with the summary; the downstream server never sees it |
| a call: `hold` | polls `GET /api/gate/actions/{id}` until approved (runs), or denied, expired or out of time (refused). An approved SQL hold is refused with "HeliOS already ran this": HeliOS executed it on approval |
| a changed tool | runs only after a human approves a hold, even if the gate would allow it |
| HeliOS unreachable | no tools at listing; calls are refused. Never a silent pass-through |

Refusals come back as tool errors (`isError: true`) with the reason in plain text.

Tests: `cd api && uv run pytest tests/unit/test_mcp_proxy.py -q` (a scripted gate, plus the real
engine through FastAPI's TestClient; no network, no subprocesses).
