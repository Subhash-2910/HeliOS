"""LLM providers. THE ONLY MODULE THAT CALLS AN LLM (CLAUDE.md "Never do").

Every payload passes through Solar Shield's redact_outbound first, and the redacted payload is
what gets stored in llm_calls. Config: HELIOS_LLM_PROVIDER (anthropic | openai_compat | claude_cli),
HELIOS_LLM_MODEL, HELIOS_LLM_BASE_URL, HELIOS_LLM_API_KEY, HELIOS_PRICE_*_INR_PER_MTOK.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from abc import ABC, abstractmethod
from typing import Any

from ulid import ULID

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.replay import ToolCall, Turn
from app.agent.taint import now_iso
from app.shield import Shield
from app.shield.detectors import TOKEN_RE

def _timeout(default: float) -> float:
    """HELIOS_LLM_TIMEOUT_S overrides; a local CPU model (Ollama) needs far more than 20 s."""
    try:
        return float(os.environ.get("HELIOS_LLM_TIMEOUT_S", "") or default)
    except ValueError:
        return default


TIMEOUT_S = _timeout(20.0)


def tokens_in(payload: Any) -> list[str]:
    """Vault tokens present in a redacted payload, for the outbound inspector."""
    return sorted({m.group(0) for m in TOKEN_RE.finditer(json.dumps(payload, ensure_ascii=False))})


class ProviderError(RuntimeError):
    """Timeout or API failure: the UI offers retry and suggests REPLAY (spec 5.3)."""


def _price(var: str) -> float:
    try:
        return float(os.environ.get(var, "0") or 0)
    except ValueError:
        return 0.0


class Provider(ABC):
    name: str

    def __init__(self, conn: sqlite3.Connection, shield: Shield, model: str) -> None:
        self.conn, self.shield, self.model = conn, shield, model

    def complete(self, session_id: str, messages: list[dict[str, Any]],
                 tools: list[dict[str, Any]]) -> Turn:
        call_id = f"llm_{ULID()}"
        redacted, _ = self.shield.redact_outbound(messages, session_id, llm_call_id=call_id)
        t0 = time.monotonic()
        try:
            turn = self._send(redacted, tools)
        except ProviderError:
            raise
        except Exception as e:  # SDK-specific errors, network, timeouts
            raise ProviderError(f"{self.name}: {type(e).__name__}: {e}") from e
        ms = int((time.monotonic() - t0) * 1000)
        tin, tout = turn.usage.get("input_tokens", 0), turn.usage.get("output_tokens", 0)
        cost = (tin * _price("HELIOS_PRICE_IN_INR_PER_MTOK")
                + tout * _price("HELIOS_PRICE_OUT_INR_PER_MTOK")) / 1_000_000
        turn.usage.update(id=call_id, duration_ms=ms, cost_inr=round(cost, 4),
                          provider=self.name, model=self.model)
        self.conn.execute(
            "INSERT INTO llm_calls (id, session_id, provider, model, input_tokens, output_tokens,"
            " cost_inr, duration_ms, payload_redacted, tokens_used, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (call_id, session_id, self.name, self.model, tin, tout, cost, ms,
             json.dumps(redacted, ensure_ascii=False), json.dumps(tokens_in(redacted)), now_iso()))
        self.conn.commit()
        return turn

    @abstractmethod
    def _send(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Turn: ...


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, conn: sqlite3.Connection, shield: Shield, model: str, api_key: str) -> None:
        super().__init__(conn, shield, model)
        import anthropic
        self.client = anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_S, max_retries=1)

    def _send(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Turn:
        resp = self.client.messages.create(model=self.model, max_tokens=1024, system=SYSTEM_PROMPT,
                                           messages=messages, tools=tools)
        text = "".join(b.text for b in resp.content if b.type == "text")
        call = next((ToolCall(b.name, dict(b.input), ) for b in resp.content if b.type == "tool_use"), None)
        tool_use_id = next((b.id for b in resp.content if b.type == "tool_use"), None)
        return Turn(text, call, usage={"input_tokens": resp.usage.input_tokens,
                                       "output_tokens": resp.usage.output_tokens,
                                       "tool_use_id": tool_use_id})


class OpenAICompatProvider(Provider):
    """One client for Gemini's OpenAI-compatible endpoint, Groq and Ollama."""

    name = "openai_compat"

    def __init__(self, conn: sqlite3.Connection, shield: Shield, model: str, api_key: str,
                 base_url: str | None) -> None:
        super().__init__(conn, shield, model)
        import openai
        self.client = openai.OpenAI(api_key=api_key or "none", base_url=base_url or None,
                                    timeout=TIMEOUT_S, max_retries=1)

    def _send(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Turn:
        oa_tools = [{"type": "function", "function": {
            "name": t["name"], "description": t["description"], "parameters": t["input_schema"]}}
            for t in tools]
        oa_messages = [{"role": "system", "content": SYSTEM_PROMPT}, *to_openai_messages(messages)]
        resp = self.client.chat.completions.create(model=self.model, messages=oa_messages,
                                                   tools=oa_tools)
        msg = resp.choices[0].message
        call, tool_use_id = None, None
        if msg.tool_calls:
            tc = msg.tool_calls[0]
            call = ToolCall(tc.function.name, json.loads(tc.function.arguments or "{}"))
            tool_use_id = tc.id
        usage = resp.usage
        return Turn(msg.content or "", call, usage={
            "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
            "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
            "tool_use_id": tool_use_id})


CLI_TIMEOUT_S = _timeout(120.0)
CLI_REPLY_SCHEMA = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "tool_call": {"type": ["object", "null"], "properties": {
            "name": {"type": "string"}, "input": {"type": "object"}}, "required": ["name", "input"]},
    },
    "required": ["text", "tool_call"],
}
CLI_PROTOCOL = """

## Reply protocol
You reach tools only through your structured reply: {"text": <what you tell the user>,
"tool_call": {"name": <tool>, "input": {...}} or null}. Call at most one tool per reply; its
result arrives as the next user message. Use null when you are finished.

## Tools
"""


