"""Register the HeliOS hook in a project's Claude Code settings (<dir>/.claude/settings.json).

Standard library only: `python helios.py hook-install <dir>` loads this file directly.
Only HeliOS entries are added or removed; everything else in the file is kept.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

HOOK = (Path(__file__).resolve().parent / "claude_hook.py").resolve()
PRE_TIMEOUT_SECONDS = 90  # the hook waits up to 80 s for a review, then denies as pending
POST_TIMEOUT_SECONDS = 10  # Claude Code kills PostToolUse hooks after 10 s anyway
EVENTS = {"PreToolUse": ("pre", PRE_TIMEOUT_SECONDS), "PostToolUse": ("post", POST_TIMEOUT_SECONDS)}
ENV_KEY = "HELIOS_API_URL"


class InstallError(Exception):
    pass


def _settings_path(project: Path) -> Path:
    if not project.is_dir():
        raise InstallError(f"{project} is not a directory")
    return project / ".claude" / "settings.json"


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
    if not isinstance(handler, dict):
        return False
    parts = [handler.get("command", ""), *handler.get("args", [])]
    return any(isinstance(p, str) and "claude_hook.py" in p for p in parts)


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
    path = _settings_path(project)
    data = _load(path)
    _strip(data)
    hooks = data.setdefault("hooks", {})
    for event, (mode, timeout) in EVENTS.items():
        handler = {"type": "command", "command": python, "args": [str(HOOK), mode], "timeout": timeout}
        hooks.setdefault(event, []).append({"matcher": "*", "hooks": [handler]})
    if api_url:
        data.setdefault("env", {})[ENV_KEY] = api_url
    _save(path, data)
    return path


def uninstall(project: Path) -> bool:
    path = _settings_path(project)
    if not path.exists():
        return False
    data = _load(path)
    removed = _strip(data)
    env = data.get("env")
    if isinstance(env, dict) and ENV_KEY in env:
        del env[ENV_KEY]
        removed = True
        if not env:
            del data["env"]
    _save(path, data)
    return removed
