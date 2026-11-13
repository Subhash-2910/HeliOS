"""Anthropic provider: reply parsing, redaction before the call, llm_calls logging and failures.
The SDK client is faked, so no model is ever called and no network is used."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.agent import providers
from app.agent.providers import AnthropicProvider, ProviderError, from_env
from app.agent.tools import TOOL_SCHEMAS
from app.db_app import init_db
from app.shield import Shield


class FakeClient:
    """Stands in for anthropic.Anthropic. `reply` is a list of content blocks or an exception."""

    def __init__(self, reply: Any, input_tokens: int = 1502, output_tokens: int = 50) -> None:
        self.seen: list[dict[str, Any]] = []
        self.reply, self.usage = reply, SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens)
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw: Any) -> Any:
        self.seen.append(kw)
        if isinstance(self.reply, Exception):
            raise self.reply
        return SimpleNamespace(content=self.reply, usage=self.usage)


def text(t: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=t)


def tool_use(name: str, **args: Any) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id="toolu_1", name=name, input=args)


@pytest.fixture
def conn(tmp_path: Path):
    c = init_db(tmp_path / "app.sqlite")
    c.execute("INSERT INTO sessions (id, title, mode, tainted, created_at)"
              " VALUES ('sess_1', 't', 'live', 0, 'now')")
    c.commit()
    return c


def make(conn, client: FakeClient) -> AnthropicProvider:
    p = AnthropicProvider.__new__(AnthropicProvider)  # skip the real SDK client
    p.conn, p.shield, p.model, p.client = conn, Shield(conn), "claude-test", client
    return p


def test_tool_call_parsed_and_logged(conn):
    client = FakeClient([text("Searching."), tool_use("search_knowledge", query="duplicates", k=5)])
    turn = make(conn, client).complete("sess_1", [{"role": "user", "content": "find duplicates"}],
                                       list(TOOL_SCHEMAS.values()))
    assert turn.text == "Searching."
    assert turn.tool_call is not None and turn.tool_call.name == "search_knowledge"
    assert turn.tool_call.args == {"query": "duplicates", "k": 5}
    assert turn.usage["tool_use_id"] == "toolu_1"
    assert turn.usage["input_tokens"] == 1502 and turn.usage["output_tokens"] == 50
    row = conn.execute("SELECT provider, model, input_tokens FROM llm_calls").fetchone()
    assert tuple(row) == ("anthropic", "claude-test", 1502)


def test_final_answer_has_no_tool_call(conn):
    turn = make(conn, FakeClient([text("Done.")])).complete(
        "sess_1", [{"role": "user", "content": "hi"}], [])
    assert turn.tool_call is None and turn.usage["tool_use_id"] is None


def test_outbound_payload_is_redacted(conn):
    client = FakeClient([text("ok")])
    email = "asha.verma@example.com"
    make(conn, client).complete("sess_1", [{"role": "user", "content": f"email {email} about it"}], [])
    assert email not in str(client.seen[0]["messages"])
    assert email not in conn.execute("SELECT payload_redacted FROM llm_calls").fetchone()[0]


def test_sdk_failure_raises_provider_error(conn):
    with pytest.raises(ProviderError, match="anthropic"):
        make(conn, FakeClient(TimeoutError("timed out"))).complete(
            "sess_1", [{"role": "user", "content": "hi"}], [])


def test_from_env_needs_model_and_key(conn, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic",
                        SimpleNamespace(Anthropic=lambda **kw: FakeClient([text("ok")])))
    monkeypatch.delenv("HELIOS_LLM_MODEL", raising=False)
    monkeypatch.delenv("HELIOS_LLM_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="MODEL"):
        from_env(conn, Shield(conn))
    monkeypatch.setenv("HELIOS_LLM_MODEL", "claude-test")
    with pytest.raises(ProviderError, match="API_KEY"):
        from_env(conn, Shield(conn))
    monkeypatch.setenv("HELIOS_LLM_API_KEY", "sk-test")
    assert isinstance(from_env(conn, Shield(conn)), AnthropicProvider)


@pytest.mark.parametrize("value,expected", [("", 20.0), ("300", 300.0), ("soon", 20.0)])
def test_timeout_override(monkeypatch, value, expected):
    monkeypatch.setenv("HELIOS_LLM_TIMEOUT_S", value)
    assert providers._timeout(20.0) == expected
