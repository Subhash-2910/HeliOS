"""Deletes on another laptop: count them from the file list the hook sends.

The file checker counts what a delete removes by walking the project folder. In the two-laptop setup
the agent's project is on the developer laptop, not on HeliOS's disk, so the hook sends the project's
file list (relative paths and sizes, never contents) under `args["_helios_tree"]`. When the request's
folder does not exist here, HeliOS lays the list out as a shadow folder of empty files, keeps the real
sizes beside it, and runs the same checkers against the shadow. The count, size and protected items
then match a local wipe.

The list only ever adds detail to a delete preview: it is dropped from the request before the action
is stored or hashed, a folder that exists here is always walked for real, and entries that would land
outside the shadow (`..`, absolute or drive paths) are ignored.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from app.schemas import GateRequest

TREE_KEY = "_helios_tree"
MAX_FILES = 50_000
MAX_PATH = 1024
KEEP_SHADOWS = 8
_DRIVE = re.compile(r"^[A-Za-z]:")
_GIT_BASH_DRIVE = re.compile(r"^/([A-Za-z])(?=/|$)")


@dataclass(frozen=True)
class Shadow:
    root: Path               # the shadow project folder (resolved)
    sizes: dict[str, int]    # str(resolved shadow file path) -> the real file's size
    truncated: bool          # the hook stopped listing at its limit


def split(req: GateRequest) -> tuple[GateRequest, Any]:
    """The request without the file list, and the list (None when there is none)."""
    if TREE_KEY not in req.args:
        return req, None
    args = {k: v for k, v in req.args.items() if k != TREE_KEY}
    return req.model_copy(update={"args": args}), req.args[TREE_KEY]


def _safe(rel: Any) -> PurePosixPath | None:
    if not isinstance(rel, str) or not rel or len(rel) > MAX_PATH or "\x00" in rel:
        return None
    if rel.startswith(("/", "\\")) or _DRIVE.match(rel):
        return None
    p = PurePosixPath(rel)
    if any(part in ("", ".", "..") for part in p.parts):
        return None
    return p


def _entries(tree: Any) -> tuple[list[tuple[PurePosixPath, int]], bool] | None:
    if not isinstance(tree, dict) or not isinstance(tree.get("files"), list):
        return None
    out: list[tuple[PurePosixPath, int]] = []
    for item in tree["files"][:MAX_FILES]:
        if not (isinstance(item, list) and len(item) == 2):
            continue
        rel, size = _safe(item[0]), item[1]
        if rel is None or not isinstance(size, int) or isinstance(size, bool) or size < 0:
            continue
        out.append((rel, size))
    if not out:
        return None
    truncated = bool(tree.get("truncated")) or len(tree["files"]) > MAX_FILES
    return out, truncated


def build(tree: Any, base: Path | None = None) -> Shadow | None:
    """Lay the list out as empty files under `base` (default: the temp dir). Same list, same folder."""
    parsed = _entries(tree)
    if parsed is None:
        return None
    entries, truncated = parsed
    digest = hashlib.sha256(json.dumps([[str(p), s] for p, s in entries]).encode()).hexdigest()[:20]
    home = (base or Path(tempfile.gettempdir()) / "helios-shadow").resolve()
    folder = home / digest
    root = folder / "project"
    if not (folder / ".complete").exists():
        building = home / f".{digest}.{os.getpid()}"
        shutil.rmtree(building, ignore_errors=True)
        for rel, _ in entries:
            target = building / "project" / rel
            if not target.resolve().is_relative_to((building / "project").resolve()):
                continue   # a link or odd name that would escape: never create it
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        (building / "project").mkdir(parents=True, exist_ok=True)
        (building / ".complete").touch()
        shutil.rmtree(folder, ignore_errors=True)
        building.rename(folder)
        _prune(home)
    root = root.resolve()
    sizes = {str(root.joinpath(*rel.parts)): size for rel, size in entries}
    return Shadow(root=root, sizes=sizes, truncated=truncated)


def _prune(home: Path) -> None:
    shadows = sorted((d for d in home.iterdir() if d.is_dir() and not d.name.startswith(".")),
                     key=lambda d: d.stat().st_mtime, reverse=True)
    for old in shadows[KEEP_SHADOWS:]:
        shutil.rmtree(old, ignore_errors=True)


def _normal(path: str) -> str:
    """One spelling for a Windows or POSIX path: forward slashes, `/c/x` as `c:/x`, no trailing slash.
    Case is kept; compare with `_key`."""
    p = path.strip().strip('"').strip("'").replace("\\", "/")
    p = _GIT_BASH_DRIVE.sub(lambda m: m.group(1) + ":", p, count=1)
    while len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p


def _key(normal: str) -> str:
    """Windows paths compare without case (`C:\\Users` is `c:/users`); POSIX paths with case."""
    return normal.lower() if _DRIVE.match(normal) else normal


class PathMap:
    """Maps the agent's own spelling of its project folder (and paths under it) onto the shadow."""

    def __init__(self, remote_root: str, shadow_root: Path) -> None:
        self.remote = _key(_normal(remote_root))
        self.shadow = shadow_root

    def map(self, path: str) -> Path | None:
        p = _normal(path)
        k = _key(p)
        if k == self.remote:
            return self.shadow
        if k.startswith(self.remote + "/"):
            tail = p[len(self.remote) + 1:]   # lower() keeps the length, so the cut is the same
            return self.shadow.joinpath(*[part for part in tail.split("/") if part])
        return None


# Set by the gate for the length of one check (app.gate.service), read by app.gate.checkers.files.
ACTIVE: ContextVar[tuple[PathMap, Shadow] | None] = ContextVar("helios_remote_tree", default=None)


def size_of(path: Path) -> int | None:
    """The real size of a shadow file, or None when no shadow is active (walk the real file)."""
    active = ACTIVE.get()
    if active is None:
        return None
    return active[1].sizes.get(str(path), 0)


def mapped(path: str) -> Path | None:
    active = ACTIVE.get()
    return active[0].map(path) if active is not None else None


def truncated() -> bool:
    active = ACTIVE.get()
    return active is not None and active[1].truncated
