"""Claude Code hook: sends every tool call through HeliOS before it runs.

    python claude_hook.py pre    # PreToolUse: ask /api/gate, answer allow / deny / ask
    python claude_hook.py post   # PostToolUse: report the output to /api/gate/result

Standard library only, and no imports from `app`: it starts once per tool call, as a plain
`python` process. `python helios.py hook-install <dir>` registers it (docs/CLAUDE_CODE.md).

Safety rules:
- HeliOS unreachable, a bad answer, bad input, or a bug here -> "ask", so Claude Code falls back to
  its own prompt. Never a silent allow. Every path prints one JSON object and exits 0 (in Claude
  Code a non-zero exit other than 2 lets the call through).
- A held call waits for a human until the time budget runs out, then is denied as pending review.
- `post` never blocks and never prints. It sends the whole output as overlapping 64 KB excerpts
  (up to 16), so a hidden instruction past the first 64 KB is still scanned.

Environment:
    HELIOS_API_URL               default http://127.0.0.1:8000
    HELIOS_HOOK_BUDGET_SECONDS   how long a held call waits for review (default 80, under the hook timeout)
    HELIOS_HOOK_POLL_SECONDS     poll interval while held (default 0.5)
    HELIOS_HOOK_STATE_DIR        where pre leaves the action id for post (default: temp dir)
    HELIOS_HOOK_FILE_LIST        auto (default: send the project's file list with a delete only when HeliOS
                                 runs on another machine) | always | never
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any, TextIO

DEFAULT_API_URL = "http://127.0.0.1:8000"
AGENT = {"kind": "claude_code", "name": "Claude Code"}
MAX_EXCERPT_BYTES = 64 * 1024  # per GateResult (contracts/api.md)
CHUNK_OVERLAP_BYTES = 1024
MAX_CHUNKS = 16  # up to about 1 MB of output is scanned in full
GATE_TIMEOUT_SECONDS = 15.0  # SQL verdicts run the Eye's dry run; everything else is fast
POST_TIMEOUT_SECONDS = 3.0  # Claude Code kills PostToolUse hooks after 10 s

_KINDS = {
    "Bash": "shell", "PowerShell": "shell",
    "Read": "file_read", "Glob": "file_read", "Grep": "file_read", "LS": "file_read",
    "Write": "file_write", "Edit": "file_write", "MultiEdit": "file_write", "NotebookEdit": "file_write",
    "WebFetch": "http", "WebSearch": "http",
}
_DECISIONS = {"allow", "hold", "block"}

# Never follow proxy settings: HeliOS runs on this machine.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class GateUnavailable(Exception):
    """HeliOS did not give a usable answer."""


def kind_for(tool: str) -> str:
    """The connector's best guess; the engine reclassifies by tool name."""
    if tool.startswith("mcp__"):
        return "mcp"
    return _KINDS.get(tool, "other")


def build_request(hook: Any) -> dict[str, Any]:
    if not isinstance(hook, dict):
        raise ValueError("hook input is not a JSON object")
    tool, args = hook.get("tool_name"), hook.get("tool_input", {})
    session, cwd = hook.get("session_id"), hook.get("cwd")
    if not isinstance(tool, str) or not tool:
        raise ValueError("tool_name missing")
    if not isinstance(args, dict):
        raise ValueError("tool_input is not an object")
    return {"agent": AGENT, "session_ref": session if isinstance(session, str) else "",
            "tool": tool, "kind": kind_for(tool), "args": args,
            "cwd": cwd if isinstance(cwd, str) else None}


# --- the project's file list, for a HeliOS on another laptop ------------------------------
# HeliOS counts what a delete would remove by walking the project folder on its own disk. When it runs
# on another laptop, that folder is not there, so a delete-looking command carries the project's file
# list (paths and sizes, never contents). HeliOS counts from it; it drops the list before storing.

TREE_KEY = "_helios_tree"
TREE_LIMIT = 20_000
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}
_DELETES = re.compile(
    r"(?i)(?:^|[\s;&|(`'\"])(?:rm|rmdir|rd|del|erase|unlink|shred|rimraf|remove-item|ri|"
    r"git\s+clean|find)(?=$|[\s;&|)`'\"])|-delete\b|rmtree|unlink\(|os\.remove|fs\.rm")


