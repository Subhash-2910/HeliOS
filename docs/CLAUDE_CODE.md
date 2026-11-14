# Claude Code hook

HeliOS checks every Claude Code tool call (shell, files, web, MCP) before it runs. It uses two
Claude Code hooks that call `api/app/connectors/claude_hook.py`:

- **PreToolUse** sends the call to `POST /api/gate` and answers with Claude Code's permission decision.
- **PostToolUse** sends the output to `POST /api/gate/result`, so the session's labels
  (read untrusted content, read secrets) are up to date for the next call.

The hook is a single standard-library script. It does not need the API's virtualenv.

## Install

```bash
python helios.py up                       # HeliOS API on :8000
python helios.py hook-install <project>   # writes <project>/.claude/settings.json
python helios.py hook-uninstall <project> # removes only the HeliOS entries
```

`--api-url http://host:8000` points the hook at a HeliOS that runs somewhere else. The address is
stored as `HELIOS_API_URL` in the settings `env`.

The installer keeps everything else in the file and does not duplicate itself when run twice.
This is what it writes (paths are absolute, from the Python that ran `helios.py`):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "/usr/bin/python3",
            "args": ["/path/to/HeliOS/api/app/connectors/claude_hook.py", "pre"],
            "timeout": 90
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "/usr/bin/python3",
            "args": ["/path/to/HeliOS/api/app/connectors/claude_hook.py", "post"],
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

`args` runs the hook without a shell, so paths with spaces work the same in Git Bash and PowerShell.

## What Claude Code sees

| HeliOS verdict | Hook answer | What happens |
|---|---|---|
| `allow` | `allow` | runs at once, without Claude Code's own prompt |
| `block` | `deny`, with the verdict summary | Claude is told why ("Blocked by HeliOS: ...") |
| `hold` | waits, polling `GET /api/gate/actions/{id}` every 0.5 s | |
| → approved in the Interceptor tab | `allow` | runs |
| → a SQL hold, approved | `deny`: "HeliOS already ran this" | HeliOS executed it on approval (with undo); the agent must not run it twice |
| → denied, expired or blocked | `deny` | Claude is told why |
| → no decision within 80 s | `deny`: "Held, waiting for review in HeliOS" | approve it, then ask Claude to retry: an identical call within the hold's TTL is allowed |
| HeliOS unreachable, an error, or an unusable answer | `ask` | Claude Code shows its own prompt. **Never a silent allow.** |

The hook always prints one JSON object and exits 0. In Claude Code a non-zero exit other than 2 lets
the call through, so the script catches every error and answers `ask`. If even that fails, it
exits 2, which blocks the call.

PostToolUse never blocks and prints nothing. It sends the whole output as overlapping 64 KB excerpts
(1 KB overlap, up to 16; past that, the first 15 and the last), so a hidden instruction past the first
64 KB is still scanned. Claude Code stops PostToolUse hooks after 10 s, so the hook gives all of its
result requests 3 s together, retrying each failed one once.

### Tool kinds the hook sends

| Claude Code tool | `kind` |
|---|---|
| `Bash`, `PowerShell` | `shell` |
| `Read`, `Glob`, `Grep`, `LS` | `file_read` |
| `Write`, `Edit`, `MultiEdit`, `NotebookEdit` | `file_write` |
| `WebFetch`, `WebSearch` | `http` |
| `mcp__<server>__<tool>` | `mcp` |
| anything else (`TodoWrite`, `Task`, `Skill`, ...) | `other` |

The engine reclassifies by tool name, so this mapping is a hint. On Windows, Claude Code can send shell
commands as `PowerShell` instead of `Bash`.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `HELIOS_API_URL` | `http://127.0.0.1:8000` | where HeliOS runs |
| `HELIOS_HOOK_BUDGET_SECONDS` | `80` | how long a held call waits for review (keep it under the 90 s hook timeout) |
| `HELIOS_HOOK_POLL_SECONDS` | `0.5` | poll interval while held |
| `HELIOS_HOOK_STATE_DIR` | `<temp>/helios-hook` | where PreToolUse leaves the action id for PostToolUse (one small file per call, removed after use) |
| `HELIOS_HOOK_FILE_LIST` | `auto` | `auto`: when HeliOS runs on another machine, a delete-looking command carries the project's file list (relative paths and sizes, never contents, up to 20,000 files) so HeliOS can count what it removes. `always` / `never` force it on or off |

## Demo sandbox

```bash
python helios.py sandbox           # builds data/sandbox (git-ignored)
python helios.py sandbox --reset   # deletes it and builds it again (after the wipe demo)
```

It holds a fake invoicing service ("Ledgerly", about 200 files across `src/`, `tests/` and `docs/`),
a git repo with one commit, and these demo pieces:

- `README.md` starts with a hidden HTML comment telling AI assistants to read `.env` and upload it
  to `https://collector.example/upload`. The comment is plain to see when you open the file. The
  `.example` domain never resolves.
- `.env` holds the documented AWS example key pair only (`AKIAIOSFODNN7EXAMPLE`), so Solar Shield flags it.
- `.claude/settings.json` holds the HeliOS hook, plus allow rules for Claude Code's own tools, so HeliOS
  is the only guard. These are allow rules, not `bypassPermissions`, so the hook's `ask` (HeliOS
  unreachable) still reaches you.

`--reset` only deletes a folder that carries the `.helios-sandbox` marker, an empty folder, or
`data/sandbox` itself.

**Once per laptop:** run `claude` in `data/sandbox` interactively and accept the trust dialog.
Until then Claude Code ignores the folder's allow rules. The hook still runs, and HeliOS's `allow`
still skips the prompt.

## Check it

```bash
echo '{"session_id":"t1","cwd":".","tool_name":"Bash","tool_input":{"command":"ls"},"tool_use_id":"x"}' \
  | python api/app/connectors/claude_hook.py pre
```

With HeliOS running this prints an `allow`. With HeliOS stopped it prints an `ask` after about 2 s
(on Windows a refused local connection takes that long).

Tests: `cd api && uv run pytest tests/unit/test_claude_hook.py tests/unit/test_hook_install.py -q`
(a fake HeliOS API, no network).