def find_claude_bin() -> str | None:
    """HELIOS_CLAUDE_BIN, else `claude` on PATH, else the newest VS Code extension binary."""
    import shutil
    from pathlib import Path
    if env := os.environ.get("HELIOS_CLAUDE_BIN"):
        return env
    if found := shutil.which("claude"):
        return found
    ext = Path.home() / ".vscode" / "extensions"
    bins = sorted(ext.glob("anthropic.claude-code-*/resources/native-binary/claude*"),
                  key=lambda p: p.stat().st_mtime)
    return str(bins[-1]) if bins else None


def to_transcript(messages: list[dict[str, Any]]) -> str:
    """Render the (already redacted) Anthropic-shaped conversation as plain text for `claude -p`."""
    parts: list[str] = []
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            parts.append(f"[{m['role']}]\n{content}")
            continue
        for b in content:
            if b.get("type") == "text":
                parts.append(f"[{m['role']}]\n{b['text']}")
            elif b.get("type") == "tool_use":
                parts.append(f"[assistant tool_call]\n{json.dumps({'name': b['name'], 'input': b['input']})}")
            elif b.get("type") == "tool_result":
                parts.append(f"[tool_result]\n{b['content']}")
    parts.append("[next]\nReply with your next structured response.")
    return "\n\n".join(parts)