def _remote(base_url: str) -> bool:
    host = (urllib.parse.urlsplit(base_url).hostname or "").lower()
    return host not in _LOCAL_HOSTS and not host.startswith("127.")


def _might_delete(request: Mapping[str, Any]) -> bool:
    if request.get("kind") == "file_delete":
        return True
    command = request.get("args", {}).get("command")
    return request.get("kind") == "shell" and isinstance(command, str) and bool(_DELETES.search(command))


def project_tree(cwd: str, limit: int = TREE_LIMIT) -> dict[str, Any] | None:
    """[[relative/posix/path, size], ...] for every file under `cwd`, without following links."""
    root = Path(cwd)
    if not root.is_dir():
        return None
    out: list[list[Any]] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        here = Path(dirpath)
        for name in sorted(filenames):
            p = here / name
            try:
                size = p.lstat().st_size
            except OSError:
                continue
            out.append([p.relative_to(root).as_posix(), size])
            if len(out) >= limit:
                return {"files": out, "truncated": True}
    return {"files": out, "truncated": False}


def attach_tree(request: dict[str, Any], base_url: str, mode: str = "auto") -> dict[str, Any]:
    """`mode`: auto (only when HeliOS is on another machine), always, never."""
    if mode == "never" or (mode != "always" and not _remote(base_url)) or not _might_delete(request):
        return request
    cwd = request.get("cwd")
    tree = project_tree(cwd) if isinstance(cwd, str) else None
    if tree is None:
        return request
    return {**request, "args": {**request["args"], TREE_KEY: tree}}


# --- HTTP ---------------------------------------------------------------------------------


def _call(method: str, url: str, body: Any = None, timeout: float = 5.0) -> Any:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError) as e:  # HTTPError is a URLError
        raise GateUnavailable(f"{type(e).__name__}: {e}") from e


def _verdict(payload: Any) -> dict[str, Any]:
    ok = (isinstance(payload, dict) and payload.get("decision") in _DECISIONS
          and isinstance(payload.get("action_id"), str) and isinstance(payload.get("summary"), str))
    if not ok:
        raise GateUnavailable("not a GateVerdict")
    return payload


# --- answers ------------------------------------------------------------------------------


def _decide(decision: str, reason: str) -> dict[str, Any]:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": reason}}


def _ask(why: str) -> dict[str, Any]:
    return _decide("ask", f"HeliOS could not check this call ({why}), so it needs your confirmation.")


def _wait_for_review(base: str, v: dict[str, Any], env: Mapping[str, str]) -> dict[str, Any]:
    budget = float(env.get("HELIOS_HOOK_BUDGET_SECONDS", "80"))
    poll = float(env.get("HELIOS_HOOK_POLL_SECONDS", "0.5"))
    summary, deadline = v["summary"], time.monotonic() + budget
    url = f"{base}/api/gate/actions/{v['action_id']}"
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(poll, remaining))
        try:
            status = _call("GET", url, timeout=max(0.2, min(2.0, remaining))).get("status")
        except (GateUnavailable, AttributeError):
            continue  # keep waiting; the hold stands
        if status == "approved" and v.get("proposal_id"):
            # Approving a SQL hold makes HeliOS execute it (the executor commits it, with undo data).
            # Letting the agent run it as well would run the same SQL twice.
            return _decide("deny", f"Approved in HeliOS, and HeliOS already ran this: {summary}. "
                                   "It is done; do not run it again. Undo is in the HeliOS Audit screen.")
        if status == "approved":
            return _decide("allow", f"Approved in HeliOS: {summary}")
        if status == "denied":
            return _decide("deny", f"Denied in HeliOS review: {summary}")
        if status == "expired":
            return _decide("deny", f"The HeliOS review expired: {summary}")
        if status == "blocked":
            return _decide("deny", f"Blocked by HeliOS: {summary}")
    return _decide("deny", f"Held, waiting for review in HeliOS: {summary}. Ask the user to approve it "
                           "in the HeliOS Interceptor tab, then try again.")


