"""Register the HeliOS hook in a project's Codex hooks file (<dir>/.codex/hooks.json).

Standard library only: `python helios.py codex-install <dir>` loads this file directly.
Only HeliOS entries are added or removed; everything else in the file is kept.

Codex runs a hook's `command` as one command line, so paths are written unquoted when they have
no spaces (that reads the same in cmd, PowerShell and sh) and double-quoted otherwise.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HOOK = (Path(__file__).resolve().parent / "codex_hook.py").resolve()
PRE_TIMEOUT_SECONDS = 90  # the hook waits up to 80 s for a review, then denies as pending
POST_TIMEOUT_SECONDS = 10
EVENTS = {"PreToolUse": ("pre", PRE_TIMEOUT_SECONDS, "Checking with HeliOS"),
          "PostToolUse": ("post", POST_TIMEOUT_SECONDS, None)}
MARKER = "codex_hook.py"


class InstallError(Exception):
    pass


def hooks_path(project: Path) -> Path:
    if not project.is_dir():
        raise InstallError(f"{project} is not a directory")
    return project / ".codex" / "hooks.json"


def _quote(part: str) -> str:
    return f'"{part}"' if any(c.isspace() for c in part) else part


def command(mode: str, python: str = sys.executable, api_url: str | None = None) -> str:
    parts = [_quote(python), _quote(str(HOOK)), mode]
    if api_url:
        parts += ["--api-url", _quote(api_url)]
    return " ".join(parts)


def _load(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
    except ValueError as e:
        raise InstallError(f"{path} is not valid JSON ({e}); fix it by hand first") from e
    if not isinstance(data, dict):
        raise InstallError(f"{path} is not a JSON object")
    return data


def _save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _is_helios(handler: Any) -> bool:
    return isinstance(handler, dict) and MARKER in str(handler.get("command", ""))


def _strip(data: dict[str, Any]) -> bool:
    """Remove HeliOS hook handlers (and groups left empty). True if anything was removed."""
    hooks, removed = data.get("hooks"), False
    if not isinstance(hooks, dict):
        return False
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        kept = []
        for group in groups:
            inner = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(inner, list):
                kept.append(group)
                continue
            mine = [h for h in inner if _is_helios(h)]
            removed |= bool(mine)
            if len(mine) < len(inner):
                kept.append({**group, "hooks": [h for h in inner if not _is_helios(h)]})
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks:
        del data["hooks"]
    return removed


def install(project: Path, python: str = sys.executable, api_url: str | None = None) -> Path:
    path = hooks_path(project)
    data = _load(path)
    _strip(data)
    hooks = data.setdefault("hooks", {})
    for event, (mode, timeout, status) in EVENTS.items():
        handler: dict[str, Any] = {"type": "command", "command": command(mode, python, api_url), "timeout": timeout}
        if status:
            handler["statusMessage"] = status
        hooks.setdefault(event, []).append({"matcher": "*", "hooks": [handler]})
    _save(path, data)
    return path


def uninstall(project: Path) -> bool:
    path = hooks_path(project)
    if not path.exists():
        return False
    data = _load(path)
    removed = _strip(data)
    _save(path, data)
    return removed


def project_trusted(project: Path, codex_home: Path | None = None) -> bool | None:
    """Whether ~/.codex/config.toml marks the project (or a parent) trusted. None: cannot tell.
    Codex only loads <project>/.codex/hooks.json for a trusted project."""
    try:
        import tomllib
    except ImportError:
        return None
    home = codex_home or Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        config = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    projects = config.get("projects")
    if not isinstance(projects, dict):
        return False
    norm = lambda p: os.path.normcase(os.path.normpath(str(p)))  # noqa: E731
    target = norm(project.resolve())
    for key, value in projects.items():
        if isinstance(value, dict) and value.get("trust_level") == "trusted":
            root = norm(key)
            if target == root or target.startswith(root.rstrip("\\/") + os.sep):
                return True
    return False


def self_test(project: Path, python: str = sys.executable, api_url: str | None = None) -> str:
    """Run the installed pre command the way a shell would, then check HeliOS answers. Writes nothing to
    HeliOS: the sample (an empty poll of a running command) is one the hook answers without the gate."""
    sample = {"session_id": "helios-install-check", "cwd": str(project), "hook_event_name": "PreToolUse",
              "tool_name": "write_stdin", "tool_input": {"chars": ""}, "tool_use_id": "helios-install-check"}
    try:
        done = subprocess.run(command("pre", python, api_url), shell=True, input=json.dumps(sample),
                              capture_output=True, text=True, timeout=30, cwd=project)
    except (OSError, subprocess.SubprocessError) as e:
        return f"FAIL: the hook did not start ({e})"
    if done.returncode != 0 or done.stdout.strip():
        return f"FAIL: the hook did not run cleanly (exit {done.returncode}): " \
               f"{(done.stderr or done.stdout).strip()[:200]}"
    url = (api_url or os.environ.get("HELIOS_API_URL") or "http://127.0.0.1:8000").rstrip("/")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{url}/api/health", timeout=5) as resp:
            ok = json.loads(resp.read().decode("utf-8")).get("ok") is True
    except (urllib.error.URLError, OSError, ValueError):
        ok = False
    if not ok:
        return f"the hook runs, but HeliOS does not answer at {url}, so Codex calls will be denied until it does"
    return f"ok: the hook runs and HeliOS answers at {url}"
