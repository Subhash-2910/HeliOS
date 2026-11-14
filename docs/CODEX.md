# Codex hook

HeliOS checks every Codex tool call (shell commands, file edits, MCP tools) before it runs, the same
way it checks Claude Code. It uses two Codex hooks that call `api/app/connectors/codex_hook.py`:

- **PreToolUse** sends the call to `POST /api/gate`. Allowed calls run; held calls wait for you in the
  Interceptor tab; blocked calls are stopped with the reason.
- **PostToolUse** sends the output to `POST /api/gate/result`, so the session's labels (read untrusted
  content, read secrets) are up to date for the next call.

The hook is standard library only and shares its HTTP and review code with the Claude Code hook.

## Install

```bash
python helios.py up                        # HeliOS API on :8000
python helios.py codex-install <project>   # writes <project>/.codex/hooks.json
python helios.py codex-uninstall <project> # removes only the HeliOS entries
```

`--api-url http://host:8000` points the hook at a HeliOS that runs somewhere else; it is written into the
hook command. The installer keeps everything else in the file, does not duplicate itself, and then:

- runs the installed command once, the way Codex will, and checks HeliOS answers (it sends nothing
  through the gate, so it leaves no entry in HeliOS);
- warns when `~/.codex/config.toml` does not mark the project trusted. Codex ignores a project's
  `.codex/hooks.json` until the project is trusted.

**Once per project:** in Codex, run `/hooks` and trust the two HeliOS hooks. Codex does not run hooks
nobody reviewed. Run it again after `codex-install` changes the command (for example a new `--api-url`).

## What Codex sees

| HeliOS verdict | Hook answer | What happens |
|---|---|---|
| `allow` | nothing (exit 0) | Codex runs it as usual |
| `block` | `deny`, with the verdict summary | Codex is told why ("Blocked by HeliOS: ...") |
| `hold` | waits, polling `GET /api/gate/actions/{id}` every 0.5 s | |
| → approved in the Interceptor tab | nothing | runs |
| → a SQL hold, approved | `deny`: "HeliOS already ran this" | HeliOS executed it on approval (with undo) |
| → denied, expired or blocked | `deny` | Codex is told why |
| → no decision within 80 s | `deny`: "Held, waiting for review in HeliOS" | approve it, then ask Codex to retry: an identical call within the hold's TTL is allowed |
| HeliOS unreachable, an error, or an unusable answer | `deny` | **fails closed** |

Differences from the Claude Code hook, and why:

- **No "ask".** Codex treats an `ask` answer as a failed hook and runs the call, so every failure is a
  `deny`. If the hook itself crashes, it exits 2, which Codex also treats as a block.
- **No explicit "allow".** In Codex `allow` means rewriting the call's input; HeliOS never rewrites, so
  an allowed call gets no output.
- **File edits are one `apply_patch` call.** The hook reads the patch and sends one gate request per
  file: `Write` for an added file, `Edit` for a changed file, a `file_delete` for a deleted file, and
  both for a move. Protected paths, secret files, custom path rules and delete previews all apply. If
  any file is blocked the whole patch is denied; held files each wait for review. A patch the hook cannot
  read is sent as `apply_patch` and HeliOS holds it.
- **Shell commands arrive as `Bash`, even on Windows.** There they are PowerShell, so the hook sends them
  as `PowerShell` and backslash paths are read correctly. `HELIOS_CODEX_SHELL=Bash|PowerShell` overrides.

### Tool mapping

| Codex tool | Sent to HeliOS as |
|---|---|
| `Bash` (shell, unified exec: `command` or `cmd`, run in `workdir` when given) | `PowerShell` on Windows, else `Bash` (`shell`) |
| `exec` with JavaScript (code mode) | not sent: Codex hooks each nested call (`tools.exec_command(...)` and so on) on its own |
| `apply_patch` | `Write` / `Edit` / `file_delete`, one per file |
| `write_stdin` with text | the text as a shell command |
| `write_stdin` with no text (polling a running command) | not sent (no input goes anywhere); its output is still reported |
| `view_image` | `Read` of the image path |
| `mcp__<server>__<tool>` | `mcp` |
| `update_plan`, `request_user_input`, `spawn_agent`, `send_input`, `wait`, `close_agent` | `other` (the engine allows them) |
| anything else | `other`; the engine holds tools it does not know (`TOO_COMPLEX`) |

Codex's hosted tools (its web search) do not go through hooks, so HeliOS does not see them.

## Settings

Same variables as the Claude Code hook (`HELIOS_API_URL`, `HELIOS_HOOK_BUDGET_SECONDS`,
`HELIOS_HOOK_POLL_SECONDS`, `HELIOS_HOOK_STATE_DIR`), plus `HELIOS_CODEX_SHELL`. The hook timeout is
90 s, above the 80 s review budget.

## Check it

```bash
echo '{"session_id":"t1","cwd":".","tool_name":"Bash","tool_input":{"command":"ls"},"tool_use_id":"x"}' \
  | python api/app/connectors/codex_hook.py pre --api-url http://127.0.0.1:9
```

With nothing listening there, this prints a `deny` ("HeliOS could not check this call"). Pointed at a
running HeliOS, an allowed call prints nothing. Note that a real `/api/gate` call is logged in HeliOS.

Tests: `cd api && uv run pytest tests/unit/test_codex_hook.py -q` (a fake HeliOS API, no network).
The unit tests never touch `data/helios.sqlite`: `tests/conftest.py` points the app store at a temp folder.