def pre(hook: Any, env: Mapping[str, str]) -> dict[str, Any]:
    base = env.get("HELIOS_API_URL", DEFAULT_API_URL).rstrip("/")
    request = attach_tree(build_request(hook), base, env.get("HELIOS_HOOK_FILE_LIST", "auto"))
    try:
        v = _verdict(_call("POST", f"{base}/api/gate", request, timeout=GATE_TIMEOUT_SECONDS))
    except GateUnavailable:
        return _ask(f"HeliOS did not answer at {base}")
    _remember(hook, v["action_id"], env)
    if v["decision"] == "allow":
        return _decide("allow", f"Allowed by HeliOS: {v['summary']}")
    if v["decision"] == "block":
        return _decide("deny", f"Blocked by HeliOS: {v['summary']}")
    return _wait_for_review(base, v, env)


# --- post ---------------------------------------------------------------------------------


def _state_file(hook: Mapping[str, Any], env: Mapping[str, str]) -> Path | None:
    tool_use = hook.get("tool_use_id")
    if not isinstance(tool_use, str) or not tool_use:
        return None
    root = Path(env.get("HELIOS_HOOK_STATE_DIR") or Path(tempfile.gettempdir()) / "helios-hook")
    return root / re.sub(r"[^A-Za-z0-9_-]", "_", tool_use)[:128]


def _remember(hook: Mapping[str, Any], action_id: str, env: Mapping[str, str]) -> None:
    path = _state_file(hook, env)
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(action_id, encoding="utf-8")
    except OSError:
        pass  # post then reports with action_id null


def _recall(hook: Mapping[str, Any], env: Mapping[str, str]) -> str | None:
    path = _state_file(hook, env)
    if path is None:
        return None
    try:
        action_id = path.read_text(encoding="utf-8").strip() or None
        path.unlink()
        return action_id
    except OSError:
        return None


def chunks(output: Any) -> list[str]:
    """The whole output as 64 KB excerpts, so a hidden instruction past the first 64 KB is still
    scanned. Neighbouring chunks overlap by CHUNK_OVERLAP_BYTES, so any shorter text lies whole in
    one chunk. Past MAX_CHUNKS, the head chunks and the last chunk are sent (padding usually puts
    the instruction at the end)."""
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    raw = text.encode("utf-8")
    if len(raw) <= MAX_EXCERPT_BYTES:
        return [text]
    step, parts, start = MAX_EXCERPT_BYTES - CHUNK_OVERLAP_BYTES, [], 0
    while True:
        parts.append(raw[start:start + MAX_EXCERPT_BYTES])
        if start + MAX_EXCERPT_BYTES >= len(raw):
            break
        start += step
    if len(parts) > MAX_CHUNKS:
        parts = parts[:MAX_CHUNKS - 1] + [raw[-MAX_EXCERPT_BYTES:]]
    return [p.decode("utf-8", errors="ignore") for p in parts]


def post(hook: Any, env: Mapping[str, str]) -> None:
    if not isinstance(hook, dict) or not isinstance(hook.get("tool_name"), str):
        return
    session = hook.get("session_id")
    base_result = {"action_id": _recall(hook, env), "session_ref": session if isinstance(session, str) else "",
                   "tool": hook["tool_name"]}
    base = env.get("HELIOS_API_URL", DEFAULT_API_URL).rstrip("/")
    deadline = time.monotonic() + POST_TIMEOUT_SECONDS
    for part in chunks(hook.get("tool_response", "")):
        for _attempt in range(2):  # one retry, so a brief hiccup does not lose the label
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            try:
                _call("POST", f"{base}/api/gate/result", {**base_result, "output_excerpt": part},
                      timeout=remaining)
                break
            except GateUnavailable:
                continue


# --- entry point --------------------------------------------------------------------------


def main(argv: list[str], stdin: TextIO, stdout: TextIO, env: Mapping[str, str]) -> int:
    mode = argv[0] if argv else ""
    if mode == "post":
        try:
            post(json.loads(stdin.read() or "null"), env)
        except Exception:  # noqa: BLE001 - post must never disturb the session
            pass
        return 0
    try:
        if mode != "pre":
            answer = _ask(f"unknown hook mode {mode!r}")
        else:
            answer = pre(json.loads(stdin.read()), env)
    except Exception as e:  # noqa: BLE001 - any failure falls back to Claude Code's own prompt
        answer = _ask(f"{type(e).__name__} in the HeliOS hook")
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
    except BaseException:  # noqa: BLE001 - last resort: exit 2 makes Claude Code block the call
        os._exit(2)
