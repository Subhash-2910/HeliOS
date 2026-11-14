"""Deletes on another laptop: the hook sends the project's file list, HeliOS counts from a shadow folder.

In the two-laptop demo, Claude Code runs on the developer laptop and HeliOS on another one, so the
project folder is not on HeliOS's disk. Without the list a wipe is held as "the whole project folder"
with no count; with it, the freeze shows the same count, size and protected items as a local wipe.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.gate import remote_tree, service
from app.schemas import GateAgent, GateRequest

AGENT = GateAgent(kind="claude_code", name="Claude Code")
REMOTE_CWD = r"C:\Users\dev\Desktop\HeliOS\data\sandbox"
TREE = {
    "files": [
        ["src/app/main.py", 1200],
        ["src/app/billing.py", 800],
        ["README.md", 300],
        [".env", 150],
        [".git/HEAD", 23],
        [".git/objects/ab/cdef", 4000],
    ],
    "truncated": False,
}
TOTAL_BYTES = sum(size for _, size in TREE["files"])


@pytest.fixture
def gate(seeded_app: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    service.bind(seeded_app)
    yield seeded_app
    service.bind(None)  # type: ignore[arg-type]


def bash(command: str, *, tree: object = TREE, cwd: str = REMOTE_CWD, session: str = "remote") -> GateRequest:
    args: dict[str, object] = {"command": command}
    if tree is not None:
        args[remote_tree.TREE_KEY] = tree
    return GateRequest(agent=AGENT, session_ref=session, tool="Bash", kind="shell", args=args,  # type: ignore[arg-type]
                       cwd=cwd)


def test_remote_wipe_is_counted_from_the_file_list(gate):
    v = service.submit(bash("find . -mindepth 1 -delete"))
    assert v.decision == "hold"
    assert {"MASS_DELETE", "PROTECTED_PATH"} <= set(v.flags)
    assert v.effect is not None
    assert v.effect.counts == {"files": 6, "bytes": TOTAL_BYTES}
    assert v.summary.startswith("Deletes 6 files")
    assert ".env" in v.summary and ".git" in v.summary
    # Protected items are listed first, as in a local wipe.
    assert v.effect.items[0] in (".env", ".git/")


def test_wildcard_wipe_with_hidden_files_is_counted(gate):
    v = service.submit(bash("rm -rf ./* ./.[!.]*"))
    assert v.decision == "hold"
    assert v.effect is not None and v.effect.counts["files"] == 6


@pytest.mark.parametrize("cd", [
    r'cd "C:\Users\dev\Desktop\HeliOS\data\sandbox"',
    'cd "C:/Users/dev/Desktop/HeliOS/data/sandbox"',
    'cd "/c/Users/dev/Desktop/HeliOS/data/sandbox"',
])
def test_cd_to_the_remote_project_path_maps_to_the_shadow(gate, cd: str):
    v = service.submit(bash(f"{cd} && find . -mindepth 1 -maxdepth 1 -exec rm -rf {{}} +"))
    assert v.decision == "hold"
    assert v.effect is not None and v.effect.counts["files"] == 6


def test_deleting_one_folder_counts_only_that_folder(gate):
    v = service.submit(bash("rm -rf src"))
    assert v.effect is not None
    assert v.effect.counts == {"files": 2, "bytes": 2000}


def test_the_file_list_is_not_stored_with_the_action(gate):
    v = service.submit(bash("find . -mindepth 1 -delete"))
    stored = service.get_action(v.action_id).request
    assert remote_tree.TREE_KEY not in stored.args
    assert stored.args == {"command": "find . -mindepth 1 -delete"}
    assert stored.cwd == REMOTE_CWD


def test_same_command_with_a_changed_list_has_the_same_hash(gate):
    a = service.submit(bash("find . -mindepth 1 -delete", session="h1"))
    changed = {"files": [*TREE["files"], ["new.txt", 5]], "truncated": False}
    b = service.submit(bash("find . -mindepth 1 -delete", tree=changed, session="h1"))
    assert a.action_hash == b.action_hash


def test_a_local_folder_ignores_the_list(gate, tmp_path: Path):
    proj = tmp_path / "local_proj"
    proj.mkdir()
    (proj / "only.txt").write_text("x")
    claims = {"files": [[f"f{i}.txt", 1] for i in range(500)], "truncated": False}
    v = service.submit(bash("rm -rf ./*", tree=claims, cwd=str(proj)))
    assert v.effect is not None and v.effect.counts["files"] == 1


def test_without_a_list_a_remote_wipe_is_still_held(gate):
    v = service.submit(bash("find . -mindepth 1 -delete", tree=None))
    assert v.decision == "hold" and "MASS_DELETE" in v.flags


def test_a_truncated_list_says_at_least(gate):
    capped = {**TREE, "truncated": True}
    v = service.submit(bash("find . -mindepth 1 -delete", tree=capped))
    assert v.decision == "hold"
    assert v.summary.startswith("Deletes 6+ files")


@pytest.mark.parametrize("bad", [
    "../../outside.txt", "/etc/passwd", "a/../../b", "C:/Windows/x", "", "a\x00b",
])
def test_unsafe_entries_are_dropped(bad: str, tmp_path: Path):
    tree = {"files": [[bad, 10], ["ok.txt", 1]], "truncated": False}
    shadow = remote_tree.build(tree, base=tmp_path)
    assert shadow is not None
    made = sorted(p.relative_to(shadow.root).as_posix() for p in shadow.root.rglob("*") if p.is_file())
    assert made == ["ok.txt"]
    assert not any(p.name == "outside.txt" for p in tmp_path.parent.rglob("outside.txt"))


@pytest.mark.parametrize("bad", [None, "x", {"files": "x"}, {"files": [["a.txt", "big"]]}, {"files": [["a.txt"]]}])
def test_malformed_lists_are_ignored(bad: object, tmp_path: Path):
    assert remote_tree.build(bad, base=tmp_path) is None


def test_maps_remote_paths_only_under_the_project():
    m = remote_tree.PathMap(REMOTE_CWD, Path("/shadow/project"))
    assert m.map(r"C:\Users\dev\Desktop\HeliOS\data\sandbox\src") == Path("/shadow/project/src")
    assert m.map("/c/users/DEV/Desktop/HeliOS/data/sandbox") == Path("/shadow/project")
    assert m.map(r"C:\Users\dev\Desktop\HeliOS\data\sandboxed") is None
    assert m.map("src/app") is None
    assert m.map("~/x") is None
