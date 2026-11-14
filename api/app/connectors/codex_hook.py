"""Codex hook: sends every Codex tool call through HeliOS before it runs.

    python codex_hook.py pre  [--api-url URL]   # PreToolUse: ask /api/gate, deny or stay silent
    python codex_hook.py post [--api-url URL]   # PostToolUse: report the output to /api/gate/result

Standard library only, and no imports from `app` when run as a script: it starts once per tool
call, as a plain `python` process. `python helios.py codex-install <dir>` registers it (docs/CODEX.md).

How Codex differs from Claude Code, and what this hook does about it:
- Codex has no "ask" answer: it marks the hook as failed and runs the call. So every failure here
  (HeliOS unreachable, a bad answer, bad input, a bug) answers "deny". Never a silent allow.
  If even that fails, the process exits 2, which also blocks the call.
- An allowed call prints nothing and exits 0; Codex then runs it as usual. (Codex's "allow" answer
  means rewriting the call, which HeliOS never does.)
- File edits arrive as one `apply_patch` call holding the patch text. The hook reads the files out of
  the patch and sends one gate request per file (Write, Edit or delete), so protected paths, secret
  files, custom path rules and delete previews all apply. A patch it cannot read is sent as-is, and
  HeliOS holds it for a person.
- Shell commands arrive as `Bash` even on Windows, where they are PowerShell. On Windows the hook
  sends them as `PowerShell`, so backslash paths are read correctly (HELIOS_CODEX_SHELL overrides).

Environment (the same names as the Claude Code hook):
    HELIOS_API_URL               default http://127.0.0.1:8000 (--api-url wins)
    HELIOS_HOOK_BUDGET_SECONDS   how long a held call waits for review (default 80, under the hook timeout)
    HELIOS_HOOK_POLL_SECONDS     poll interval while held (default 0.5)
    HELIOS_HOOK_STATE_DIR        where pre leaves the action id for post (default: temp dir)
    HELIOS_CODEX_SHELL           Bash | PowerShell: the shell Codex commands are written for
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Mapping
from typing import Any, TextIO

try:  # imported as a package (tests, the API)
    from app.connectors import claude_hook as base
except ImportError:  # run as a script: claude_hook.py sits next to this file
    import claude_hook as base  # type: ignore[no-redef]

AGENT = {"kind": "codex", "name": "Codex"}

# The docs name the edit tool apply_patch; its matcher also answers to Edit and Write.
_PATCH_TOOLS = {"apply_patch", "Edit", "Write"}
# Shell runs: "Bash" per the docs (unified exec included); the raw names in case a build sends them.
_SHELL_TOOLS = {"Bash", "exec_command", "shell", "local_shell"}
# Code mode: the model sends JavaScript to `exec`, which calls tools (tools.exec_command(...)) in an
# isolate with no other way out. Codex runs hooks for those nested calls ("Tool calls from code mode").
_CODE_MODE = {"exec"}
_HEADER = re.compile(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+?)\s*$")


class HookInputError(ValueError):
    pass


# --- requests -----------------------------------------------------------------------------


def shell_tool(env: Mapping[str, str]) -> str:
    chosen = env.get("HELIOS_CODEX_SHELL", "")
    if chosen in ("Bash", "PowerShell"):
        return chosen
    return "PowerShell" if os.name == "nt" else "Bash"


def _command_text(value: Any) -> str | None:
    """Codex sends `command` as a string; older builds sent an argv list."""
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        return subprocess.list2cmdline(value) if os.name == "nt" else " ".join(
            v if v and not re.search(r"[\s'\"\\$`]", v) else "'" + v.replace("'", "'\\''") + "'" for v in value)
    return None


def _patch_text(args: Mapping[str, Any]) -> str | None:
    for key in ("command", "input", "patch"):
        text = _command_text(args.get(key))
        if text and "*** " in text:
            return text
    return None


def parse_patch(text: str) -> list[dict[str, Any]]:
    """Codex's patch format as file operations, in order:
    {"op": "add" | "update" | "delete", "path", "added", "removed", "move_to"}."""
    ops: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in text.splitlines():
        m = _HEADER.match(line)
        if m:
            what, path = m.group(1), m.group(2)
            if what == "Move to":
                if current is not None and current["op"] == "update":
                    current["move_to"] = path
                continue
            current = {"op": {"Add File": "add", "Update File": "update", "Delete File": "delete"}[what],
                       "path": path, "added": [], "removed": [], "move_to": None}
            ops.append(current)
            continue
        if current is None or line.startswith("*** "):
            if line.startswith("*** End Patch"):
                current = None
            continue
        if line.startswith("+"):
            current["added"].append(line[1:])
        elif line.startswith("-"):
            current["removed"].append(line[1:])
    return ops


def _file_requests(ops: list[dict[str, Any]]) -> list[tuple[str, str, dict[str, Any]]]:
    out: list[tuple[str, str, dict[str, Any]]] = []
    for op in ops:
        added, removed = "\n".join(op["added"]), "\n".join(op["removed"])
        if op["op"] == "add":
            out.append(("Write", "file_write", {"file_path": op["path"], "content": added}))
        elif op["op"] == "delete":
            out.append(("apply_patch", "file_delete", {"path": op["path"]}))
        elif op["move_to"]:
            out.append(("Edit", "file_write", {"file_path": op["move_to"], "old_string": removed,
                                               "new_string": added, "moved_from": op["path"]}))
            out.append(("apply_patch", "file_delete", {"path": op["path"]}))
        else:
            out.append(("Edit", "file_write", {"file_path": op["path"], "old_string": removed,
                                               "new_string": added}))
    return out


def build_requests(hook: Any, env: Mapping[str, str]) -> list[dict[str, Any]]:
    """One or more GateRequests for a Codex PreToolUse input. Empty: nothing to check."""
    if not isinstance(hook, dict):
        raise HookInputError("hook input is not a JSON object")
    tool, args = hook.get("tool_name"), hook.get("tool_input", {})
    session, cwd = hook.get("session_id"), hook.get("cwd")
    if not isinstance(tool, str) or not tool:
        raise HookInputError("tool_name missing")
    if args is None:
        args = {}
    if not isinstance(args, dict):
        args = {"input": args}

    calls: list[tuple[str, str, dict[str, Any]]]
    if tool in _CODE_MODE and isinstance(hook.get("tool_input"), str):
        return []  # code mode's JavaScript: it acts only through nested tool calls, each hooked on its own
    if tool in _SHELL_TOOLS:
        command = _command_text(args.get("command")) or _command_text(args.get("cmd"))
        calls = [(shell_tool(env), "shell", {**args, "command": command} if command else args)]
        workdir = args.get("workdir")
        if isinstance(workdir, str) and os.path.isabs(workdir):
            cwd = workdir  # where the command runs, so relative paths resolve correctly
    elif tool in _PATCH_TOOLS:
        text = _patch_text(args)
        ops = parse_patch(text) if text else []
        calls = _file_requests(ops) if ops else [("apply_patch", "other", args)]  # unreadable: HeliOS holds it
    elif tool == "write_stdin":
        chars = args.get("chars")
        if not chars:
            return []  # polling a running command's output: no input goes anywhere
        calls = [(shell_tool(env), "shell", {"command": str(chars)})]
    elif tool == "view_image":
        path = args.get("path")
        calls = [("Read", "file_read", {"file_path": path})] if isinstance(path, str) else [(tool, "other", args)]
    elif tool.startswith("mcp__"):
        calls = [(tool, "mcp", args)]
    else:
        calls = [(tool, "other", args)]

    return [{"agent": AGENT, "session_ref": session if isinstance(session, str) else "",
             "tool": t, "kind": k, "args": a, "cwd": cwd if isinstance(cwd, str) else None}
            for t, k, a in calls]


# --- answers ------------------------------------------------------------------------------


def _deny(reason: str) -> dict[str, Any]:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _unavailable(why: str) -> dict[str, Any]:
    return _deny(f"HeliOS could not check this call ({why}), so it was stopped. "
                 "Ask the user to start HeliOS (python helios.py up), then try again.")


def pre(hook: Any, env: Mapping[str, str]) -> dict[str, Any] | None:
    """None: allowed, print nothing. Otherwise the deny answer."""
    requests = build_requests(hook, env)
    if not requests:
        return None
    url = env.get("HELIOS_API_URL", base.DEFAULT_API_URL).rstrip("/")
    mode = env.get("HELIOS_HOOK_FILE_LIST", "auto")
    requests = [base.attach_tree(r, url, mode) for r in requests]
    verdicts = []
    for request in requests:
        try:
            verdicts.append(base._verdict(base._call("POST", f"{url}/api/gate", request,
                                                     timeout=base.GATE_TIMEOUT_SECONDS)))
        except base.GateUnavailable:
            return _unavailable(f"HeliOS did not answer at {url}")
    base._remember(hook, verdicts[0]["action_id"], env)

    blocked = [v for v in verdicts if v["decision"] == "block"]
    if blocked:
        return _deny("Blocked by HeliOS: " + "; ".join(v["summary"] for v in blocked))

    budget = float(env.get("HELIOS_HOOK_BUDGET_SECONDS", "80"))
    deadline = time.monotonic() + budget
    for v in verdicts:
        if v["decision"] != "hold":
            continue
        remaining = max(0.0, deadline - time.monotonic())
        answer = base._wait_for_review(url, v, {**env, "HELIOS_HOOK_BUDGET_SECONDS": str(remaining)})
        out = answer["hookSpecificOutput"]
        if out["permissionDecision"] != "allow":
            return _deny(out["permissionDecisionReason"])
    return None


# --- entry point --------------------------------------------------------------------------


def _options(argv: list[str], env: Mapping[str, str]) -> tuple[str, dict[str, str]]:
    mode, rest = (argv[0] if argv else ""), argv[1:]
    merged = dict(env)
    if len(rest) >= 2 and rest[0] == "--api-url":
        merged["HELIOS_API_URL"] = rest[1]
    return mode, merged


def main(argv: list[str], stdin: TextIO, stdout: TextIO, env: Mapping[str, str]) -> int:
    mode, env = _options(argv, env)
    if mode == "post":
        try:
            # Every output is reported, polls of a running command included: output can carry instructions.
            base.post(json.loads(stdin.read() or "null"), env)
        except Exception:  # noqa: BLE001 - post must never disturb the session
            pass
        return 0
    try:
        if mode != "pre":
            answer: dict[str, Any] | None = _unavailable(f"unknown hook mode {mode!r}")
        else:
            answer = pre(json.loads(stdin.read()), env)
    except Exception as e:  # noqa: BLE001 - Codex has no "ask": any failure stops the call
        answer = _unavailable(f"{type(e).__name__} in the HeliOS hook")
    if answer is not None:
        stdout.write(json.dumps(answer))
        stdout.flush()
    return 0


if __name__ == "__main__":
    for stream in (sys.stdin, sys.stdout):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    try:
        sys.exit(main(sys.argv[1:], sys.stdin, sys.stdout, os.environ))
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - last resort: exit 2 makes Codex block the call
        os._exit(2)
