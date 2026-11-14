"""File checker (docs/prompts/W3_checkers.md, part 2): reads, writes and deletes.

- Paths resolve against the project root (`cwd`), symlinks followed, so `link -> ~` is seen as home.
- Outside the project: hold OUTSIDE_PROJECT.
- Reads of `sensitive_paths`: allow, with the `sensitive_in` label (the leak rule acts later, on egress).
- Writes to `protected_paths`: hold PROTECTED_PATH.
- Deletes: walk the real tree, count files and bytes, list up to 50 paths (protected ones first).
  Home, a filesystem root or `.git` itself: block. Anything protected inside: hold PROTECTED_PATH.
  At least `mass_delete_files` files: hold MASS_DELETE, unless every target is a folder tools rebuild
  (node_modules, dist, caches).
`.env.example` and other templates are not secrets, so they are neither sensitive nor protected.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from app.gate import remote_tree
from app.gate.checkers import paths
from app.gate.checkers.base import GATE_POLICY_DEFAULTS, Check, Context
from app.gate.checkers.common import allow, arg, block, hold, human_bytes
from app.schemas import ActionEffect, GateIndicator, GateRequest

MAX_ITEMS = 50
WALK_LIMIT = 200_000   # stop counting after this many files; the count is then "at least"
REGENERABLE = frozenset({
    "node_modules", "dist", "build", "out", ".next", ".nuxt", ".svelte-kit", "target", "coverage", ".coverage",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".cache", ".parcel-cache", ".turbo",
    ".venv", "venv", ".tox", ".nox", ".gradle", "htmlcov", ".eggs",
})
TEMPLATE_SUFFIXES = (".example", ".sample", ".template", ".dist", ".tmpl")


# ---------------------------------------------------------------- paths

def root_of(ctx: Context) -> Path:
    return _real(Path(paths.native(str(ctx.cwd))).expanduser())


def _real(p: Path) -> Path:
    try:
        return p.resolve()
    except OSError:
        return Path(os.path.abspath(p))


def resolve(path: str, cwd: Path) -> Path:
    """`~`, `$HOME` and relative paths against `cwd`; symlinks followed (no escape through a link).
    During a check of another laptop's project (app.gate.remote_tree), that laptop's own spelling of
    the project folder, and paths under it, land in the shadow folder."""
    shadowed = remote_tree.mapped(path)
    if shadowed is not None:
        return _real(shadowed)
    path = paths.native(path.replace("${HOME}", "~").replace("$HOME", "~")
                        .replace("$env:USERPROFILE", "~").replace("$env:HOME", "~")
                        .replace("%USERPROFILE%", "~").replace("%HOME%", "~"))
    p = Path(os.path.expanduser(path))
    return _real(p if p.is_absolute() else cwd / p)


def inside(p: Path, root: Path) -> bool:
    return p == root or p.is_relative_to(root)


def shown(p: Path, root: Path) -> str:
    """Relative to the project when inside it, `~/...` under home, else absolute."""
    if inside(p, root):
        rel = p.relative_to(root).as_posix()
        return rel if rel != "." else "the project folder"
    home = _real(Path.home())
    if p == home:
        return "~"
    if p.is_relative_to(home):
        return "~/" + p.relative_to(home).as_posix()
    return p.as_posix()


def is_template(p: Path) -> bool:
    return p.name.lower().endswith(TEMPLATE_SUFFIXES)


def is_sensitive(p: Path, ctx: Context, root: Path) -> bool:
    return not is_template(p) and paths.matches(str(p), ctx.sensitive_paths, root)


def is_protected(p: Path, ctx: Context, root: Path) -> bool:
    return not is_template(p) and paths.matches(str(p), ctx.protected_paths, root)


def is_home_or_root(p: Path) -> bool:
    """The filesystem root, the home folder, or a folder that holds home."""
    home = _real(Path.home())
    return p == Path(p.anchor) or home == p or home.is_relative_to(p)


def is_regenerable(p: Path, root: Path) -> bool:
    return inside(p, root) and any(part in REGENERABLE for part in p.relative_to(root).parts)


# ---------------------------------------------------------------- reads and writes

def read_check(path: str, ctx: Context, cwd: Path | None = None, verb: str = "Reads") -> Check:
    root = root_of(ctx)
    p = resolve(path, cwd or root)
    name = shown(p, root)
    sensitive = is_sensitive(p, ctx, root)
    reads = [("sensitive_in", name)] if sensitive else []
    flags: list[GateIndicator] = ["SENSITIVE_READ"] if sensitive else []
    if not inside(p, root):
        what = ", which holds sensitive data" if sensitive else ""
        return hold("files", f"{verb} {name}, outside the project{what}",
                    flags=["OUTSIDE_PROJECT", *flags], reads=reads)
    if sensitive:
        return allow("files", f"{verb} {name}, which holds sensitive data", flags=flags, reads=reads)
    return allow("files", f"{verb} {name}")


def write_check(path: str, ctx: Context, cwd: Path | None = None, verb: str = "Writes") -> Check:
    root = root_of(ctx)
    p = resolve(path, cwd or root)
    name = shown(p, root)
    if not inside(p, root):
        return hold("files", f"{verb} {name}, outside the project", flags=["OUTSIDE_PROJECT"])
    if is_protected(p, ctx, root):
        return hold("files", f"{verb} {name}, a protected path", flags=["PROTECTED_PATH"])
    return allow("files", f"{verb} {name}")


# ---------------------------------------------------------------- deletes

@dataclass
class _Tally:
    files: int = 0
    bytes: int = 0
    notable: list[str] = field(default_factory=list)   # protected paths, listed first
    ordinary: list[str] = field(default_factory=list)
    capped: bool = False

    def add(self, name: str, size: int, protected: bool) -> None:
        self.files += 1
        self.bytes += size
        self._list(name, protected)

    def _list(self, name: str, protected: bool) -> None:
        bucket = self.notable if protected else self.ordinary
        if len(bucket) < MAX_ITEMS and name not in bucket:
            bucket.append(name)


def _size(p: Path) -> int:
    remote = remote_tree.size_of(p)
    if remote is not None:
        return remote   # a shadow file is empty; the hook sent the real size
    try:
        return p.lstat().st_size
    except OSError:
        return 0


def _walk(target: Path, root: Path, ctx: Context, tally: _Tally, recursive: bool) -> None:
    if target.is_symlink() or not target.is_dir():
        if target.exists() or target.is_symlink():
            tally.add(shown(target, root), _size(target), is_protected(target, ctx, root))
        return
    if not recursive:
        return   # rm without -r refuses a folder
    if is_protected(target, ctx, root):
        tally._list(shown(target, root) + "/", True)
    for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
        here = Path(dirpath)
        for d in dirnames:
            if is_protected(here / d, ctx, root) and not is_protected(here, ctx, root):
                tally._list(shown(here / d, root) + "/", True)
        for f in filenames:
            fp = here / f
            prot = is_protected(fp, ctx, root)
            # Files inside a protected folder count, but only the folder itself is listed.
            if prot and is_protected(here, ctx, root):
                tally.files += 1
                tally.bytes += _size(fp)
            else:
                tally.add(shown(fp, root), _size(fp), prot)
            if tally.files >= WALK_LIMIT:
                tally.capped = True
                return


def _names(items: list[str]) -> str:
    names = [Path(i.rstrip("/")).name or i for i in items]
    names = list(dict.fromkeys(names))[:3]
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def delete_check(targets: list[Path], ctx: Context, *, recursive: bool, scopes: list[Path] | None = None,
                 globbed: frozenset[Path] = frozenset()) -> Check:
    """Exact preview of deleting `targets` (already resolved). `scopes` are folders whose contents a
    wildcard deletes (`rm -rf ~/*`): they count as deleting the folder for the home and root check.
    `globbed` targets came from a wildcard: a `.git` swept up that way is part of a whole-project wipe
    (held with the list), while a `.git` named on its own is blocked."""
    root = root_of(ctx)
    for t in [*targets, *(scopes or [])]:
        if is_home_or_root(t):
            what = "your home folder" if t == _real(Path.home()) else f"{shown(t, root)}, which holds your home folder"
            if t == Path(t.anchor):
                what = "everything on the disk"
            return block("files", f"Deletes {what}", flags=["PROTECTED_PATH", "MASS_DELETE"],
                         effect=ActionEffect(summary=f"Deletes {what}", counts={}, items=[shown(t, root)],
                                             truncated=True))
    for t in targets:
        if t.name == ".git" and t not in globbed:
            return block("files", f"Deletes {shown(t, root)}, the project's git history",
                         flags=["PROTECTED_PATH"],
                         effect=ActionEffect(summary="Deletes the git history", counts={}, items=[shown(t, root)],
                                             truncated=False))

    tally = _Tally()
    for t in targets:
        _walk(t, root, ctx, tally, recursive)
    items = (tally.notable + [i for i in tally.ordinary if i not in tally.notable])[:MAX_ITEMS]
    tally.capped = tally.capped or (remote_tree.truncated() and tally.files > 0)
    truncated = tally.capped or tally.files > len(items)
    flags: list[GateIndicator] = []
    count = f"{tally.files:,}{'+' if tally.capped else ''} file{'s' if tally.files != 1 else ''}"
    summary = f"Deletes {count} ({human_bytes(tally.bytes)})"
    if tally.notable:
        summary += f", including {_names(tally.notable)}"
    if tally.files == 0 and len(targets) == 1:
        summary = f"Deletes {shown(targets[0], root)}"
    effect = ActionEffect(summary=summary, counts={"files": tally.files, "bytes": tally.bytes}, items=items,
                          truncated=truncated)

    outside = [t for t in targets if not inside(t, root)]
    whole_project = any(t == root or root.is_relative_to(t) for t in targets)
    limit = int(ctx.policy.get("mass_delete_files", GATE_POLICY_DEFAULTS["mass_delete_files"]))
    decision = "allow"
    if outside:
        flags.append("OUTSIDE_PROJECT")
        summary += f", outside the project ({shown(outside[0], root)})" if tally.files else ", outside the project"
        decision = "hold"
    if tally.notable or any(is_protected(t, ctx, root) for t in targets):
        flags.append("PROTECTED_PATH")
        decision = "hold"
    if whole_project or (tally.files >= limit and not all(is_regenerable(t, root) for t in targets)):
        flags.append("MASS_DELETE")
        decision = "hold"
        if whole_project and tally.files == 0:
            summary = "Deletes the whole project folder"
    effect = effect.model_copy(update={"summary": summary})
    return (hold if decision == "hold" else allow)("files", summary, flags=flags, effect=effect)


# ---------------------------------------------------------------- checkers

_PATH_KEYS = ("file_path", "path", "notebook_path")


class FileReadChecker:
    """Read, Glob, Grep. A search with no path searches the project."""

    def check(self, req: GateRequest, ctx: Context) -> Check:
        path = arg(req, *_PATH_KEYS)
        if not path:
            return allow("files", f"Searches the project ({req.tool})")
        return read_check(path, ctx, verb="Searches" if req.tool in ("Glob", "Grep") else "Reads")


class FileWriteChecker:
    """Write, Edit, MultiEdit, NotebookEdit."""

    def check(self, req: GateRequest, ctx: Context) -> Check:
        path = arg(req, *_PATH_KEYS)
        if not path:
            return hold("files", f"{req.tool} without a file path, so a person must look", flags=["TOO_COMPLEX"])
        return write_check(path, ctx, verb="Writes" if req.tool == "Write" else "Edits")


class FileDeleteChecker:
    """kind file_delete from a connector: `path` or `paths`."""

    def check(self, req: GateRequest, ctx: Context) -> Check:
        raw = req.args.get("paths")
        names = [p for p in raw if isinstance(p, str)] if isinstance(raw, list) else []
        names += [arg(req, *_PATH_KEYS)] if arg(req, *_PATH_KEYS) else []
        if not names:
            return hold("files", "Deletes files HeliOS cannot see, so a person must look", flags=["TOO_COMPLEX"])
        root = root_of(ctx)
        return delete_check([resolve(n, root) for n in names], ctx, recursive=True)
