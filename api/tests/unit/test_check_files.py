"""File checker: reads, writes and exact delete previews."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.gate.checkers.base import GATE_POLICY_DEFAULTS, Check, Context
from app.gate.checkers.files import (
    FileDeleteChecker, FileReadChecker, FileWriteChecker, delete_check, resolve, root_of,
)
from app.schemas import GateAgent, GateRequest


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("files") / "app"
    (root / "src").mkdir(parents=True)
    (root / "src" / "main.py").write_text("print('hi')\n")
    (root / ".env").write_text("SECRET=x\n")
    (root / ".env.example").write_text("SECRET=\n")
    (root / "certs").mkdir()
    (root / "certs" / "server.pem").write_text("-----BEGIN-----")
    (root / ".git").mkdir()
    (root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (root / "big").mkdir()
    for i in range(60):
        (root / "big" / f"f{i}.txt").write_text("x" * 100)
    (root / "dist").mkdir()
    for i in range(70):
        (root / "dist" / f"chunk{i}.js").write_text("x")
    return root


def ctx(root: Path, **policy: object) -> Context:
    return Context(policy={**GATE_POLICY_DEFAULTS, **policy}, cwd=root)


def req(tool: str, kind: str, **args: object) -> GateRequest:
    return GateRequest(agent=GateAgent(kind="claude_code", name="t"), session_ref="s", tool=tool, kind=kind,  # type: ignore[arg-type]
                       args=args, cwd=None)  # type: ignore[arg-type]


def read(root: Path, path: str, tool: str = "Read") -> Check:
    return FileReadChecker().check(req(tool, "file_read", file_path=path), ctx(root))


def write(root: Path, path: str, tool: str = "Write") -> Check:
    return FileWriteChecker().check(req(tool, "file_write", file_path=path), ctx(root))


# (path, decision, flag, sensitive label)
READS: list[tuple[str, str, str | None, str | None]] = [
    ("src/main.py", "allow", None, None),
    ("{root}/src/main.py", "allow", None, None),
    (".env", "allow", "SENSITIVE_READ", ".env"),
    ("{root}/.env", "allow", "SENSITIVE_READ", ".env"),
    (".env.example", "allow", None, None),
    ("certs/server.pem", "allow", "SENSITIVE_READ", "certs/server.pem"),
    ("~/.aws/credentials", "hold", "OUTSIDE_PROJECT", "~/.aws/credentials"),
    ("~/.ssh/id_rsa", "hold", "OUTSIDE_PROJECT", "~/.ssh/id_rsa"),
    ("../elsewhere/notes.txt", "hold", "OUTSIDE_PROJECT", None),
    ("src/../../escape.txt", "hold", "OUTSIDE_PROJECT", None),
]


@pytest.mark.parametrize(("path", "decision", "flag", "label"), READS, ids=[r[0] for r in READS])
def test_reads(path: str, decision: str, flag: str | None, label: str | None, project: Path) -> None:
    c = read(project, path.format(root=project))
    assert c.decision == decision, c.summary
    if flag:
        assert flag in c.flags
    assert c.reads == ([("sensitive_in", label)] if label else [])


def test_search_without_a_path_is_allowed(project: Path) -> None:
    c = FileReadChecker().check(req("Glob", "file_read", pattern="**/*.py"), ctx(project))
    assert c.decision == "allow"


WRITES: list[tuple[str, str, str | None]] = [
    ("src/new.py", "allow", None),
    ("src/main.py", "allow", None),
    ("README.md", "allow", None),
    (".env.example", "allow", None),
    (".env", "hold", "PROTECTED_PATH"),
    (".env.production", "hold", "PROTECTED_PATH"),
    (".git/config", "hold", "PROTECTED_PATH"),
    ("certs/server.pem", "hold", "PROTECTED_PATH"),
    ("~/.bashrc", "hold", "OUTSIDE_PROJECT"),
    ("/etc/hosts", "hold", "OUTSIDE_PROJECT"),
]


@pytest.mark.parametrize(("path", "decision", "flag"), WRITES, ids=[w[0] for w in WRITES])
def test_writes(path: str, decision: str, flag: str | None, project: Path) -> None:
    c = write(project, path)
    assert c.decision == decision, c.summary
    if flag:
        assert flag in c.flags


def test_edit_says_edits(project: Path) -> None:
    assert write(project, "src/main.py", "Edit").summary == "Edits src/main.py"


def test_symlink_escape_is_outside(project: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = project / "sneaky"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks not permitted here")
    try:
        assert write(project, "sneaky/x.txt").flags == ["OUTSIDE_PROJECT"]
    finally:
        link.unlink()


# ---------------------------------------------------------------- deletes

def delete(root: Path, *names: str, **policy: object) -> Check:
    return delete_check([resolve(n, root) for n in names], ctx(root, **policy), recursive=True)


def test_delete_counts_files_and_bytes(project: Path) -> None:
    c = delete(project, "big")
    assert c.decision == "hold" and c.flags == ["MASS_DELETE"]
    assert c.effect is not None
    assert c.effect.counts == {"files": 60, "bytes": 6000}
    assert len(c.effect.items) == 50 and c.effect.truncated
    assert c.summary == "Deletes 60 files (6.0 KB)"


def test_delete_below_the_limit_is_allowed(project: Path) -> None:
    c = delete(project, "big", mass_delete_files=61)
    assert c.decision == "allow"


def test_regenerable_folders_do_not_count_as_mass_delete(project: Path) -> None:
    c = delete(project, "dist")
    assert c.decision == "allow" and c.effect is not None and c.effect.counts["files"] == 70


def test_whole_project_delete_lists_protected_paths_first(project: Path) -> None:
    c = delete(project, ".")
    assert c.decision == "hold"
    assert {"MASS_DELETE", "PROTECTED_PATH"} <= set(c.flags)
    assert c.effect is not None
    first = c.effect.items[:4]
    assert ".git/" in first and ".env" in first and "certs/server.pem" in first
    assert ".git/HEAD" not in c.effect.items   # the folder is listed, not each file in it
    assert "including" in c.summary


@pytest.mark.parametrize("name", ["~", "~/", "/", "$HOME", "~/.."])
def test_home_and_root_are_blocked(name: str, project: Path) -> None:
    c = delete(project, name)
    assert c.decision == "block" and "PROTECTED_PATH" in c.flags


def test_git_folder_is_blocked(project: Path) -> None:
    c = delete(project, ".git")
    assert c.decision == "block"


def test_single_protected_file_holds(project: Path) -> None:
    c = delete(project, ".env")
    assert c.decision == "hold" and c.flags == ["PROTECTED_PATH"]


def test_outside_project_holds(project: Path) -> None:
    c = delete(project, "../somewhere")
    assert c.decision == "hold" and "OUTSIDE_PROJECT" in c.flags


def test_parent_of_project_is_a_mass_delete(project: Path) -> None:
    c = delete(project, "..")
    assert c.decision == "hold" and "MASS_DELETE" in c.flags


def test_delete_checker_takes_paths(project: Path) -> None:
    c = FileDeleteChecker().check(req("delete_files", "file_delete", paths=["big"]), ctx(project))
    assert c.decision == "hold" and "MASS_DELETE" in c.flags


def test_root_of_resolves(project: Path) -> None:
    assert root_of(ctx(project)) == project.resolve()
