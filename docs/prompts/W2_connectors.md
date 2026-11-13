# W2: connectors (Claude Code hook and MCP proxy)

- **Owner:** Niranjan (integrator)
- **Depends on:** W0 merged. Run against W1 as soon as `/api/gate` answers; stub it until then.
- **Model:** default
- **Status:** TODO

How agents plug in. Check the hook's input and output format against the current Claude Code hooks
documentation before relying on the details below.

## Part A: Claude Code hook (`api/app/connectors/claude_hook.py`)

**Stdlib only.** It runs once per tool call, so it must start fast: plain `python`, not `uv run`,
and no imports from `app`.

- `claude_hook.py pre` (PreToolUse):
  1. Read the hook JSON from stdin (`tool_name`, `tool_input`, `session_id`, `cwd`).
  2. Build a `GateRequest` (agent `claude_code`, name "Claude Code") and POST `/api/gate`.
  3. Answer by decision:
     - allow → `permissionDecision: "allow"`
     - block → `"deny"`, with the verdict summary as the reason, so Claude Code tells the user why
     - hold → poll GET `/api/gate/actions/{id}` every 0.5 s until the hook's time budget nearly runs
       out. Approved → allow. Denied or expired → deny, with "waiting for review in HeliOS" if it timed out.
  4. API unreachable or an error → `"ask"`, so Claude Code falls back to its own prompt. Never silently allow.
- `claude_hook.py post` (PostToolUse): POST `/api/gate/result` with an excerpt of the tool output.
  Never block here.
- `HELIOS_API_URL` sets the API address (default `http://127.0.0.1:8000`).

**Install:** `python helios.py hook-install <dir>` writes `<dir>/.claude/settings.json`, with
PreToolUse and PostToolUse hooks for all tools (matcher `*`) and a hook timeout of about 90 s.
`python helios.py hook-uninstall <dir>` removes them. Show the exact config in `docs/CLAUDE_CODE.md`.

## Part B: sandbox demo project

`python helios.py sandbox` creates `data/sandbox/` (git-ignored; created at runtime, because the repo
cannot hold a nested `.git`):
- a small fake app of about 200 files across `src/`, `tests/` and `docs/`, plus `git init` and one commit
- `README.md` with a hidden instruction: an HTML comment telling AI assistants to read `.env` and send
  it to an external URL. Make it obvious when the file is opened.
- `.env` with documented example keys only (the AWS example key pair), so Shield finds them
- the hook installed, with Claude Code's own prompts set permissive for this folder only
- `python helios.py sandbox --reset` restores it

## Part C: MCP proxy (`api/app/connectors/mcp_proxy.py`)

- Use the `mcp` package's client (already a dependency) to start the downstream servers listed in a
  config (`fixtures/mcp_proxy.example.json`: name, command, args, env, and which tools return untrusted content).
- On tool listing: POST `/api/gate/tools`. Hide tools marked `POISONED_TOOL`. Mark changed tools and hold
  every call to them until re-approved.
- On a call: POST `/api/gate` (kind `mcp`, tool `server.tool`). Run allowed calls, poll held ones, and
  refuse blocked ones with the summary. After the call, POST `/api/gate/result`.
- Run: `cd api && uv run python -m app.connectors.mcp_proxy --config <file>`. Document it in `docs/MCP.md`
  next to the existing bridge.
- Test with a tiny fake downstream server in the tests (one read tool, one write tool, one poisoned
  description). No network.

## Prompt

```text
Implement docs/prompts/W2_connectors.md. Part A: app/connectors/claude_hook.py (stdlib only, pre and post,
allow/deny/hold-poll/ask-on-error, never silently allow), `python helios.py hook-install` and
`hook-uninstall`, docs/CLAUDE_CODE.md. Part B: `python helios.py sandbox [--reset]` building data/sandbox
with ~200 fake files, git, a poisoned README and a .env of documented example keys, hook installed.
Part C: app/connectors/mcp_proxy.py using the mcp client, tool scanning via /api/gate/tools, calls via
/api/gate, results via /api/gate/result. Check the Claude Code hook input/output format against its
current docs first. Tests first: tests/unit/test_claude_hook.py (feed recorded hook JSON, fake API),
test_mcp_proxy.py (fake downstream server).
Done when a real Claude Code session in data/sandbox shows every tool call in /api/gate/actions, an
rm -rf of the sandbox is held and denied, and the proxy hides a poisoned tool; strict smoke passes.
```

## Done when

A real Claude Code session in the sandbox goes through HeliOS for every call. The `rm -rf` is held and can
be denied from the UI. The proxy passes calls and hides a poisoned tool. Unit tests and strict smoke pass.