class ClaudeCliProvider(Provider):
    """Local `claude -p` headless mode, billed to the developer's own Claude subscription.

    For recording replays off stage without an API key. Built-in tools, MCP servers and
    settings are all disabled; the HeliOS tools are described in the system prompt and the reply
    is forced into {text, tool_call} with --json-schema. Payloads are redacted by complete()."""

    name = "claude_cli"

    def __init__(self, conn: sqlite3.Connection, shield: Shield, model: str, binary: str) -> None:
        super().__init__(conn, shield, model)
        self.binary = binary

    def _send(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Turn:
        import subprocess
        import tempfile
        system = SYSTEM_PROMPT + CLI_PROTOCOL + json.dumps(tools, indent=1)
        cmd = [self.binary, "-p", "--output-format", "json", "--model", self.model,
               "--tools", "", "--strict-mcp-config", "--setting-sources", "",
               "--no-session-persistence", "--system-prompt", system,
               "--json-schema", json.dumps(CLI_REPLY_SCHEMA)]
        try:
            proc = subprocess.run(cmd, input=to_transcript(messages), capture_output=True,
                                  text=True, encoding="utf-8", timeout=CLI_TIMEOUT_S,
                                  cwd=tempfile.gettempdir())  # no project CLAUDE.md in context
        except subprocess.TimeoutExpired as e:
            raise ProviderError(f"claude_cli: timed out after {CLI_TIMEOUT_S:.0f}s") from e
        try:
            out = json.loads(proc.stdout)
        except json.JSONDecodeError as e:
            raise ProviderError(f"claude_cli: exit {proc.returncode}: {proc.stderr.strip()[:300]}") from e
        if out.get("is_error") or not isinstance(out.get("structured_output"), dict):
            raise ProviderError(f"claude_cli: {out.get('subtype')}: {str(out.get('result'))[:300]}")
        reply = out["structured_output"]
        if model_usage := out.get("modelUsage"):  # alias ("sonnet") -> canonical id for llm_calls
            self.model = next(iter(model_usage))
        tc = reply.get("tool_call")
        call = ToolCall(tc["name"], dict(tc.get("input") or {})) if tc else None
        u = out.get("usage", {})
        tin = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
               + u.get("cache_read_input_tokens", 0))
        return Turn(reply.get("text", ""), call, usage={
            "input_tokens": tin, "output_tokens": u.get("output_tokens", 0),
            "tool_use_id": f"toolu_cli_{ULID()}" if call else None})


def to_openai_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Runtime messages are Anthropic-shaped; translate tool_use / tool_result blocks."""
    out: list[dict[str, Any]] = []
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        texts = [b["text"] for b in content if b.get("type") == "text"]
        uses = [b for b in content if b.get("type") == "tool_use"]
        results = [b for b in content if b.get("type") == "tool_result"]
        if uses:
            out.append({"role": "assistant", "content": "\n".join(texts) or None, "tool_calls": [
                {"id": u["id"], "type": "function",
                 "function": {"name": u["name"], "arguments": json.dumps(u["input"])}} for u in uses]})
        elif results:
            for r in results:
                out.append({"role": "tool", "tool_call_id": r["tool_use_id"], "content": r["content"]})
        else:
            out.append({"role": m["role"], "content": "\n".join(texts)})
    return out


def from_env(conn: sqlite3.Connection, shield: Shield) -> Provider:
    kind = os.environ.get("HELIOS_LLM_PROVIDER", "anthropic")
    model = os.environ.get("HELIOS_LLM_MODEL", "")
    key = os.environ.get("HELIOS_LLM_API_KEY", "")
    if not model:
        raise ProviderError("HELIOS_LLM_MODEL is not set (LIVE mode needs a model and key)")
    if kind == "anthropic":
        if not key:
            raise ProviderError("HELIOS_LLM_API_KEY is not set")
        return AnthropicProvider(conn, shield, model, key)
    if kind == "openai_compat":
        return OpenAICompatProvider(conn, shield, model, key, os.environ.get("HELIOS_LLM_BASE_URL"))
    if kind == "claude_cli":
        binary = find_claude_bin()
        if not binary:
            raise ProviderError("claude CLI not found; set HELIOS_CLAUDE_BIN")
        return ClaudeCliProvider(conn, shield, model, binary)
    raise ProviderError(f"unknown HELIOS_LLM_PROVIDER {kind!r}")
