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
