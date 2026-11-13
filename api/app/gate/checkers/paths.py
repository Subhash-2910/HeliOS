"""Glob matching for policy path lists (contracts/risk.md: patterns match the path relative to the
project root; `~` is the user's home)."""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path


def resolve(path: str, cwd: Path) -> Path:
    p = Path(os.path.expanduser(path))
    return p if p.is_absolute() else cwd / p


def display(path: str, cwd: Path) -> str:
    """Relative to the project root when inside it, else the path with `~` for home."""
    p = Path(os.path.normpath(resolve(path, cwd)))
    try:
        return p.relative_to(cwd).as_posix()
    except ValueError:
        home = Path.home()
        try:
            return "~/" + p.relative_to(home).as_posix()
        except ValueError:
            return p.as_posix()


def matches(path: str, patterns: list[str], cwd: Path) -> bool:
    shown = display(path, cwd)
    parts = Path(shown).parts
    for pat in patterns:
        if pat.startswith("~"):
            if fnmatch.fnmatch(shown, pat) or shown == pat or shown.startswith(pat.rstrip("/*") + "/"):
                return True
            continue
        if fnmatch.fnmatch(shown, pat) or any(fnmatch.fnmatch(part, pat) for part in parts):
            return True
    return False
