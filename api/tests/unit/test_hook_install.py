"""hook-install / hook-uninstall: write and remove the HeliOS hooks in <dir>/.claude/settings.json
without touching anything else in the file."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from app.connectors import install
from app.connectors.claude_hook import __file__ as HOOK_FILE

ROOT = Path(__file__).resolve().parents[3]
PY = sys.executable


def settings(d: Path) -> dict:
    return json.loads((d / ".claude" / "settings.json").read_text(encoding="utf-8"))


def test_install_into_an_empty_project(tmp_path: Path) -> None:
    path = install.install(tmp_path, python=PY)
    assert path == tmp_path / ".claude" / "settings.json"
    hooks = settings(tmp_path)["hooks"]
    (pre,) = hooks["PreToolUse"]
    (post,) = hooks["PostToolUse"]
    assert pre["matcher"] == "*" and post["matcher"] == "*"
    (h,) = pre["hooks"]
    assert h == {"type": "command", "command": PY, "args": [str(Path(HOOK_FILE).resolve()), "pre"],
                 "timeout": 90}
    assert post["hooks"][0]["args"][1] == "post" and post["hooks"][0]["timeout"] == 10


def test_hook_budget_fits_inside_the_hook_timeout() -> None:
    assert install.PRE_TIMEOUT_SECONDS - 10 >= 80


def test_install_keeps_other_settings_and_hooks(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir()
    mine = {"type": "command", "command": "echo mine"}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps({
        "permissions": {"allow": ["Bash(ls:*)"]},
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [mine]}],
                  "Stop": [{"hooks": [mine]}]},
    }), encoding="utf-8")
    install.install(tmp_path, python=PY)
    s = settings(tmp_path)
    assert s["permissions"] == {"allow": ["Bash(ls:*)"]}
    assert s["hooks"]["Stop"] == [{"hooks": [mine]}]
    assert {"matcher": "Bash", "hooks": [mine]} in s["hooks"]["PreToolUse"]
    assert len(s["hooks"]["PreToolUse"]) == 2


def test_install_twice_does_not_duplicate(tmp_path: Path) -> None:
    install.install(tmp_path, python=PY)
    install.install(tmp_path, python=PY)
    hooks = settings(tmp_path)["hooks"]
    assert len(hooks["PreToolUse"]) == 1 and len(hooks["PostToolUse"]) == 1


def test_api_url_goes_to_env(tmp_path: Path) -> None:
    install.install(tmp_path, python=PY, api_url="http://10.0.0.5:8000")
    assert settings(tmp_path)["env"]["HELIOS_API_URL"] == "http://10.0.0.5:8000"


def test_uninstall_removes_only_helios(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir()
    mine = {"type": "command", "command": "echo mine"}
    (tmp_path / ".claude" / "settings.json").write_text(json.dumps(
        {"env": {"OTHER": "1"}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [mine]}]}}),
        encoding="utf-8")
    install.install(tmp_path, python=PY, api_url="http://x:1")
    assert install.uninstall(tmp_path) is True
    s = settings(tmp_path)
    assert s == {"env": {"OTHER": "1"}, "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [mine]}]}}


def test_uninstall_cleans_up_empty_sections(tmp_path: Path) -> None:
    install.install(tmp_path, python=PY, api_url="http://x:1")
    install.uninstall(tmp_path)
    assert settings(tmp_path) == {}


def test_uninstall_without_settings_is_a_no_op(tmp_path: Path) -> None:
    assert install.uninstall(tmp_path) is False
    assert not (tmp_path / ".claude").exists()


def test_invalid_settings_are_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / ".claude").mkdir()
    bad = tmp_path / ".claude" / "settings.json"
    bad.write_text("{ not json", encoding="utf-8")
    with pytest.raises(install.InstallError):
        install.install(tmp_path, python=PY)
    assert bad.read_text(encoding="utf-8") == "{ not json"


def test_missing_directory_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(install.InstallError):
        install.install(tmp_path / "nope", python=PY)


def test_helios_py_commands(tmp_path: Path) -> None:
    run = lambda *a: subprocess.run([PY, str(ROOT / "helios.py"), *a], capture_output=True, text=True,  # noqa: E731
                                    timeout=60)
    res = run("hook-install", str(tmp_path))
    assert res.returncode == 0, res.stdout + res.stderr
    assert settings(tmp_path)["hooks"]["PreToolUse"][0]["hooks"][0]["args"][1] == "pre"
    res = run("hook-uninstall", str(tmp_path))
    assert res.returncode == 0, res.stdout + res.stderr
    assert settings(tmp_path) == {}
    assert run("hook-install").returncode == 2
