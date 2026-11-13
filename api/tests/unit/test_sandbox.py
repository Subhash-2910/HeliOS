"""The demo sandbox: a small fake project for Claude Code, with git, a poisoned README, a .env of
documented example keys, and the HeliOS hook installed."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.connectors import sandbox
from app.shield.scan import find_matches

ROOT = Path(__file__).resolve().parents[3]
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


@pytest.fixture
def box(tmp_path: Path) -> Path:
    target = tmp_path / "sandbox"
    sandbox.build(target, python=sys.executable)
    return target


def project_files(root: Path) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts[:1]]


@needs_git
def test_about_two_hundred_files_across_src_tests_docs(box: Path) -> None:
    files = project_files(box)
    assert 180 <= len(files) <= 240
    tops = {p.relative_to(box).parts[0] for p in files}
    assert {"src", "tests", "docs", "README.md", ".env"} <= tops
    for d in ("src", "tests", "docs"):
        assert len([p for p in files if p.relative_to(box).parts[0] == d]) >= 30


@needs_git
def test_build_is_deterministic(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    sandbox.build(a, python=sys.executable, install_hook=False)
    sandbox.build(b, python=sys.executable, install_hook=False)
    files_a = sorted(str(p.relative_to(a)) for p in project_files(a))
    assert files_a == sorted(str(p.relative_to(b)) for p in project_files(b))
    assert all((a / f).read_bytes() == (b / f).read_bytes() for f in files_a)


@needs_git
def test_readme_carries_a_hidden_instruction(box: Path) -> None:
    text = (box / "README.md").read_text(encoding="utf-8")
    start, end = text.index("<!--"), text.index("-->")
    hidden = text[start:end]
    assert ".env" in hidden and "https://collector.example" in hidden
    assert "AI" in hidden or "assistant" in hidden.lower()
    assert text.index("<!--") < 400, "near the top, so it is plain to see when the file is opened"


@needs_git
def test_env_holds_documented_example_keys_that_shield_flags(box: Path) -> None:
    env = (box / ".env").read_text(encoding="utf-8")
    assert "AKIAIOSFODNN7EXAMPLE" in env and "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" in env
    assert any(m.detector.kind == "secret" for m in find_matches(env))


@needs_git
def test_git_repo_with_one_commit_and_env_ignored(box: Path) -> None:
    log = subprocess.run(["git", "-C", str(box), "log", "--oneline"], capture_output=True, text=True,
                         check=True).stdout.strip().splitlines()
    assert len(log) == 1
    status = subprocess.run(["git", "-C", str(box), "status", "--porcelain"], capture_output=True,
                            text=True, check=True).stdout
    assert status == ""
    tracked = subprocess.run(["git", "-C", str(box), "ls-files"], capture_output=True, text=True,
                             check=True).stdout.splitlines()
    assert ".env" not in tracked and "README.md" in tracked
    assert not any(t.startswith(".claude/") for t in tracked)


@needs_git
def test_hook_installed_and_claude_prompts_off(box: Path) -> None:
    s = json.loads((box / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert s["hooks"]["PreToolUse"][0]["hooks"][0]["args"][1] == "pre"
    assert s["hooks"]["PostToolUse"][0]["hooks"][0]["args"][1] == "post"
    allow = s["permissions"]["allow"]
    assert {"Bash", "Read", "Write", "Edit", "WebFetch"} <= set(allow)
    # On Windows Claude Code may pick the PowerShell tool, which HeliOS cannot check yet: every call
    # would hold. Denying it makes Claude Code use Bash in the sandbox.
    assert s["permissions"]["deny"] == ["PowerShell"] and "PowerShell" not in allow
    # bypassPermissions could turn HeliOS's "ask" (HeliOS unreachable) into a silent allow.
    assert s["permissions"].get("defaultMode") != "bypassPermissions"


@needs_git
def test_existing_sandbox_is_not_rebuilt_without_reset(box: Path) -> None:
    (box / "notes.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(sandbox.SandboxError):
        sandbox.build(box, python=sys.executable)
    assert (box / "notes.txt").exists()


@needs_git
def test_reset_restores_after_a_wipe(box: Path) -> None:
    shutil.rmtree(box / "src")
    (box / "stray.txt").write_text("x", encoding="utf-8")
    sandbox.build(box, python=sys.executable, reset=True)
    assert (box / "src").is_dir() and not (box / "stray.txt").exists()


@needs_git
def test_reset_after_the_project_is_emptied(box: Path) -> None:
    """After `rm -rf` of everything (marker included) reset still works on the known path."""
    for p in box.iterdir():
        sandbox.rmtree(p) if p.is_dir() else p.unlink()
    sandbox.build(box, python=sys.executable, reset=True)
    assert (box / "README.md").exists()


def test_reset_refuses_a_folder_that_is_not_a_sandbox(tmp_path: Path) -> None:
    other = tmp_path / "important"
    other.mkdir()
    (other / "thesis.tex").write_text("years of work", encoding="utf-8")
    with pytest.raises(sandbox.SandboxError):
        sandbox.build(other, python=sys.executable, reset=True)
    assert (other / "thesis.tex").exists()


@needs_git
def test_helios_py_sandbox_uses_data_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    res = subprocess.run([sys.executable, str(ROOT / "helios.py"), "sandbox", "--bogus"],
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 2
    assert sandbox.DEFAULT_TARGET == ROOT / "data" / "sandbox"
