"""claude_cli provider: CLI output parsing, transcript rendering, redaction and llm_calls logging.
subprocess.run is faked, so no model is ever called."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from app.agent import providers
from app.agent.providers import ClaudeCliProvider, ProviderError, from_env, to_transcript
from app.agent.tools import TOOL_SCHEMAS
from app.db_app import init_db
from app.shield import Shield


def _cli_output(structured: dict[str, Any] | None, **extra: Any) -> str:
    return json.dumps({"type": "result", "subtype": "success", "is_error": False,
                       "structured_output": structured,
                       "usage": {"input_tokens": 2, "cache_creation_input_tokens": 1400,
                                 "cache_read_input_tokens": 100, "output_tokens": 50}, **extra})


@pytest.fixture
def conn(tmp_path: Path):
    c = init_db(tmp_path / "app.sqlite")
    c.execute("INSERT INTO sessions (id, title, mode, tainted, created_at)"
              " VALUES ('sess_1', 't', 'live', 0, 'now')")
    c.commit()
    return c


def _fake_run(monkeypatch, stdout: str, returncode: int = 0, stderr: str = "") -> list[dict]:
    seen: list[dict] = []

    def run(cmd, **kw):
        seen.append({"cmd": cmd, **kw})
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)

    monkeypatch.setattr(subprocess, "run", run)
    return seen


def test_tool_call_parsed_and_logged(conn, monkeypatch):
    seen = _fake_run(monkeypatch, _cli_output(
        {"text": "Searching.", "tool_call": {"name": "search_knowledge",
                                             "input": {"query": "duplicates", "k": 5}}}))
    p = ClaudeCliProvider(conn, Shield(conn), "sonnet", "claude")
    turn = p.complete("sess_1", [{"role": "user", "content": "find duplicates"}],
                      list(TOOL_SCHEMAS.values()))
    assert turn.text == "Searching."
    assert turn.tool_call is not None and turn.tool_call.name == "search_knowledge"
    assert turn.tool_call.args == {"query": "duplicates", "k": 5}
    assert turn.usage["tool_use_id"].startswith("toolu_cli_")
    assert turn.usage["input_tokens"] == 1502 and turn.usage["output_tokens"] == 50
    row = conn.execute("SELECT provider, model, input_tokens FROM llm_calls").fetchone()
    assert tuple(row) == ("claude_cli", "sonnet", 1502)
    cmd = seen[0]["cmd"]
    assert cmd[cmd.index("--tools") + 1] == ""          # built-in tools off
    assert "--strict-mcp-config" in cmd and "--json-schema" in cmd
    assert "search_knowledge" in cmd[cmd.index("--system-prompt") + 1]


def test_final_answer_has_no_tool_call(conn, monkeypatch):
    _fake_run(monkeypatch, _cli_output({"text": "Done.", "tool_call": None},
                                       modelUsage={"claude-sonnet-5-5": {"outputTokens": 50}}))
    turn = ClaudeCliProvider(conn, Shield(conn), "sonnet", "claude").complete(
        "sess_1", [{"role": "user", "content": "hi"}], [])
    assert turn.tool_call is None and turn.usage["tool_use_id"] is None
    assert turn.usage["model"] == "claude-sonnet-5-5"  # alias resolved for the replay record


def test_outbound_payload_is_redacted(conn, monkeypatch):
    seen = _fake_run(monkeypatch, _cli_output({"text": "ok", "tool_call": None}))
    email = "asha.verma@example.com"
    ClaudeCliProvider(conn, Shield(conn), "sonnet", "claude").complete(
        "sess_1", [{"role": "user", "content": f"email {email} about it"}], [])
    assert email not in seen[0]["input"]
    assert email not in conn.execute("SELECT payload_redacted FROM llm_calls").fetchone()[0]


@pytest.mark.parametrize("stdout,match", [
    ("not json", "exit 1"),
    (_cli_output(None, subtype="error_max_structured_output_retries"), "error_max"),
    (json.dumps({"is_error": True, "subtype": "success", "result": "Not logged in"}), "Not logged in"),
])
def test_cli_failures_raise_provider_error(conn, monkeypatch, stdout, match):
    _fake_run(monkeypatch, stdout, returncode=1)
    with pytest.raises(ProviderError, match=match):
        ClaudeCliProvider(conn, Shield(conn), "sonnet", "claude").complete(
            "sess_1", [{"role": "user", "content": "hi"}], [])


def test_timeout_raises_provider_error(conn, monkeypatch):
    def run(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(ProviderError, match="timed out"):
        ClaudeCliProvider(conn, Shield(conn), "sonnet", "claude").complete(
            "sess_1", [{"role": "user", "content": "hi"}], [])


def test_transcript_renders_tool_turns():
    text = to_transcript([
        {"role": "user", "content": "clean up duplicates"},
        {"role": "assistant", "content": [
            {"type": "text", "text": "Looking."},
            {"type": "tool_use", "id": "t1", "name": "search_knowledge", "input": {"query": "dup"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                                      "content": '{"hits": []}'}]},
    ])
    assert text.index("clean up duplicates") < text.index("Looking.") < text.index('{"hits": []}')
    assert '"name": "search_knowledge"' in text and text.rstrip().endswith("structured response.")


def test_from_env_claude_cli(conn, monkeypatch):
    monkeypatch.setenv("HELIOS_LLM_PROVIDER", "claude_cli")
    monkeypatch.setenv("HELIOS_LLM_MODEL", "sonnet")
    monkeypatch.setenv("HELIOS_CLAUDE_BIN", "/opt/claude")
    p = from_env(conn, Shield(conn))
    assert isinstance(p, ClaudeCliProvider) and p.binary == "/opt/claude"
    monkeypatch.setattr(providers, "find_claude_bin", lambda: None)
    with pytest.raises(ProviderError, match="not found"):
        from_env(conn, Shield(conn))


@pytest.mark.parametrize("value,expected", [("", 20.0), ("300", 300.0), ("soon", 20.0)])
def test_timeout_override(monkeypatch, value, expected):
    monkeypatch.setenv("HELIOS_LLM_TIMEOUT_S", value)
    assert providers._timeout(20.0) == expected
